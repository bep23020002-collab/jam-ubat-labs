"""The second check against the MOH medicine list: it marks possible misreads unclear and never fills anything in."""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from jam_ubat import formulary  # noqa: E402

TRUTH = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "eval" / "truth").glob("*.json")}


def label(name, strength, **more):
    return {"drug_name": name, "strength": strength, "unclear_fields": [], **more}


class Formulary(unittest.TestCase):
    def check(self, lab):
        problems = []
        hint = formulary.check(lab, problems)
        return lab, hint, problems

    def test_every_test_label_passes_unchanged(self):
        # The 20 test labels are all real medicines at real strengths: the check must not touch any of them.
        for name, truth in TRUTH.items():
            lab = {k: v for k, v in truth.items() if not k.startswith("_") and k != "accept"}
            before = copy.deepcopy(lab)
            after, _, problems = self.check(lab)
            self.assertEqual(after, before, name)
            self.assertEqual(problems, [], name)

    def test_british_and_international_names_are_the_same_medicine(self):
        for name in ("FUROSEMIDE", "ASPIRIN", "FRUSEMIDE"):
            self.assertEqual(formulary.find(name)[1], "exact", name)
        self.assertEqual(formulary.find("METFORMIN HCL")[0], "METFORMIN")
        self.assertEqual(formulary.find("CALCIUM CARBONATE")[0], "CALCIUM CARBONATE")

    def test_a_near_miss_name_is_unclear_not_corrected(self):
        lab, hint, problems = self.check(label("METFROMIN", "500mg"))
        self.assertIsNone(lab["drug_name"])
        self.assertIn("drug_name", lab["unclear_fields"])
        self.assertEqual(hint["suggestion"], "METFORMIN")
        self.assertEqual(hint["read_name"], "METFROMIN")
        self.assertTrue(problems)

    def test_a_quietly_corrected_name_is_caught_from_the_printed_words(self):
        # The model copied "METFROMIN" as printed but answered "METFORMIN": the family decides, not the model.
        lab, hint, _ = self.check(label("METFORMIN", "500mg", evidence={"name_text": "METFROMIN 500mg TABLET"}))
        self.assertIsNone(lab["drug_name"])
        self.assertEqual((hint["read_name"], hint["suggestion"]), ("METFROMIN", "METFORMIN"))

    def test_a_brand_turned_into_a_generic_is_caught(self):
        lab, hint, _ = self.check(label("METFORMIN", "500mg", evidence={"name_text": "GLUCOPHAGE 500mg"}))
        self.assertIsNone(lab["drug_name"])
        self.assertEqual(hint["read_name"], "GLUCOPHAGE")

    def test_salt_and_form_words_on_the_printed_line_are_fine(self):
        lab, _, problems = self.check(label("LOSARTAN", "50mg", evidence={"name_text": "Losartan Potassium 50 mg Tab"}))
        self.assertEqual((lab["drug_name"], problems), ("LOSARTAN", []))

    def test_a_far_strength_is_unclear(self):
        lab, hint, _ = self.check(label("METFORMIN", "5000mg"))
        self.assertIsNone(lab["strength"])
        self.assertIn("strength", lab["unclear_fields"])
        self.assertEqual(hint["read_strength"], "5000mg")
        self.assertIn("500mg", hint["listed_strengths"])

    def test_an_unlisted_but_plausible_strength_is_kept(self):
        # The hospital list has Amlodipine 10mg only; 5mg is a real strength and must stay.
        lab, _, problems = self.check(label("AMLODIPINE", "5mg"))
        self.assertEqual(lab["strength"], "5mg")
        self.assertEqual(problems, [])

    def test_medicines_not_on_the_list_are_left_alone(self):
        lab, hint, problems = self.check(label("ZYXOPRAM", "10mg"))
        self.assertEqual((lab["drug_name"], lab["strength"], problems), ("ZYXOPRAM", "10mg", []))
        self.assertNotIn("suggestion", hint)

    def test_different_units_are_not_compared(self):
        lab, _, problems = self.check(label("SALBUTAMOL", "100mcg"))  # listed as 100mcg/dose
        self.assertEqual((lab["strength"], problems), ("100mcg", []))


if __name__ == "__main__":
    unittest.main()
