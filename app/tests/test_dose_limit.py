"""Extreme test, 17 Dec: more than 20 tablets or capsules at one time never reaches the clock.

A hand-made /plan call with dose_amount 50 was put on the clock; a model can also read the box quantity as the dose.
"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from jam_ubat.schema import MAX_SOLID_DOSE, normalize  # noqa: E402
from jam_ubat.schedule import build_plan  # noqa: E402

BASE = {"drug_name": "METFORMIN", "strength": "500mg", "dose_unit": "tablet", "times_per_day": 2}


class DoseLimit(unittest.TestCase):
    def test_50_tablets_from_the_page_is_removed_and_flagged(self):
        label, problems = normalize({**BASE, "dose_amount": 50}, allow_confirmed=True)
        self.assertIsNone(label["dose_amount"])
        self.assertIn("dose_amount", label["unclear_fields"])
        self.assertTrue(any("not believable" in p for p in problems))

    def test_confirming_the_field_does_not_let_50_through(self):
        label, _ = normalize({**BASE, "dose_amount": 50, "confirmed_fields": ["dose_amount"]}, allow_confirmed=True)
        self.assertIsNone(label["dose_amount"])

    def test_capsules_too(self):
        label, _ = normalize({**BASE, "dose_unit": "capsule", "dose_amount": 21})
        self.assertIsNone(label["dose_amount"])

    def test_up_to_the_limit_is_kept(self):
        for amount in (0.5, 1, 2, MAX_SOLID_DOSE):
            label, _ = normalize({**BASE, "dose_amount": amount})
            self.assertEqual(label["dose_amount"], amount)

    def test_small_chinese_pills_ml_and_units_are_left_alone(self):
        for unit, amount in (("pill", 30), ("ml", 25), ("drop", 40)):
            label, _ = normalize({**BASE, "dose_unit": unit, "dose_amount": amount})
            self.assertEqual(label["dose_amount"], amount, unit)

    def test_the_plan_does_not_put_it_on_the_clock(self):
        label, _ = normalize({**BASE, "dose_amount": 50}, allow_confirmed=True)
        plan = build_plan([label], today=date(2026, 12, 17))
        self.assertNotEqual(plan["medicines"][0]["status"], "scheduled")


if __name__ == "__main__":
    unittest.main()
