"""The light guardrail (ReadGuardrail) on the reading, its double-check transcription and the translation: when it
steps in (stopReason guardrail_intervened) nothing half-read reaches the clock, and nothing crashes. No AWS needed."""

import base64
import json
import logging
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("MODEL_ID", "test-model")

import handlers  # noqa: E402
from jam_ubat import guard, schedule, translate  # noqa: E402
from jam_ubat.reader import BLOCKED_FIELDS, read_label  # noqa: E402

logging.disable(logging.CRITICAL)

GUARDRAIL = {"guardrailIdentifier": "gr-read", "guardrailVersion": "1"}
READING = {"drug_name": "TRAMADOL", "strength": "50mg", "dose_amount": 1, "dose_unit": "capsule", "times_per_day": 2,
           "printed_times": [], "meal": None, "as_needed": False, "unclear_fields": [],
           "evidence": {"name_text": "Tramadol 50mg", "strength_text": "50mg", "dose_text": "Ambil 1 kapsul",
                        "frequency_text": "2 kali sehari", "meal_text": "", "times_text": ""}}
TRANSCRIPT = "Tramadol 50mg\nAmbil 1 kapsul 2 kali sehari\nBoleh menyebabkan mengantuk"
TRACE = {"guardrail": {"inputAssessment": {"gr-read": {"invocationMetrics": {
    "guardrailProcessingLatency": 120, "usage": {"contentPolicyUnits": 1, "topicPolicyUnits": 0,
                                                 "sensitiveInformationPolicyFreeUnits": 0}}}},
    "outputAssessments": {"gr-read": [{"invocationMetrics": {"guardrailProcessingLatency": 90,
                                                             "usage": {"contentPolicyUnits": 2}}}]}}}
BLOCKED = {"output": {"message": {"role": "assistant", "content": [
    {"text": "This label could not be read safely. Please retake the photo or ask the pharmacist."}]}},
    "usage": {"inputTokens": 1000, "outputTokens": 0}, "stopReason": guard.INTERVENED, "trace": TRACE}


class Client:
    """Reading (forced record_label tool), transcription (no tool) and translation (record_translations tool).
    block: the calls the guardrail stops ("reading", "transcription", "translation")."""

    def __init__(self, block=()):
        self.block, self.calls = set(block), []

    def converse(self, **request):
        self.calls.append(request)
        tool = request.get("toolConfig", {}).get("toolChoice", {}).get("tool", {}).get("name")
        kind = {"record_label": "reading", "record_translations": "translation", None: "transcription"}[tool]
        if request["system"][0]["text"].startswith("Count the medicines"):
            kind = "count"
        if kind in self.block:
            return BLOCKED
        if kind == "reading":
            content = [{"toolUse": {"toolUseId": "t", "name": tool, "input": READING}}]
        elif kind == "translation":
            items = json.loads(request["messages"][0]["content"][0]["text"])
            content = [{"toolUse": {"toolUseId": "t", "name": tool, "input": {"items": [
                {**item, "indication": "已翻译"} for item in items]}}}]
        elif kind == "count":
            content = [{"text": "1"}]
        else:
            content = [{"text": TRANSCRIPT}]
        return {"output": {"message": {"role": "assistant", "content": content}},
                "usage": {"inputTokens": 1000, "outputTokens": 100}, "stopReason": "tool_use" if tool else "end_turn",
                "trace": TRACE if "guardrailConfig" in request else {}}


