"""The "What do I take now?" card (frontend/now.js): which time of day it shows, from the phone's clock."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/now.js");
const input = JSON.parse(require("fs").readFileSync(0, "utf8"));
const out = input.times.map((hhmm) => {
  const [h, m] = hhmm.split(":").map(Number);
  const d = new Date(2026, 11, 15, h, m);
  const p = window.JamNow.pick(input.plan, d);
  return p ? `${p.kind}:${p.slot}` : null;
});
process.stdout.write(JSON.stringify(out));
"""

TIMES = {"morning": "08:00", "noon": "13:00", "evening": "19:00", "bedtime": "22:00"}


def pick(clock, times):
    plan = {"clock": clock, "slot_times": TIMES}
    result = subprocess.run(["node", "-e", HARNESS, str(ROOT)], input=json.dumps({"plan": plan, "times": times}),
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class NowCard(unittest.TestCase):
    def test_morning_and_evening_medicines(self):
        clock = {"morning": [1], "noon": [], "evening": [1, 2], "bedtime": []}
        got = pick(clock, ["05:00", "07:00", "09:30", "10:30", "13:00", "18:00", "20:30", "21:30", "23:59"])
        self.assertEqual(got, [
            "next:morning",      # early: the next one is the morning
            "now:morning",       # an hour before 08:00 already counts
            "now:morning",       # 90 minutes late is still today's morning dose
            "next:evening",      # no noon medicine: skip to the evening
            "next:evening",
            "now:evening",
            "now:evening",
            "tomorrow:morning",  # after the evening window, the next is tomorrow morning
            "tomorrow:morning",
        ])

    def test_bedtime_wins_when_two_windows_overlap(self):
        clock = {"morning": [], "noon": [], "evening": [1], "bedtime": [2]}
        self.assertEqual(pick(clock, ["21:00", "22:30"]), ["now:bedtime", "now:bedtime"])

    def test_nothing_on_the_clock(self):
        clock = {"morning": [], "noon": [], "evening": [], "bedtime": []}
        self.assertEqual(pick(clock, ["08:00"]), [None])

    def test_page_loads_now_before_app(self):
        html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index('src="now.js"'), html.index('src="app.js"'))


if __name__ == "__main__":
    unittest.main()


DAYS_HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/now.js");
const input = JSON.parse(require("fs").readFileSync(0, "utf8"));
const out = input.dates.map(([y, mo, d, h, mi]) => {
  const date = new Date(y, mo - 1, d, h, mi);
  const p = window.JamNow.pick(input.plan, date);
  return { clock: window.JamNow.activeClock(input.plan, date), all: window.JamNow.activeClock(input.plan, date, true),
           pick: p ? `${p.kind}:${p.slot}:${p.day.getDate()}` : null };
});
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class SomeDaysOnly(unittest.TestCase):
    """A doctor's comment (15 Dec): A on Mon, Wed, Fri; B on Sat and Sun. Today shows only that day's medicines."""

    PLAN = {"clock": {"morning": [1, 2], "noon": [], "evening": [3], "bedtime": []}, "slot_times": TIMES,
            "medicines": [{"number": 1, "days": [0, 2, 4]}, {"number": 2, "days": None},
                          {"number": 3, "days": [5, 6]}]}

    def run_js(self, dates):
        result = subprocess.run(["node", "-e", DAYS_HARNESS, str(ROOT)],
                                input=json.dumps({"plan": self.PLAN, "dates": dates}),
                                capture_output=True, text=True, check=True)
        return json.loads(result.stdout)

    def test_each_day_shows_its_own_medicines(self):
        mon, tue, sat = self.run_js([[2026, 12, 14, 9, 0], [2026, 12, 15, 9, 0], [2026, 12, 19, 9, 0]])
        self.assertEqual(mon["clock"]["morning"], [1, 2])
        self.assertEqual(mon["clock"]["evening"], [])
        self.assertEqual(tue["clock"]["morning"], [2])
        self.assertEqual(sat["clock"]["morning"], [2])
        self.assertEqual(sat["clock"]["evening"], [3])
        self.assertEqual(tue["all"]["morning"], [1, 2])          # the whole-day chart keeps every medicine

    def test_tomorrow_uses_tomorrows_medicines(self):
        # Friday 23:00: tomorrow (Saturday) starts with the morning; Saturday 23:00: Sunday morning.
        fri, sat_night = self.run_js([[2026, 12, 18, 23, 0], [2026, 12, 19, 23, 0]])
        self.assertEqual(fri["pick"], "tomorrow:morning:19")
        self.assertEqual(sat_night["pick"], "tomorrow:morning:20")
