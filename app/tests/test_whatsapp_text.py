"""Plan B for the family WhatsApp alert (WhatsAppFallbackTemplate=text): a free-form text message instead of the
template that waits for Meta's review. Meta delivers it only within 24 hours after the family phone last wrote to our
business number; outside that window Meta answers 400 and the send stays "not sent". Fakes only, no network."""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_family_link import (MORNING, ON, RECIPIENT, FakeMetaPost, FakeSsm, FakeTable, LogsOn, call,  # noqa: E402
                              event, family, handlers)

from jam_ubat import whatsapp  # noqa: E402

META = {**ON, "WHATSAPP_SENDER": "meta", "META_PHONE_NUMBER_ID": "123456789012345",
        "WHATSAPP_TOKEN_PARAMETER": "/jamubat/whatsapp-token", "META_API_VERSION": "v22.0",
        "WHATSAPP_FALLBACK_TEMPLATE": "text", "WHATSAPP_TEMPLATE_LANGUAGE": "en"}


class TextMode(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, META)
        self.env.start()
        self.use()

    def tearDown(self):
        handlers._family = None
        self.env.stop()

    def use(self, statuses=(), extra=None):
        self.table, self.ssm, self.post = FakeTable(), FakeSsm(), FakeMetaPost(statuses)
        service = family.from_env({**META, **(extra or {})}, table=self.table, ssm=self.ssm, post=self.post)
        service.now = lambda: MORNING
        handlers._family = service

    def link(self):
        return call(event("POST", "/family-link", {"consent_recipient": True, "consent_taker": True}))[1]

    def tap(self, made, slot="morning", time="08:05"):
        return call(event("POST", "/family-link/{id}/taken", {"slot": slot, "time": time}, made["id"]))

    def test_sends_free_form_text_with_no_names(self):
        self.assertEqual(self.tap(self.link()), (200, {"status": "sent"}))
        (sent,) = self.post.calls
        self.assertEqual(sent["url"], "https://graph.facebook.com/v22.0/123456789012345/messages")
        self.assertEqual(sent["payload"], {
            "messaging_product": "whatsapp", "recipient_type": "individual", "to": RECIPIENT, "type": "text",
            "text": {"body": "Jam Ubat update: the morning medicine was marked as taken at 08:05. No reply is needed."}})

    def test_a_400_outside_the_24_hour_window_stays_not_sent(self):
        self.use(statuses=[400])
        made = self.link()
        with LogsOn(), self.assertLogs(level="INFO") as logs:
            self.assertEqual(self.tap(made), (200, {"status": "failed", "reason": "send"}))
        self.assertEqual(len(self.post.calls), 1)                          # a 4xx is not retried: no retry storm
        self.assertFalse([k for k in self.table.items if k.startswith("sent#")])   # no "sent" mark is kept
        text = "\n".join(logs.output)
        self.assertIn('"http": 400', text)
        for secret in ("test-token-not-real", RECIPIENT, "123456789012345", "Jam Ubat update"):
            self.assertNotIn(secret, text)                                 # no token, number or message text
        self.assertEqual(self.tap(made), (200, {"status": "sent"}))        # after the "hi": the same tap can send

    def test_same_words_as_the_template_in_its_language(self):
        for language, body in (("ms", "Kemas kini Jam Ubat: ubat malam telah ditanda sebagai sudah dimakan pada 19:00. "
                                      "Tidak perlu membalas."),
                               ("zh_CN", "Jam Ubat 更新：晚上的药已记录为吃过了，时间 19:00。不需要回复。")):
            payload = whatsapp.text_message(RECIPIENT, language, "evening", "19:00")
            self.assertEqual(payload["text"]["body"], body)

    def test_the_aws_sender_gets_the_text_too(self):
        class Client:
            def __init__(self):
                self.messages = []

            def send_whatsapp_message(self, **kw):
                self.messages.append(kw)
                return {"messageId": "m1"}

        client = Client()
        env = {**META, "WHATSAPP_SENDER": "aws",
               "WHATSAPP_PHONE_NUMBER_ARN": "arn:aws:social-messaging:ap-southeast-5:111122223333:phone-number-id/abc"}
        service = family.from_env(env, table=FakeTable(), client=client)
        service.now = lambda: MORNING
        handlers._family = service
        self.assertEqual(self.tap(self.link()), (200, {"status": "sent"}))
        self.assertIn(b'"type": "text"', client.messages[0]["message"])

    def test_hello_world_fallback_still_works(self):
        self.use(extra={"WHATSAPP_FALLBACK_TEMPLATE": "hello_world", "WHATSAPP_FALLBACK_LANGUAGE": "en_US"})
        self.tap(self.link())
        self.assertEqual(self.post.calls[0]["payload"]["template"], {"name": "hello_world", "language": {"code": "en_US"}})


if __name__ == "__main__":
    unittest.main()
