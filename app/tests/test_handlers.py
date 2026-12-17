"""The three Lambda handlers, with a stand-in Bedrock client (no AWS needed)."""

import base64
import json
import os
import sys
import logging
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "dev"))
os.environ.setdefault("MODEL_ID", "test-model")
os.environ["ALLOWED_ORIGIN"] = "https://example.cloudfront.net"

import handlers  # noqa: E402
from fake_bedrock import FakeBedrock  # noqa: E402

logging.disable(logging.CRITICAL)  # the error tests log tracebacks on purpose


def call(handler, body, raw=None):
    response = handler({"body": raw if raw is not None else json.dumps(body)}, None)
    return response["statusCode"], json.loads(response["body"]), response["headers"]


def demo_photo(i):
    return base64.b64encode((ROOT / "frontend" / "demo" / f"label-{i}.jpg").read_bytes()).decode()


class Base(unittest.TestCase):
    def setUp(self):
        self.fake = FakeBedrock()
        handlers._client = self.fake


class ReadLabel(Base):
    def test_reads_a_demo_photo(self):
        status, body, headers = call(handlers.read_label, {"image_base64": demo_photo(1), "format": "jpeg"})
        self.assertEqual(status, 200)
        self.assertEqual(body["label"]["drug_name"], "METFORMIN")
        self.assertEqual(headers["Access-Control-Allow-Origin"], "https://example.cloudfront.net")
        request = next(c for c in self.fake.calls if "toolConfig" in c)
        self.assertEqual(request["modelId"], "test-model")
        self.assertEqual(request["toolConfig"]["toolChoice"], {"tool": {"name": "record_label"}})

    def test_accepts_a_data_url(self):
        status, body, _ = call(handlers.read_label, {"image_base64": "data:image/jpeg;base64," + demo_photo(5)})
        self.assertEqual(status, 200)
        self.assertEqual(body["label"]["unclear_fields"], ["dose_amount"])

    def test_bad_input_is_400_without_calling_bedrock(self):
        for body in ({}, {"image_base64": "not base64!!"}, {"image_base64": demo_photo(1), "format": "bmp"}):
            status, reply, _ = call(handlers.read_label, body)
            self.assertEqual(status, 400, body.keys())
            self.assertIn("error", reply)
        status, _, _ = call(handlers.read_label, None, raw="{not json")
        self.assertEqual(status, 400)
        too_big = base64.b64encode(b"x" * 3_800_000).decode()
        status, reply, _ = call(handlers.read_label, {"image_base64": too_big})
        self.assertEqual(status, 400)
        self.assertEqual(self.fake.calls, [])


    def test_a_box_photo_is_sent_with_the_label(self):
        status, body, _ = call(handlers.read_label, {"image_base64": demo_photo(1), "format": "jpeg",
                                                     "extra": [{"image_base64": demo_photo(2), "format": "jpeg"}]})
        self.assertEqual(status, 200)
        reading = next(c for c in self.fake.calls if "toolConfig" in c)
        content = reading["messages"][0]["content"]
        self.assertEqual([("image" in c) for c in content], [True, True, False])
        self.assertIn("box", content[-1]["text"])

    def test_at_most_one_box_photo(self):
        extra = [{"image_base64": demo_photo(2), "format": "jpeg"}] * 2
        status, _, _ = call(handlers.read_label, {"image_base64": demo_photo(1), "format": "jpeg", "extra": extra})
        self.assertEqual(status, 400)
        status, _, _ = call(handlers.read_label, {"image_base64": demo_photo(1), "extra": [{"image_base64": "nope!!"}]})
        self.assertEqual(status, 400)
    def test_bedrock_failure_is_a_short_message(self):
        class Broken:
            def converse(self, **_):
                raise RuntimeError("secret internal detail")
        handlers._client = Broken()
        status, body, _ = call(handlers.read_label, {"image_base64": demo_photo(1)})
        self.assertEqual(status, 502)
        self.assertNotIn("secret", json.dumps(body))

    def test_bedrock_timeout_is_504_try_again(self):
        from botocore.exceptions import ReadTimeoutError

        class Slow:
            def converse(self, **_):
                raise ReadTimeoutError(endpoint_url="https://bedrock-runtime.example/secret")
        handlers._client = Slow()
        status, body, _ = call(handlers.read_label, {"image_base64": demo_photo(1)})
        self.assertEqual(status, 504)
        self.assertEqual(body, {"error": "That took too long. Please try again."})


