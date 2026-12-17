"""The medicine clock rules, checked on the 20 test labels."""

import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from jam_ubat.schedule import build_plan  # noqa: E402

TRUTH = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "eval" / "truth").glob("*.json")}
TODAY = date(2026, 12, 4)


def label(label_id):
    return {k: v for k, v in TRUTH[label_id].items() if not k.startswith("_") and k != "accept"}


def one(label_id):
    return build_plan([label(label_id)], TODAY)["medicines"][0]


class Clock(unittest.TestCase):
    def test_demo_five_labels(self):
        ids = ["L01-metformin", "L02-amlodipine", "L03-simvastatin", "L04-paracetamol", "L05-furosemide-smudged-dose"]
        plan = build_plan([label(i) for i in ids], TODAY)
        self.assertEqual(plan["clock"], {"morning": [1, 2], "noon": [], "evening": [1], "bedtime": [3]})
        self.assertEqual(plan["as_needed"], [4])
        self.assertEqual(plan["check"], [5])
        self.assertEqual([m["colour"] for m in plan["medicines"]], ["red", "blue", "green", "orange", "purple"])

    def test_printed_times_are_used(self):
        med = one("L01-metformin")
        self.assertEqual(med["slots"], ["morning", "evening"])
        self.assertEqual(med["meal"], "after_food")
        self.assertNotIn("default_times", med["notes"])

    def test_bedtime_and_noon(self):
        self.assertEqual(one("L03-simvastatin")["slots"], ["bedtime"])
        self.assertEqual(one("L10-aspirin")["slots"], ["noon"])
        self.assertEqual(one("L09-atorvastatin")["slots"], ["evening"])

    def test_no_printed_time_uses_default_and_says_so(self):
        med = one("L08-losartan")
        self.assertEqual(med["slots"], ["morning"])
        self.assertIn("default_times", med["notes"])
        self.assertEqual(one("L11-amoxicillin")["slots"], ["morning", "noon", "evening"])

    def test_when_needed_is_never_on_the_clock(self):
        for label_id in ("L04-paracetamol", "L12-metoclopramide-name-visible", "L13-salbutamol-inhaler-photo", "L17-chlorpheniramine-prn"):
            med = one(label_id)
            self.assertEqual(med["status"], "as_needed", label_id)
            self.assertEqual(med["slots"], [], label_id)

    def test_unreadable_goes_to_pharmacist(self):
        for label_id, field in (("L05-furosemide-smudged-dose", "dose_amount"),
                                ("L19-perindopril-smudged-frequency", "times_per_day"),
                                ("L20-metoprolol-smudged-strength", "strength")):
            med = one(label_id)
            self.assertEqual(med["status"], "check", label_id)
            self.assertEqual(med["slots"], [], label_id)
            self.assertIn(f"unclear:{field}", med["notes"], label_id)

    def test_family_can_fix_an_unclear_dose(self):
        fixed = label("L05-furosemide-smudged-dose")
        fixed.update(dose_amount=1, unclear_fields=[])
        med = build_plan([fixed], TODAY)["medicines"][0]
        self.assertEqual(med["status"], "scheduled")
        self.assertEqual(med["slots"], ["morning"])


class Dates(unittest.TestCase):
    def test_run_out_and_refill(self):
        med = one("L01-metformin")          # 60 tablets, 1 x 2 a day, from 20 Nov
        self.assertEqual(med["run_out"], "2026-12-20")
        self.assertEqual(med["refill_by"], "2026-12-13")
        med = one("L16-bisoprolol-half")    # 15 tablets, half a day, from 1 Dec
        self.assertEqual(med["run_out"], "2026-12-31")
        med = one("L14-lactulose-syrup")    # 100 ml, 15 ml a day, from 24 Nov
        self.assertEqual(med["run_out"], "2026-11-30")

    def test_course_has_end_date_and_no_refill(self):
        med = one("L11-amoxicillin")        # 5 days from 1 Dec
        self.assertEqual(med["course_end"], "2026-12-05")
        self.assertIsNone(med["refill_by"])
        self.assertIn("course:5", med["notes"])

    def test_week_stops_when_the_course_ends(self):
        plan = build_plan([label("L11-amoxicillin")], TODAY)
        days_with_medicine = [d["date"] for d in plan["week"] if d["slots"]["morning"]]
        self.assertEqual(days_with_medicine, ["2026-12-04", "2026-12-05"])
        self.assertEqual(len(plan["week"]), 7)
        self.assertEqual(plan["week"][0]["weekday"], 4)  # Friday


class Edges(unittest.TestCase):
    def test_empty_and_strange_labels_do_not_crash(self):
        plan = build_plan([{}], TODAY)
        self.assertEqual(plan["medicines"][0]["status"], "check")
        plan = build_plan([{"drug_name": "X", "strength": "1mg", "dose_amount": 1, "dose_unit": "tablet", "times_per_day": 6}], TODAY)
        self.assertIn("too_many_times", plan["medicines"][0]["notes"])
        plan = build_plan([{"drug_name": "X", "strength": "1mg", "dose_amount": 1, "dose_unit": "tablet", "times_per_day": 2,
                            "printed_times": ["bedtime"], "dispensed_date": "not a date"}], TODAY)
        med = plan["medicines"][0]
        self.assertIn("times_mismatch", med["notes"])
        self.assertEqual(med["start"], "2026-12-04")


if __name__ == "__main__":
    unittest.main()
