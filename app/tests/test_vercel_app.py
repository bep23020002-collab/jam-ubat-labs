"""cloud/vercel_app.py: the trial version on Vercel (invite gate, static files, API through the same handlers)."""

import io
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "cloud"), str(ROOT / "dev"), str(ROOT / "backend"), str(ROOT / "tests")]
os.environ["JAM_ACCESS_CODE"] = "testcode"
import vercel_app  # noqa: E402
from anthropic_converse import AnthropicConverse  # noqa: E402
from test_anthropic_converse import LabelApi  # noqa: E402


def call(path, method="GET", query="", cookie="", body=b"", key="preview"):
    seen = {}

    def start_response(status, headers):
        seen["status"], seen["headers"] = int(status.split()[0]), dict(headers)

    environ = {"PATH_INFO": path, "REQUEST_METHOD": method, "QUERY_STRING": query, "HTTP_COOKIE": cookie,
               "HTTP_X_API_KEY": key, "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body)}
    out = b"".join(vercel_app.app(environ, start_response))
    return seen["status"], seen["headers"], out


INVITED = "jamubat_invite=testcode"


class Gate(unittest.TestCase):
    def test_page_needs_the_invite(self):
        self.assertEqual(call("/")[0], 403)
        self.assertEqual(call("/", query="code=wrong")[0], 403)
        status, headers, _ = call("/", query="code=testcode")
        self.assertEqual(status, 302)
        self.assertIn("jamubat_invite=testcode", headers["Set-Cookie"])
        status, headers, body = call("/", cookie=INVITED)
        self.assertEqual(status, 200)
        self.assertIn(b"Jam Ubat", body)

    def test_api_needs_the_invite(self):
        self.assertEqual(call("/api/plan", method="POST", body=b"{}")[0], 403)

    def test_static_files_stay_inside_frontend(self):
        self.assertEqual(call("/app.js")[0], 200)
        self.assertEqual(call("/app.js")[1]["Content-Type"], "text/javascript; charset=utf-8")
        self.assertEqual(call("/../backend/handlers.py")[0], 404)
        self.assertIn(b'"trial": true', call("/config.js")[2])
        self.assertNotIn(b"testcode", call("/config.js")[2])                 # no invite for strangers
        self.assertIn(b'"invite": "testcode"', call("/config.js", cookie=INVITED)[2])

    def test_config_is_json_even_with_odd_codes(self):
        # Codex, second review: the invite was pasted into JavaScript; quotes in it could run code.
        os.environ["JAM_ACCESS_CODE"] = 'a"},x:"</script>'
        try:
            body = call("/config.js", cookie='jamubat_invite=a"},x:"</script>')[2].decode()
            data = json.loads(body.split("=", 1)[1].strip().rstrip(";"))
            self.assertEqual(data["invite"], 'a"},x:"</script>')
        finally:
            os.environ["JAM_ACCESS_CODE"] = "testcode"
        self.assertEqual(call("/health")[2], b"ok")


class Api(unittest.TestCase):
    def setUp(self):
        self.saved = vercel_app.handlers._client
        vercel_app.handlers._client = AnthropicConverse(client=SimpleNamespace(messages=LabelApi()))

    def tearDown(self):
        vercel_app.handlers._client = self.saved

    def test_label_is_read(self):
        import base64
        photo = base64.b64encode((ROOT / "frontend" / "demo" / "label-1.jpg").read_bytes()).decode()
        body = json.dumps({"image_base64": photo, "format": "jpeg"}).encode()
        status, _, out = call("/api/read-label", method="POST", cookie=INVITED, body=body)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(out)["label"]["drug_name"], "METFORMIN")

    def test_daily_limit(self):
        os.environ["JAM_DAILY_LIMIT"] = "1"
        vercel_app._count.update(day=None, calls=0)
        try:
            self.assertNotEqual(call("/api/plan", method="POST", cookie=INVITED, body=b"{}")[0], 429)
            self.assertEqual(call("/api/plan", method="POST", cookie=INVITED, body=b"{}")[0], 429)
        finally:
            del os.environ["JAM_DAILY_LIMIT"]
            vercel_app._count.update(day=None, calls=0)


class IPhoneCalendar(unittest.TestCase):
    """iPhones get the page's calendar file from a short-lived address. Chrome on an iPhone fetches that address a
    second time with a plain GET and no cookie (trial request log, 15 Dec), so the address alone must serve it."""

    ICS = "BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nSUMMARY:早上吃药 08:00 Metformin\nEND:VEVENT\nEND:VCALENDAR\n"

    def post(self, text, cookie=INVITED):
        from urllib.parse import urlencode
        return call("/api/calendar", method="POST", cookie=cookie, key="", body=urlencode({"ics": text}).encode())

    def test_post_then_any_get_gets_the_same_file(self):
        status, headers, _ = self.post(self.ICS)
        self.assertEqual(status, 303)
        where = headers["Location"]
        self.assertTrue(where.startswith("/api/calendar/") and where.endswith("/jam-ubat-alarms.ics"))
        self.assertNotIn("Metformin", where)                      # request logs see scrambled text only
        for cookie in (INVITED, ""):                              # the second fetch carries no cookie
            status, headers, body = call(where, cookie=cookie, key="")
            self.assertEqual(status, 200)
            self.assertTrue(headers["Content-Type"].startswith("text/calendar"))
            self.assertIn("inline", headers["Content-Disposition"])
            self.assertEqual(body.decode("utf-8"), self.ICS.replace("\n", "\r\n"))

    def test_changed_or_old_addresses_serve_nothing(self):
        import calendar_echo
        where = self.post(self.ICS)[1]["Location"]
        token = where.split("/")[3]
        changed = token[:30] + ("A" if token[30] != "A" else "B") + token[31:]
        self.assertEqual(call(f"/api/calendar/{changed}/jam-ubat-alarms.ics")[0], 410)
        self.assertEqual(call("/api/calendar/nonsense/jam-ubat-alarms.ics")[0], 410)
        other = calendar_echo.seal(b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", "another-secret")
        self.assertEqual(call(f"/api/calendar/{other}/x.ics")[0], 410)
        old = calendar_echo.seal(self.ICS.encode(), "testcode", now=0)
        self.assertEqual(call(f"/api/calendar/{old}/x.ics")[0], 410)

    def test_needs_the_invite_but_no_ai_call(self):
        self.assertEqual(self.post(self.ICS, cookie="")[0], 403)
        vercel_app._count.update(day=None, calls=0)
        self.post(self.ICS)
        self.assertEqual(vercel_app._count["calls"], 0)

    def test_only_calendar_files(self):
        self.assertEqual(self.post("<html><script>alert(1)</script></html>")[0], 400)
        self.assertEqual(self.post("")[0], 400)
        self.assertEqual(self.post(self.ICS.replace("END:VCALENDAR", "X" * 300_000 + "\nEND:VCALENDAR"))[0], 413)

    def test_page_is_told_where_to_send_it(self):
        self.assertIn(b'"calendarUrl": "/api/calendar"', call("/config.js", cookie=INVITED)[2])

if __name__ == "__main__":
    unittest.main()