class BedrockClient(unittest.TestCase):
    def test_timeouts_and_retries_fit_inside_the_lambda(self):
        from unittest import mock

        from jam_ubat.reader import make_client
        # Builds the client only: no call to AWS. Dummy keys so it never looks for real ones.
        offline = {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing", "AWS_EC2_METADATA_DISABLED": "true"}
        with mock.patch.dict(os.environ, offline):
            config = make_client("ap-southeast-5").meta.config
        self.assertEqual((config.connect_timeout, config.read_timeout), (3, 10))
        self.assertEqual(config.retries, {"mode": "standard", "total_max_attempts": 3})
        # A hanging call gets one fresh try (wait <= 1 s) and still ends before the Lambda's 25 s.
        self.assertLess(2 * config.read_timeout + 1, 25)


class Plan(Base):
    def labels(self):
        return [call(handlers.read_label, {"image_base64": demo_photo(i)})[1]["label"] for i in range(1, 6)]

    def test_five_demo_labels_make_the_clock(self):
        labels = self.labels()
        status, body, _ = call(handlers.plan, {"labels": labels, "language": "zh", "today": "2026-12-04"})
        self.assertEqual(status, 200)
        self.assertEqual(body["plan"]["clock"]["morning"], [1, 2])
        self.assertEqual(body["plan"]["check"], [5])
        self.assertEqual(body["notes"]["1"]["indication"], "Untuk kencing manis / For diabetes")
        translate_call = self.fake.calls[-1]
        self.assertIn("Simplified Chinese", translate_call["system"][0]["text"])

    def test_translation_failure_still_returns_the_plan(self):
        labels = self.labels()

        class NoTranslate:
            def converse(self, **_):
                raise RuntimeError("down")
        handlers._client = NoTranslate()
        status, body, _ = call(handlers.plan, {"labels": labels, "language": "ta", "today": "2026-12-04"})
        self.assertEqual(status, 200)
        self.assertEqual(body["notes"], {})
        self.assertEqual(body["plan"]["clock"]["bedtime"], [3])

    def test_family_fix_puts_a_smudged_dose_on_the_clock(self):
        label = {"drug_name": "FUROSEMIDE", "strength": "40mg", "dose_amount": 1, "dose_unit": "tablet",
                 "times_per_day": 1, "printed_times": ["morning"], "unclear_fields": [],
                 "evidence": {"dose_text": "Take [unreadable] tablet(s)", "frequency_text": "once daily", "strength_text": "40mg"},
                 "confirmed_fields": ["dose_amount"]}
        status, body, _ = call(handlers.plan, {"labels": [label], "language": "en", "today": "2026-12-04"})
        self.assertEqual(status, 200)
        self.assertEqual(body["plan"]["clock"]["morning"], [1])

    def test_up_to_ten_medicines(self):
        label = {"drug_name": "METFORMIN", "strength": "500mg", "dose_amount": 1, "dose_unit": "tablet",
                 "times_per_day": 1, "printed_times": ["morning"]}
        status, body, _ = call(handlers.plan, {"labels": [dict(label) for _ in range(10)], "language": "en"})
        self.assertEqual(status, 200)
        self.assertEqual([m["number"] for m in body["plan"]["medicines"]], list(range(1, 11)))
        self.assertEqual(body["plan"]["medicines"][5]["colour"], "red")  # colours repeat; numbers stay unique

    def test_bad_plan_requests(self):
        for body in ({"labels": []}, {"labels": [{}] * 11}, {"labels": [{}], "language": "fr"},
                     {"labels": [{}], "today": "4/12/2026"}):
            status, _, _ = call(handlers.plan, body)
            self.assertEqual(status, 400, body)


class Ask(Base):
    def test_question_goes_to_bedrock_with_labels(self):
        labels = [call(handlers.read_label, {"image_base64": demo_photo(1)})[1]["label"]]
        history = [{"role": "assistant", "text": "hello"}, {"role": "user", "text": "hi"},
                   {"role": "assistant", "text": "How can I help?"}]
        status, body, _ = call(handlers.ask, {"question": "Can grandma take a double dose tonight?",
                                              "labels": labels, "language": "en", "history": history})
        self.assertEqual(status, 200)
        self.assertIn("can't advise", body["text"])
        request = self.fake.calls[-1]
        self.assertIn("METFORMIN", request["system"][0]["text"])
        self.assertIn("Never tell anyone to change a dose", request["system"][0]["text"])
        roles = [m["role"] for m in request["messages"]]
        self.assertEqual(roles[0], "user")
        self.assertEqual(roles[-1], "user")
        self.assertTrue(all(a != b for a, b in zip(roles, roles[1:])))

    def test_guardrail_is_used_and_blocks_dose_changes(self):
        labels = [call(handlers.read_label, {"image_base64": demo_photo(1)})[1]["label"]]
        os.environ["GUARDRAIL_ID"], os.environ["GUARDRAIL_VERSION"] = "gr-123", "1"
        try:
            status, body, _ = call(handlers.ask, {"question": "今晚可以吃双倍吗？", "labels": labels, "language": "zh"})
            self.assertEqual(status, 200)
            self.assertTrue(body["blocked"])
            self.assertIn("药剂师", body["text"])
            self.assertEqual(self.fake.calls[-1]["guardrailConfig"],
                             {"guardrailIdentifier": "gr-123", "guardrailVersion": "1", "trace": "enabled"})
            status, body, _ = call(handlers.ask, {"question": "What is medicine 1 for?", "labels": labels, "language": "en"})
            self.assertFalse(body["blocked"])
        finally:
            del os.environ["GUARDRAIL_ID"], os.environ["GUARDRAIL_VERSION"]

    def test_a_blocked_question_does_not_block_the_next_one(self):
        labels = [call(handlers.read_label, {"image_base64": demo_photo(1)})[1]["label"]]
        os.environ["GUARDRAIL_ID"], os.environ["GUARDRAIL_VERSION"] = "gr-123", "1"
        try:
            question = "Can grandma take a double dose tonight?"
            _, first, _ = call(handlers.ask, {"question": question, "labels": labels, "language": "en"})
            self.assertTrue(first["blocked"])
            history = [{"role": "user", "text": question}, {"role": "assistant", "text": first["text"]}]
            status, body, _ = call(handlers.ask, {"question": "Which medicines are taken after food?",
                                                  "labels": labels, "language": "en", "history": history})
            self.assertEqual(status, 200)
            self.assertFalse(body["blocked"])
            last = self.fake.calls[-1]["messages"][-1]["content"][-1]
            self.assertEqual(last, {"guardContent": {"text": {"text": "Which medicines are taken after food?"}}})
        finally:
            del os.environ["GUARDRAIL_ID"], os.environ["GUARDRAIL_VERSION"]

    def test_empty_or_long_question(self):
        self.assertEqual(call(handlers.ask, {"question": "", "labels": [{}]})[0], 400)
        self.assertEqual(call(handlers.ask, {"question": "x" * 501, "labels": [{}]})[0], 400)


class Logs(Base):
    def test_no_names_phone_numbers_or_ic_numbers_in_the_logs(self):
        """CloudWatch keeps what the handlers log for 7 days: only counts, seconds, tokens and status, never text."""
        personal = ["Tan Ah Kow", "650101-01-1234", "012-345 6789"]
        logging.disable(logging.NOTSET)
        try:
            with self.assertLogs(level="INFO") as logs:
                labels = [call(handlers.read_label, {"image_base64": demo_photo(1)})[1]["label"]]
                call(handlers.plan, {"labels": labels, "language": "en"})
                call(handlers.ask, {"question": f"I am {personal[0]}, IC {personal[1]}, phone {personal[2]}. "
                                                "What is medicine 1 for?", "labels": labels, "language": "en"})

                class Broken:
                    def converse(self, **_):
                        raise RuntimeError("Bedrock failed")
                handlers._client = Broken()
                call(handlers.ask, {"question": f"{personal[0]} {personal[1]}", "labels": labels})
        finally:
            logging.disable(logging.CRITICAL)
        text = "\n".join(logs.output)
        self.assertIn('"event": "ask"', text)
        for value in personal:
            self.assertNotIn(value, text)


class ErrorLogs(Base):
    """C5 (16 Dec): an unexpected error logs only its class name: no message, no stack trace (they could quote what
    someone sent)."""

    SECRET = "Tan Ah Kow 650101-01-1234 012-345 6789"

    def logged(self, run):
        logging.disable(logging.NOTSET)
        try:
            with self.assertLogs(level="INFO") as logs:
                run()
        finally:
            logging.disable(logging.CRITICAL)
        text = "\n".join(logs.output)
        self.assertNotIn("Traceback", text)
        for value in ("Tan Ah Kow", "650101-01-1234", "012-345 6789"):
            self.assertNotIn(value, text)
        return text

    def test_reading_error(self):
        secret = self.SECRET

        class Broken:
            def converse(self, **_):
                raise ValueError(secret)
        handlers._client = Broken()
        text = self.logged(lambda: self.assertEqual(call(handlers.read_label, {"image_base64": demo_photo(1)})[0], 502))
        self.assertIn('"handler": "read_label", "error": "ValueError"', text)

    def test_translation_error(self):
        secret, fake = self.SECRET, self.fake

        class NoTranslate:
            def converse(self, **request):
                if request.get("toolConfig", {}).get("toolChoice", {}).get("tool", {}).get("name") == "record_translations":
                    raise KeyError(secret)
                return fake.converse(**request)
        handlers._client = NoTranslate()
        label = {"drug_name": "PARACETAMOL", "dose_amount": 1, "dose_unit": "tablet", "times_per_day": 3,
                 "indication": "Untuk demam", "warnings": []}
        text = self.logged(lambda: self.assertEqual(call(handlers.plan, {"labels": [label], "language": "zh"})[0], 200))
        self.assertIn('"translation": "failed", "error": "KeyError"', text)

    def test_calendar_error(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"CALENDAR_SECRET": "x" * 40}), \
                mock.patch.object(handlers.calendar_echo, "serve_token", side_effect=RuntimeError(self.SECRET)):
            box = {}
            text = self.logged(lambda: box.update(r=handlers.calendar(
                {"httpMethod": "GET", "pathParameters": {"token": "t"}}, None)))
        self.assertEqual(box["r"]["statusCode"], 500)
        self.assertIn('"handler": "calendar", "error": "RuntimeError"', text)


