"""The phone-alarm calendar file (frontend/ics.js), built with Node from a real plan."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from jam_ubat.schedule import build_plan  # noqa: E402

TRUTH = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "eval" / "truth").glob("*.json")}

HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/i18n.js");
require(process.argv[1] + "/frontend/ics.js");
const input = JSON.parse(require("fs").readFileSync(0, "utf8"));
const t = window.I18N[input.lang];
const out = window.buildIcs(input.plan, t, {
  now: new Date(input.now || "2026-12-04T08:00:00+08:00"),
  title: (m) => `${m.name} ${m.strength || ""}`.trim(),
  describe: (m) => `${t.colours[m.colour]} ${m.number}: ${m.name}`,
});
process.stdout.write(JSON.stringify(out));
"""


def label(label_id):
    return {k: v for k, v in TRUTH[label_id].items() if not k.startswith("_") and k != "accept"}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Calendar(unittest.TestCase):
    def build(self, ids, lang="zh", now=None, change=None):
        labels = [label(i) for i in ids]
        for item, values in (change or {}).items():
            labels[item].update(values)
        plan = build_plan(labels, date(2026, 12, 4))
        # The phone's time zone (Malaysia), so the results do not depend on where the tests run.
        env = {**os.environ, "TZ": "Asia/Kuala_Lumpur"}
        result = subprocess.run(["node", "-e", HARNESS, str(ROOT)],
                                input=json.dumps({"plan": plan, "lang": lang, "now": now}),
                                capture_output=True, text=True, check=True, env=env)
        out = json.loads(result.stdout)
        return out["text"], out["events"]

    def test_demo_labels_make_daily_alarms_and_refills(self):
        ids = ["L01-metformin", "L02-amlodipine", "L03-simvastatin", "L04-paracetamol", "L05-furosemide-smudged-dose"]
        text, events = self.build(ids)
        # 3 times of day have medicine (morning, evening, bedtime) + 3 refill reminders (metformin, amlodipine, simvastatin).
        self.assertEqual(events, 6)
        self.assertEqual(text.count("BEGIN:VEVENT"), 6)
        # Each medicine time rings twice (now and 10 minutes later, a tester's idea); refill days ring once.
        self.assertEqual(text.count("BEGIN:VEVENT"), 6)
        self.assertEqual(text.count("BEGIN:VALARM"), 9)
        self.assertEqual(text.count("TRIGGER:PT10M"), 3)
        self.assertEqual(text.count("RRULE:FREQ=DAILY;UNTIL=20270102T235959"), 3)
        self.assertIn("DTSTART:20261204T080000", text)
        self.assertIn("DTSTART:20261204T220000", text)
        self.assertNotIn("T130000", text)  # nothing at noon
        self.assertIn("DTSTART:20261213T090000", text)  # metformin refill date
        unfolded = text.replace("\r\n ", "")
        self.assertIn("SUMMARY:💊 08:00 早上吃药", unfolded)
        self.assertNotIn("PARACETAMOL", unfolded)  # when-needed: never a fixed alarm
        self.assertNotIn("FUROSEMIDE", unfolded)   # unreadable dose: never an alarm

    def test_file_follows_the_format(self):
        text, _ = self.build(["L01-metformin", "L14-lactulose-syrup"], lang="ta")
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        for line in text.split("\r\n"):
            self.assertLessEqual(len(line.encode("utf-8")), 75, line)
        for block in ("VCALENDAR", "VEVENT", "VALARM"):
            self.assertEqual(text.count(f"BEGIN:{block}"), text.count(f"END:{block}"), block)

    def test_short_course_stops_on_its_last_day(self):
        text, events = self.build(["L01-metformin", "L11-amoxicillin"], lang="en")
        self.assertIn("RRULE:FREQ=DAILY;UNTIL=20261205T235959", text)  # amoxicillin ends 5 Dec
        self.assertIn("RRULE:FREQ=DAILY;UNTIL=20270102T235959", text)  # metformin keeps going
        # Daily alarms: metformin morning + evening (30 days); amoxicillin morning + noon + evening (to 5 Dec),
        # kept separate because they stop on different days. Plus 1 refill reminder for metformin.
        self.assertEqual(events, 6)
        self.assertEqual(text.count("UNTIL=20261205T235959"), 3)

    def test_refill_already_due_rings_at_the_next_9am(self):
        # An old label: metformin given out on 1 Nov has run low before the clock is made on 4 Dec.
        old = {0: {"dispensed_date": "2026-11-01"}}
        made_early, _ = self.build(["L01-metformin"], lang="en", now="2026-12-04T07:30:00+08:00", change=old)
        self.assertIn("DTSTART:20261204T090000", made_early)  # before 09:00: rings today at 09:00
        made_late, _ = self.build(["L01-metformin"], lang="en", now="2026-12-04T10:15:00+08:00", change=old)
        self.assertNotIn("DTSTART:20261204T090000", made_late)  # 09:00 today has passed: it would never ring
        self.assertIn("DTSTART:20261205T090000", made_late)     # so it rings tomorrow at 09:00

    def test_refill_in_the_future_keeps_its_date(self):
        made_late, _ = self.build(["L01-metformin"], lang="en", now="2026-12-04T10:15:00+08:00")
        self.assertIn("DTSTART:20261213T090000", made_late)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class SomeDaysOnly(unittest.TestCase):
    """A doctor's comment (15 Dec): some medicines only on some days. They get a weekly alarm on those days."""

    build = Calendar.build

    def test_chosen_days_ring_weekly_from_the_first_matching_day(self):
        # 4 Dec 2026 is a Friday. Metformin every day; amlodipine Mon, Wed, Fri; simvastatin Mondays only.
        text, _ = self.build(["L01-metformin", "L02-amlodipine", "L03-simvastatin"], lang="en",
                             change={1: {"days": [0, 2, 4]}, 2: {"days": [0]}})
        self.assertIn("RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;UNTIL=20270102T235959", text)
        self.assertIn("RRULE:FREQ=WEEKLY;BYDAY=MO;UNTIL=20270102T235959", text)
        self.assertIn("RRULE:FREQ=DAILY;UNTIL=20270102T235959", text)          # metformin still daily
        self.assertIn("DTSTART:20261207T220000", text)                          # simvastatin: first Monday, bedtime