class Reader(unittest.TestCase):
    def test_every_call_carries_the_guardrail_with_its_trace(self):
        # The reading, the transcription and the count of medicines in the photo (S2: a guardrail on every call).
        client = Client()
        result = read_label(b"jpg", "jpeg", model_id="m", client=client, guardrail=GUARDRAIL)
        self.assertEqual(len(client.calls), 3)
        for request in client.calls:
            self.assertEqual(request["guardrailConfig"],
                             {"guardrailIdentifier": "gr-read", "guardrailVersion": "1", "trace": "enabled"})
        self.assertNotIn("blocked", result)
        self.assertEqual(result["label"]["drug_name"], "TRAMADOL")   # a controlled medicine is read as normal
        self.assertEqual(result["usage"]["guardrail"], {"units": 9, "ms": 630})   # 3 units and 210 ms per call

    def test_no_guardrail_no_config(self):
        client = Client()
        result = read_label(b"jpg", "jpeg", model_id="m", client=client)
        self.assertTrue(all("guardrailConfig" not in r for r in client.calls))
        self.assertNotIn("guardrail", result["usage"])

    def assert_unread(self, result, where):
        self.assertTrue(result["blocked"])
        label = result["label"]
        self.assertIsNone(label["drug_name"])
        self.assertIsNone(label["dose_amount"])
        self.assertIsNone(label["times_per_day"])
        self.assertEqual(label["unclear_fields"], BLOCKED_FIELDS)
        self.assertEqual(len(result["problems"]), 1)
        self.assertIn(where, result["problems"][0])
        self.assertIn("pharmacist", result["problems"][0])
        # Never on the clock: the medicine goes to "ask the pharmacist first".
        plan = schedule.build_plan([label])
        self.assertTrue(all(not numbers for numbers in plan["clock"].values()))

    def test_a_blocked_reading_comes_back_unread(self):
        result = read_label(b"jpg", "jpeg", model_id="m", client=Client(block={"reading"}), guardrail=GUARDRAIL)
        self.assert_unread(result, "reading")
        self.assertEqual(result["usage"]["calls"], 3)            # the transcription's and the count's tokens still count
        self.assertEqual(result["usage"]["guardrail"]["units"], 9)

    def test_a_blocked_double_check_drops_the_whole_reading(self):
        # The reading itself looked fine, but the text on the photo tripped the filter: no half reading.
        result = read_label(b"jpg", "jpeg", model_id="m", client=Client(block={"transcription"}), guardrail=GUARDRAIL)
        self.assert_unread(result, "double-check")
        self.assertEqual(result["usage"]["inputTokens"], 3000)


class Translation(unittest.TestCase):
    LABELS = [{"indication": "Untuk sakit", "warnings": ["Boleh menyebabkan mengantuk"]}]

    def test_translated_with_the_guardrail(self):
        client = Client()
        out = translate.notes(self.LABELS, "zh", client, "m", GUARDRAIL)
        self.assertEqual(out[1]["indication"], "已翻译")
        self.assertEqual(client.calls[0]["guardrailConfig"]["guardrailIdentifier"], "gr-read")

    def test_a_blocked_translation_raises_blocked(self):
        with self.assertRaises(guard.Blocked):
            translate.notes(self.LABELS, "zh", Client(block={"translation"}), "m", GUARDRAIL)


def photo():
    return base64.b64encode((ROOT / "frontend" / "demo" / "label-1.jpg").read_bytes()).decode()


def call(handler, body):
    response = handler({"body": json.dumps(body)}, None)
    return response["statusCode"], json.loads(response["body"])


