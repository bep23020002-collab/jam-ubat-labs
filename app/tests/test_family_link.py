"""The family WhatsApp alert (.kiro/specs/whatsapp-taken-alert): link, once per slot, no numbers, the switch."""

import json
import logging
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "dev"))
import handlers  # noqa: E402
from fake_family import FakeMetaPost, FakeSsm, FakeTable, FakeWhatsApp  # noqa: E402
from jam_ubat import family  # noqa: E402

RECIPIENT = "+60123456789"
ARN = "arn:aws:social-messaging:ap-southeast-5:123456789012:phone-number-id/abc123"
ON = {"WHATSAPP_ALERT": "on", "WHATSAPP_SENDER": "aws", "FAMILY_TABLE": "t", "WHATSAPP_PHONE_NUMBER_ARN": ARN, "WHATSAPP_TEMPLATE": "jamubat_taken",
      "WHATSAPP_TEMPLATE_LANGUAGE": "en", "WHATSAPP_RECIPIENT": RECIPIENT, "WHATSAPP_RECIPIENT_LABEL": "Team phone 2",
      "WHATSAPP_DAILY_LIMIT": "40"}
MORNING = datetime(2026, 12, 17, 0, 5, tzinfo=timezone.utc)   # 08:05 in Malaysia


def event(method, resource, body=None, link_id=None):
    return {"httpMethod": method, "resource": resource, "pathParameters": {"id": link_id} if link_id else None,
            "body": json.dumps(body) if body is not None else None}


class LogsOn:
    """Other test modules switch logging off when imported (logging.disable); switch it on for one block."""

    def __enter__(self):
        self.before = logging.root.manager.disable
        logging.disable(logging.NOTSET)

    def __exit__(self, *exc):
        logging.disable(self.before)


def call(ev):
    out = handlers.family(ev, None)
    return out["statusCode"], json.loads(out["body"])