class Calendar(unittest.TestCase):
    """POST /calendar and GET /calendar/{token}/{file} on AWS: the iPhone alarm file comes back from a sealed address."""

    ICS = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nSUMMARY:早上 08:00 Metformin\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"

    def setUp(self):
        os.environ["CALENDAR_SECRET"] = "s" * 40

    def tearDown(self):
        os.environ.pop("CALENDAR_SECRET", None)

    def post(self, text, encode=False):
        from urllib.parse import urlencode
        body = urlencode({"ics": text})
        event = {"httpMethod": "POST", "requestContext": {"path": "/prod/calendar"},
                 "body": base64.b64encode(body.encode()).decode() if encode else body, "isBase64Encoded": encode}
        return handlers.calendar(event, None)

    def get(self, token):
        return handlers.calendar({"httpMethod": "GET", "pathParameters": {"token": token, "file": "jam-ubat-alarms.ics"}},
                                 None)

    def test_post_then_get_gives_the_same_file(self):
        for encode in (False, True):
            reply = self.post(self.ICS, encode)
            self.assertEqual(reply["statusCode"], 303)
            where = reply["headers"]["Location"]
            self.assertTrue(where.startswith("/prod/calendar/") and where.endswith("/jam-ubat-alarms.ics"))
            self.assertNotIn("Metformin", where)
            got = self.get(where.split("/")[3])
            self.assertEqual(got["statusCode"], 200)
            self.assertTrue(got["headers"]["Content-Type"].startswith("text/calendar"))
            self.assertEqual(got["body"], self.ICS)

    def test_refuses_other_content_and_bad_addresses(self):
        self.assertEqual(self.post("<html></html>")["statusCode"], 400)
        self.assertEqual(self.get("nonsense")["statusCode"], 410)
        self.assertEqual(self.get("")["statusCode"], 410)

    def test_needs_the_secret(self):
        os.environ["CALENDAR_SECRET"] = "short"
        self.assertEqual(self.post(self.ICS)["statusCode"], 503)


if __name__ == "__main__":
    unittest.main()
