"""'I've taken it' (frontend/taken.js) and what is sent to Grandma's button (frontend/device.js), run with Node."""

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/now.js");
require(process.argv[1] + "/frontend/taken.js");
require(process.argv[1] + "/frontend/device.js");
const data = {};
const store = { getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); } };
const at = (d, h, m) => new Date(2026, 11, d, h, m);
const T = window.JamTaken;
const out = {};
out.first = T.mark(store, "morning", at(15, 8, 12));
out.second = T.mark(store, "morning", at(15, 9, 40));
out.evening = T.mark(store, "evening", at(15, 19, 5));
out.today = T.load(store, at(15, 20, 0));
out.nextDay = T.load(store, at(16, 7, 0));
T.undo(store, "evening", at(15, 20, 0));
out.afterUndo = T.load(store, at(15, 20, 1));
// A week: morning 08:00 and evening 19:00; clock started 10 Dec; today 15 Dec 20:00.
const week = {};
const wstore = { getItem: (k) => (k in week ? week[k] : null), setItem: (k, v) => { week[k] = String(v); } };
for (const [d, slot] of [[10, "morning"], [10, "evening"], [11, "morning"], [13, "morning"], [13, "evening"], [15, "morning"]]) {
  T.mark(wstore, slot, at(d, slot === "morning" ? 8 : 19, 5));
}
out.week = T.week(wstore, at(15, 20, 0), { morning: "08:00", evening: "19:00" }, "2026-12-10");
out.weekMorningOnly = T.week(wstore, at(15, 7, 0), { morning: "08:00", evening: "19:00" }, "2026-12-15");
T.mark(wstore, "morning", at(1, 8, 0));                 // a mark 14 days later is dropped from storage...
T.mark(wstore, "morning", at(29, 8, 0));
out.oldDropped = !JSON.parse(week["jamubat.taken.v2"]).days["2026-12-01"];
// The first version kept only today: its marks are still read.
const v1 = { "jamubat.taken.v1": JSON.stringify({ day: "2026-12-15", slots: { noon: "13:02" } }) };
const v1store = { getItem: (k) => (k in v1 ? v1[k] : null), setItem: (k, v) => { v1[k] = String(v); } };
out.fromV1 = T.load(v1store, at(15, 14, 0));
const broken = { getItem: () => "{not json", setItem: () => { throw new Error("full"); } };
out.broken = T.mark(broken, "noon", at(15, 13, 0));
const plan = {
  clock: { morning: [1], noon: [], evening: [1, 2], bedtime: [3] },
  slot_times: { morning: "07:30", noon: "13:00", evening: "19:00", bedtime: "22:00" },
  medicines: [{ number: 1 }, { number: 2 }, { number: 3, course_end: "2026-12-10" }],
};
out.payload = window.JamButton.payload(plan, at(15, 8, 30), "zh");
out.tamil = window.JamButton.payload(plan, at(15, 8, 30), "ta").lang;
out.supported = window.JamButton.supported();
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TakenAndButton(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = {**os.environ, "TZ": "Asia/Kuala_Lumpur"}
        result = subprocess.run(["node", "-e", HARNESS, str(ROOT)], capture_output=True, text=True, check=True, env=env)
        cls.out = json.loads(result.stdout)

    def test_first_press_saves_the_time(self):
        self.assertEqual(self.out["first"], {"taken": "08:12", "saved": True})

    def test_second_press_for_the_same_time_says_already_taken(self):
        self.assertEqual(self.out["second"], {"already": "08:12"})

    def test_each_time_of_day_on_its_own_and_a_new_day_starts_empty(self):
        self.assertEqual(self.out["today"], {"morning": "08:12", "evening": "19:05"})
        self.assertEqual(self.out["nextDay"], {})

    def test_pressed_by_mistake_can_be_undone(self):
        self.assertEqual(self.out["afterUndo"], {"morning": "08:12"})

    def test_blocked_storage_does_not_break_the_page(self):
        self.assertEqual(self.out["broken"], {"taken": "13:00", "saved": False})

    def test_the_button_gets_local_time_language_and_todays_times(self):
        p = self.out["payload"]
        self.assertEqual(p["now"], 1797323400)   # 15 Dec 2026 08:30 written as if UTC (the button has no time zone)
        self.assertEqual(p["lang"], "zh")
        # Noon has no medicine; bedtime's only medicine finished on 10 Dec, so the button stays quiet then.
        self.assertEqual(p["slots"], {"morning": "07:30", "noon": None, "evening": "19:00", "bedtime": None})

    def test_languages_the_button_cannot_speak_use_english(self):
        self.assertEqual(self.out["tamil"], "en")

    def test_the_week_counts_only_times_already_due_since_the_clock_started(self):
        w = self.out["week"]
        # 10-14 Dec: 5 days x 2 times = 10 due; 15 Dec at 20:00: both due. Taken: 2 + 1 + 0 + 2 + 0 + 1 = 6.
        self.assertEqual((w["taken"], w["due"]), (6, 12))
        self.assertEqual([d["day"] for d in w["days"]][0], "2026-12-10")   # nothing before the clock started
        # At 07:00 on the first day only the morning (from 60 minutes before) counts.
        self.assertEqual((self.out["weekMorningOnly"]["taken"], self.out["weekMorningOnly"]["due"]), (1, 1))

    def test_marks_older_than_14_days_are_dropped_and_old_saves_still_read(self):
        self.assertTrue(self.out["oldDropped"])
        self.assertEqual(self.out["fromV1"], {"noon": "13:02"})

    def test_no_bluetooth_means_no_button_box(self):
        self.assertFalse(self.out["supported"])


if __name__ == "__main__":
    unittest.main()