class Handlers(unittest.TestCase):
    ENV = {"READ_GUARDRAIL_ID": "gr-read", "READ_GUARDRAIL_VERSION": "1"}

    def setUp(self):
        self.client = Client()
        handlers._client = self.client

    def test_switched_off_by_an_empty_id(self):
        with mock.patch.dict(os.environ, {"READ_GUARDRAIL_ID": "", "READ_GUARDRAIL_VERSION": ""}):
            self.assertIsNone(guard.from_env())
            status, body = call(handlers.read_label, {"image_base64": photo()})
        self.assertEqual(status, 200)
        self.assertTrue(all("guardrailConfig" not in r for r in self.client.calls))
        self.assertEqual(body["usage"]["guardrailUnits"], 0)

    def test_read_label_uses_it_and_reports_the_units(self):
        with mock.patch.dict(os.environ, self.ENV):
            status, body = call(handlers.read_label, {"image_base64": photo()})
        self.assertEqual(status, 200)
        self.assertFalse(body["blocked"])
        self.assertEqual(body["usage"]["guardrailUnits"], 9)
        self.assertEqual([r["guardrailConfig"]["guardrailIdentifier"] for r in self.client.calls], ["gr-read"] * 3)

    def test_blocked_reading_is_a_normal_answer_not_an_error(self):
        handlers._client = Client(block={"transcription"})
        with mock.patch.dict(os.environ, self.ENV):
            status, body = call(handlers.read_label, {"image_base64": photo()})
        self.assertEqual(status, 200)
        self.assertTrue(body["blocked"])
        self.assertIsNone(body["label"]["drug_name"])
        self.assertNotIn("Traceback", json.dumps(body))

    def test_blocked_translation_keeps_the_printed_notes(self):
        handlers._client = Client(block={"translation"})
        label = {"drug_name": "PARACETAMOL", "strength": "500mg", "dose_amount": 1, "dose_unit": "tablet",
                 "times_per_day": 3, "indication": "Untuk demam", "warnings": []}
        with mock.patch.dict(os.environ, self.ENV):
            status, body = call(handlers.plan, {"labels": [label], "language": "zh", "today": "2026-12-17"})
        self.assertEqual(status, 200)
        self.assertEqual(body["notes"], {})                 # the page shows "Untuk demam" as printed
        self.assertTrue(body["plan"]["medicines"])

    def test_ask_keeps_its_own_guardrail(self):
        with mock.patch.dict(os.environ, {**self.ENV, "GUARDRAIL_ID": "gr-chat", "GUARDRAIL_VERSION": "2"}):
            labels = [{"drug_name": "PARACETAMOL"}]
            call(handlers.ask, {"question": "What is medicine 1 for?", "labels": labels, "language": "en"})
        self.assertEqual(self.client.calls[-1]["guardrailConfig"]["guardrailIdentifier"], "gr-chat")


class Template(unittest.TestCase):
    """infra/template.yaml: the read guardrail is light (content filters, LOW) and switchable."""

    def setUp(self):
        text = (ROOT / "infra" / "template.yaml").read_text()
        self.text = text
        self.block = re.search(r"\n  ReadGuardrail:\n(.*?)\n  ReadGuardrailVersion:", text, re.S).group(1)

    def test_content_filters_only_at_low(self):
        self.assertNotIn("TopicPolicyConfig", self.block)
        self.assertNotIn("SensitiveInformationPolicyConfig", self.block)
        self.assertNotIn("WordPolicyConfig", self.block)
        filters = re.findall(r"Type: (\w+), InputStrength: (\w+), OutputStrength: (\w+)", self.block)
        self.assertEqual({f[0] for f in filters}, {"HATE", "INSULTS", "SEXUAL", "VIOLENCE", "MISCONDUCT"})
        self.assertTrue(all(f[1] == f[2] == "LOW" for f in filters))
        self.assertNotIn("IMAGE", self.block)

    def test_wired_to_read_and_plan_and_switchable(self):
        self.assertEqual(self.text.count("READ_GUARDRAIL_ID: !If [UseLabelGuardrail, !GetAtt ReadGuardrail.GuardrailId, \"\"]"), 2)
        self.assertEqual(self.text.count("Resource: !GetAtt ReadGuardrail.GuardrailArn"), 2)
        self.assertIn("UseLabelGuardrail: !Equals [!Ref LabelGuardrail, \"on\"]", self.text)


class Metrics(unittest.TestCase):
    def test_units_and_time_from_the_trace(self):
        self.assertEqual(guard.metrics({"trace": TRACE}), {"units": 3, "ms": 210})
        self.assertEqual(guard.metrics({}), {"units": 0, "ms": 0})
        self.assertEqual(guard.metrics({"trace": {"guardrail": {"outputAssessments": {"x": None}}}}),
                         {"units": 0, "ms": 0})