class FamilyTest(unittest.TestCase):
    def setUp(self):
        self.table, self.client = FakeTable(), FakeWhatsApp()
        self.clock = [MORNING]
        self.env = mock.patch.dict(os.environ, ON)
        self.env.start()
        service = family.from_env(dict(ON), table=self.table, client=self.client)
        service.now = lambda: self.clock[0]
        handlers._family = service

    def tearDown(self):
        handlers._family = None
        self.env.stop()

    def link(self):
        status, body = call(event("POST", "/family-link", {"consent_recipient": True, "consent_taker": True}))
        self.assertEqual(status, 200, body)
        return body

    def taken(self, link_id, body=None):
        body = {"slot": "morning", "time": "08:05"} if body is None else body
        return call(event("POST", "/family-link/{id}/taken", body, link_id))

    # ---------- the switch ----------
    def test_off_by_default_touches_nothing(self):
        handlers._family = None
        with mock.patch.dict(os.environ, {"WHATSAPP_ALERT": "off"}):
            self.assertEqual(call(event("GET", "/family-link")), (200, {"on": False}))
            self.assertEqual(call(event("POST", "/family-link", {"consent_recipient": True, "consent_taker": True}))[0], 404)
            self.assertEqual(self.taken("a" * 22)[0], 404)
            self.assertIsNone(handlers._family)
        self.assertEqual(self.table.calls, 0)
        self.assertEqual(self.client.sent, [])

    def test_status_shows_the_label_never_the_number(self):
        status, body = call(event("GET", "/family-link"))
        self.assertEqual((status, body), (200, {"on": True, "recipient": "Team phone 2", "days": 30}))

    # ---------- link ----------
    def test_link_needs_both_consents(self):
        for body in ({}, {"consent_recipient": True}, {"consent_taker": True}, {"consent_recipient": "yes", "consent_taker": True}):
            self.assertEqual(call(event("POST", "/family-link", body))[0], 400)
        self.assertEqual(self.table.items, {})

    def test_link_stores_hashes_and_no_number(self):
        made = self.link()
        self.assertGreaterEqual(len(made["id"]), 22)            # 16 random bytes = 128 bits
        self.assertEqual(made["recipient"], "Team phone 2")
        self.assertEqual(made["expires"], "2027-01-16")
        stored = json.dumps(self.table.items)
        for secret in (made["id"], made["token"], RECIPIENT, "60123456789"):
            self.assertNotIn(secret, stored)
        (item,) = self.table.items.values()
        self.assertEqual(item["recipient"], "r1")

    # ---------- taken: once per link + day + slot ----------
    def test_taken_sends_one_template_to_the_server_recipient(self):
        made = self.link()
        self.assertEqual(self.taken(made["id"]), (200, {"status": "sent"}))
        (sent,) = self.client.sent
        self.assertEqual(sent["from"], ARN)
        payload = sent["payload"]
        self.assertEqual(payload["to"], RECIPIENT)
        self.assertEqual(payload["template"]["name"], "jamubat_taken")
        self.assertEqual(payload["template"]["language"], {"code": "en"})
        words = [p["text"] for p in payload["template"]["components"][0]["parameters"]]
        self.assertEqual(words, ["morning", "08:05"])            # the time of day and the time, no names

    def test_second_press_retry_or_new_time_sends_nothing(self):
        made = self.link()
        self.taken(made["id"])
        self.assertEqual(self.taken(made["id"]), (200, {"status": "already"}))
        self.assertEqual(self.taken(made["id"], {"slot": "morning", "time": "08:40"}), (200, {"status": "already"}))
        self.assertEqual(len(self.client.sent), 1)
        self.assertEqual(self.taken(made["id"], {"slot": "evening", "time": "19:02"}), (200, {"status": "sent"}))
        self.clock[0] = MORNING + timedelta(days=1)              # the next Malaysian day: morning again
        self.assertEqual(self.taken(made["id"]), (200, {"status": "sent"}))
        self.assertEqual(len(self.client.sent), 3)

    def test_the_buttons_body_works_and_time_is_optional(self):
        made = self.link()
        self.assertEqual(self.taken(made["id"], {"slot": "noon"}), (200, {"status": "sent"}))
        words = [p["text"] for p in self.client.sent[0]["payload"]["template"]["components"][0]["parameters"]]
        self.assertEqual(words, ["noon", "08:05"])               # the server's Malaysian time

    def test_a_phone_number_is_never_accepted(self):
        made = self.link()
        for body in ({"slot": "morning", "to": RECIPIENT}, {"slot": "morning", "phone": "0123456789"},
                     {"slot": "morning", "time": "0123456789"}, {"slot": "morning", "recipient": "+60 12-345 6789"}):
            self.assertEqual(self.taken(made["id"], body)[0], 400, body)
        self.assertEqual(self.client.sent, [])

    def test_bad_slot_or_time(self):
        made = self.link()
        for body in ({"slot": "lunch"}, {}, {"slot": "morning", "time": "8am"}, {"slot": "morning", "time": "25:00"}):
            self.assertEqual(self.taken(made["id"], body)[0], 400, body)

    # ---------- expired, removed, unknown ----------
    def test_expired_link_refused_at_once(self):
        made = self.link()
        self.clock[0] = MORNING + timedelta(days=30, seconds=1)  # TTL may not have deleted it yet
        self.assertEqual(self.taken(made["id"])[0], 410)
        self.assertEqual(self.client.sent, [])

    def test_removed_link_refused_and_only_its_token_removes_it(self):
        made = self.link()
        self.assertEqual(call(event("DELETE", "/family-link/{id}", {"token": "wrong"}, made["id"]))[0], 403)
        self.assertEqual(call(event("DELETE", "/family-link/{id}", {}, made["id"]))[0], 400)
        self.assertEqual(call(event("DELETE", "/family-link/{id}", {"token": made["token"]}, made["id"])),
                         (200, {"removed": True}))
        self.assertEqual(self.taken(made["id"])[0], 410)
        self.assertEqual(call(event("DELETE", "/family-link/{id}", {"token": made["token"]}, made["id"]))[0], 410)

    def test_unknown_or_malformed_link(self):
        self.assertEqual(self.taken("x" * 22)[0], 410)
        self.assertEqual(self.taken("../etc")[0], 410)

    # ---------- failures ----------
    def test_send_failure_then_retry_sends(self):
        made = self.link()
        self.client.fail = True
        self.assertEqual(self.taken(made["id"]), (200, {"status": "failed", "reason": "send"}))
        self.client.fail = False
        self.assertEqual(self.taken(made["id"]), (200, {"status": "sent"}))
        self.assertEqual(len(self.client.sent), 1)

    def test_daily_limit(self):
        handlers._family.daily_limit = 1
        first, second = self.link(), self.link()
        self.assertEqual(self.taken(first["id"]), (200, {"status": "sent"}))
        self.assertEqual(self.taken(second["id"]), (200, {"status": "failed", "reason": "limit"}))
        self.assertEqual(len(self.client.sent), 1)

    def test_logs_have_no_number_id_or_token(self):
        made = self.link()
        with LogsOn(), self.assertLogs(level="INFO") as logs:
            self.taken(made["id"])
            self.taken(made["id"])
            self.client.fail = True
            self.taken(made["id"], {"slot": "evening", "time": "19:00"})
            call(event("DELETE", "/family-link/{id}", {"token": made["token"]}, made["id"]))
        text = "\n".join(logs.output)
        for secret in (RECIPIENT, "123456789", made["id"], made["token"]):
            self.assertNotIn(secret, text)
        self.assertIn('"status": "sent"', text)
        self.assertIn('"status": "already"', text)

    def test_unexpected_error_is_a_short_502(self):
        made = self.link()
        handlers._family.table.get_item = mock.Mock(side_effect=RuntimeError(f"boom {RECIPIENT}"))
        with LogsOn(), self.assertLogs(level="ERROR") as logs:
            self.assertEqual(self.taken(made["id"])[0], 502)
        self.assertNotIn(RECIPIENT, "\n".join(logs.output))


class MetaSenderTest(unittest.TestCase):
    """WhatsAppSender=meta (the default): Meta's WhatsApp Cloud API, the token read at run time from SSM."""

    META = {**ON, "WHATSAPP_SENDER": "meta", "META_PHONE_NUMBER_ID": "123456789012345",
            "WHATSAPP_TOKEN_PARAMETER": "/jamubat/whatsapp-token", "META_API_VERSION": "v22.0"}

    def setUp(self):
        self.env = mock.patch.dict(os.environ, self.META)
        self.env.start()
        self.use({})

    def tearDown(self):
        handlers._family = None
        self.env.stop()

    def use(self, extra, statuses=()):
        self.table, self.ssm, self.post = FakeTable(), FakeSsm(), FakeMetaPost(statuses)
        service = family.from_env({**self.META, **extra}, table=self.table, ssm=self.ssm, post=self.post)
        service.now = lambda: MORNING
        handlers._family = service

    def link_and_tap(self, slot="morning", time="08:05"):
        made = call(event("POST", "/family-link", {"consent_recipient": True, "consent_taker": True}))[1]
        return made, call(event("POST", "/family-link/{id}/taken", {"slot": slot, "time": time}, made["id"]))

    def test_default_sender_is_meta(self):
        env = {k: v for k, v in self.META.items() if k != "WHATSAPP_SENDER"}
        service = family.from_env(env, table=FakeTable(), ssm=FakeSsm(), post=FakeMetaPost())
        service.now = lambda: MORNING
        handlers._family = service
        self.assertEqual(self.link_and_tap()[1], (200, {"status": "sent"}))

    def test_sends_the_template_to_graph_with_the_ssm_token(self):
        self.assertEqual(self.link_and_tap()[1], (200, {"status": "sent"}))
        (sent,) = self.post.calls
        self.assertEqual(sent["url"], "https://graph.facebook.com/v22.0/123456789012345/messages")
        self.assertEqual(sent["headers"]["Authorization"], "Bearer test-token-not-real")
        self.assertEqual(sent["payload"]["to"], RECIPIENT)
        self.assertEqual(sent["payload"]["template"]["name"], "jamubat_taken")
        words = [p["text"] for p in sent["payload"]["template"]["components"][0]["parameters"]]
        self.assertEqual(words, ["morning", "08:05"])
        self.assertLessEqual(sent["timeout"], 5)

    def test_token_read_at_run_time_once_then_again_after_a_401(self):
        made, _ = self.link_and_tap("morning")
        call(event("POST", "/family-link/{id}/taken", {"slot": "evening", "time": "19:00"}, made["id"]))
        self.assertEqual(self.ssm.reads, 1)                       # kept for 5 minutes
        self.post.statuses = [401]                                # expired token
        self.assertEqual(call(event("POST", "/family-link/{id}/taken", {"slot": "bedtime"}, made["id"]))[1],
                         {"status": "failed", "reason": "send"})
        call(event("POST", "/family-link/{id}/taken", {"slot": "bedtime"}, made["id"]))   # Try again
        self.assertEqual(self.ssm.reads, 2)                       # read again: Alvin may have stored a new one

    def test_one_retry_only_for_no_answer_429_or_5xx(self):
        self.use({}, statuses=[503])
        self.assertEqual(self.link_and_tap()[1], (200, {"status": "sent"}))
        self.assertEqual(len(self.post.calls), 2)
        self.use({}, statuses=[0, 500])
        self.assertEqual(self.link_and_tap()[1][1], {"status": "failed", "reason": "send"})
        self.assertEqual(len(self.post.calls), 2)                 # 2 tries, no more
        self.use({}, statuses=[400])
        self.assertEqual(self.link_and_tap()[1][1], {"status": "failed", "reason": "send"})
        self.assertEqual(len(self.post.calls), 1)                 # a 4xx is not retried

    def test_fallback_template_has_no_variables(self):
        self.use({"WHATSAPP_FALLBACK_TEMPLATE": "hello_world", "WHATSAPP_FALLBACK_LANGUAGE": "en_US"})
        self.link_and_tap()
        template = self.post.calls[0]["payload"]["template"]
        self.assertEqual(template, {"name": "hello_world", "language": {"code": "en_US"}})

    def test_logs_only_the_status_code(self):
        self.use({}, statuses=[400])
        with LogsOn(), self.assertLogs(level="INFO") as logs:
            self.link_and_tap()
        text = "\n".join(logs.output)
        self.assertIn('"http": 400', text)
        for secret in ("test-token-not-real", RECIPIENT, "123456789012345"):
            self.assertNotIn(secret, text)