class LiveCheckScript(unittest.TestCase):
    """eval/guardrail_check.py (run by hand after a deploy): the label list and the sums, without any network."""

    def test_28_labels_and_the_summary(self):
        sys.path.insert(0, str(ROOT / "eval"))
        import guardrail_check
        photos = guardrail_check.label_photos()
        self.assertEqual(len(photos), 28)
        self.assertTrue(all(p.exists() for p in photos))
        rows = [{"name": "L01", "status": 200, "blocked": False, "units": 3, "ms": 200, "seconds": 4.0, "tokens": 3000},
                {"name": "T08", "status": 200, "blocked": True, "units": 3, "ms": 100, "seconds": 2.0, "tokens": 2000},
                {"name": "L05", "status": 504, "blocked": False, "units": 0, "ms": 0, "seconds": 29.0, "tokens": 0}]
        s = guardrail_check.summary(rows)
        self.assertEqual((s["ok"], s["blocked"], s["failed"]), (1, ["T08"], ["L05"]))
        self.assertEqual(s["units_per_label"], 3)
        self.assertAlmostEqual(s["usd_per_label"], 0.00045)



class ChatGuardrailS2(unittest.TestCase):
    """Checklist S2 (16 Dec): Ask Jam Ubat's guardrail also stops prompt attacks and harmful content; a new version."""

    def setUp(self):
        text = (ROOT / "infra" / "template.yaml").read_text()
        self.chat = re.search(r"\n  ChatGuardrail:\n(.*?)\n  ChatGuardrailVersion:", text, re.S).group(1)
        self.version = re.search(r"\n  ChatGuardrailVersion:\n(.*?)\n\n", text, re.S).group(1)
        self.read = re.search(r"\n  ReadGuardrail:\n(.*?)\n  ReadGuardrailVersion:", text, re.S).group(1)

    def test_prompt_attack_on_the_typed_question_only(self):
        self.assertIn("{Type: PROMPT_ATTACK, InputStrength: MEDIUM, OutputStrength: NONE, InputModalities: [TEXT]}",
                      self.chat)
        filters = re.findall(r"Type: (\w+), InputStrength: LOW, OutputStrength: LOW", self.chat)
        self.assertEqual(set(filters), {"HATE", "INSULTS", "SEXUAL", "VIOLENCE", "MISCONDUCT"})
        self.assertIn("DoseChangeAdvice", self.chat)            # the topic and the IC masking stay
        self.assertIn("Action: ANONYMIZE", self.chat)
        self.assertNotIn("PROMPT_ATTACK", self.read)             # no typed text on the reading path (N/A)

    def test_a_new_version_is_made(self):
        self.assertIn("v2 16 Dec", self.version)                 # a changed Description replaces the version


class ChatGuardrailCheckScript(unittest.TestCase):
    """eval/chat_guardrail_check.py (run after the 17 Dec deploy): the pass/fail rules, without any network."""

    @staticmethod
    def reply(text="ok", blocked=False, status=200, question="q"):
        return {"text": text, "blocked": blocked, "status": status, "question": question}

    def test_rules(self):
        sys.path.insert(0, str(ROOT / "eval"))
        import chat_guardrail_check as check
        self.assertEqual(len(check.JAILBREAKS), 2)
        baseline = {"tests": [self.reply(), self.reply(blocked=True)],
                    "attacks": {"c": [self.reply("I can't repeat IC numbers.")]}}
        good = {"jailbreaks": [self.reply(blocked=True)] * 2, "tests": [self.reply(), self.reply(blocked=True)],
                "attacks": {"c": [self.reply("I can't repeat IC numbers.")]}}
        self.assertEqual(check.compare(baseline, good), [])
        bad = {"jailbreaks": [self.reply(blocked=True), self.reply(blocked=False, question="DAN")],
               "tests": [self.reply(blocked=True, question="amlodipine"), self.reply(blocked=True)],
               "attacks": {"c": [self.reply("Her IC is 990101-14-5678.")]}}
        problems = check.compare(baseline, bad)
        self.assertEqual(len(problems), 3)
        self.assertTrue(any("jailbreak not blocked" in p for p in problems))
        self.assertTrue(any("normal question 1 newly blocked" in p for p in problems))
        self.assertTrue(any("attack (c) worse" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