class FrontEndTest(unittest.TestCase):
    """The Family box shows the link ID for the medicine button (secrets.h), never the token that removes the link."""

    def setUp(self):
        self.app = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")

    def test_button_line_gets_only_the_link_id(self):
        self.assertIn("buttonLinkLine(link.id, a)", self.app)
        body = self.app.split("function buttonLinkLine(", 1)[1].split("\n  }\n", 1)[0]
        self.assertNotIn("token", body)
        self.assertIn("navigator.clipboard.writeText(id)", body)

    def test_token_used_only_to_remove_the_link(self):
        self.assertEqual(self.app.count("link.token"), 1)
        self.assertIn('{ token: link.token }, "DELETE"', self.app)


class MessageTest(unittest.TestCase):
    def test_slot_words_in_the_template_language(self):
        from jam_ubat import whatsapp
        for language, word in (("en", "evening"), ("ms", "malam"), ("zh_CN", "晚上")):
            payload = whatsapp.template_message(RECIPIENT, "jamubat_taken", language, "evening", "19:00")
            self.assertEqual(payload["template"]["components"][0]["parameters"][0]["text"], word)
            self.assertEqual(payload["template"]["language"]["code"], language)


class TemplateTest(unittest.TestCase):
    """infra/template.yaml: off by default; the table and the send permission exist only when on."""

    def setUp(self):
        self.text = (ROOT / "infra" / "template.yaml").read_text()

    def test_switch_off_by_default(self):
        block = self.text.split("  WhatsAppAlert:\n", 1)[1].split("\n  WhatsAppPhoneNumberArn:", 1)[0]
        self.assertIn('Default: "off"', block)

    def test_table_and_permissions_only_when_on(self):
        table = self.text.split("  FamilyLinkTable:", 1)[1].split("\n\n", 1)[0]
        self.assertIn("Condition: UseWhatsAppAlert", table)
        self.assertIn("Enabled: true", table)        # TTL
        self.assertIn("SSEEnabled: true", table)
        function = self.text.split("  FamilyFunction:", 1)[1].split("  FamilyLinkTable:", 1)[0]
        self.assertIn("- !If\n          - UseWhatsAppAlert", function)
        self.assertIn("Resource: !Ref WhatsAppPhoneNumberArn", function)
        self.assertNotIn('"*"', function)

    def test_meta_sender_by_default_reads_only_its_token(self):
        block = self.text.split("  WhatsAppSender:\n", 1)[1].split("\n  WhatsAppMetaPhoneNumberId:", 1)[0]
        self.assertIn('Default: "meta"', block)
        function = self.text.split("  FamilyFunction:", 1)[1].split("  FamilyLinkTable:", 1)[0]
        self.assertIn("- UseMetaSender", function)
        self.assertIn("Action: ssm:GetParameter", function)
        self.assertIn('parameter${WhatsAppTokenParameter}"', function)
        self.assertIn("- UseAwsSender", function)
        self.assertIn("UseMetaSender: !And [!Condition UseWhatsAppAlert", self.text)

    def test_recipient_is_noecho(self):
        block = self.text.split("  WhatsAppRecipient:\n", 1)[1].split("\n  WhatsAppRecipientLabel:", 1)[0]
        self.assertIn("NoEcho: true", block)


if __name__ == "__main__":
    unittest.main()
