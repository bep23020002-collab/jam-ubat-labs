"""Checks that the scoring catches the mistakes we care about. Run: python3 -m unittest -v"""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "backend"))

from run_eval import load_truths, truth_as_prediction  # noqa: E402
from score import report_markdown, score_all, score_case, summarize  # noqa: E402
from jam_ubat.schema import LABEL_SCHEMA, normalize  # noqa: E402

TRUTHS = load_truths()


def pred_of(label_id, **changes):
    pred = copy.deepcopy(truth_as_prediction(TRUTHS[label_id]))
    pred.update(changes)
    return pred


def kinds(result):
    return {f["field"]: f["kind"] for f in result["fields"] if f["kind"] != "correct"}


class TestSet(unittest.TestCase):
    def test_twenty_labels_with_images(self):
        self.assertEqual(len(TRUTHS), 20)
        for truth in TRUTHS.values():
            self.assertTrue((ROOT / "eval" / truth["_image"]).exists(), truth["_id"])

    def test_truths_fit_the_schema(self):
        for truth in TRUTHS.values():
            label, problems = normalize(truth_as_prediction(truth))
            self.assertEqual(problems, [], truth["_id"])
            for key in ("drug_name", "dose_amount", "printed_times", "unclear_fields"):
                self.assertEqual(label[key], truth[key], f"{truth['_id']} {key}")


class Scoring(unittest.TestCase):
    def test_perfect_answers_score_100(self):
        preds = {k: truth_as_prediction(v) for k, v in TRUTHS.items()}
        summary = summarize(score_all(TRUTHS, preds))
        self.assertEqual(summary["field_accuracy"], 1.0)
        self.assertEqual(summary["labels_all_correct"], 20)
        self.assertEqual(summary["unclear_fields_flagged"], summary["unclear_fields_total"])
        self.assertEqual(summary["unclear_fields_total"], 3)
        self.assertEqual(summary["critical_errors"], 0)

    def test_guessing_a_smudged_dose_is_invented_and_critical(self):
        result = score_case(TRUTHS["L05-furosemide-smudged-dose"],
                            pred_of("L05-furosemide-smudged-dose", dose_amount=1, unclear_fields=[]))
        self.assertEqual(kinds(result), {"dose_amount": "invented"})
        self.assertTrue(result["critical"])

    def test_empty_but_unflagged_is_not_critical(self):
        result = score_case(TRUTHS["L19-perindopril-smudged-frequency"],
                            pred_of("L19-perindopril-smudged-frequency", unclear_fields=[]))
        self.assertEqual(kinds(result), {"times_per_day": "not_flagged"})
        self.assertFalse(result["critical"])

    def test_when_needed_put_on_schedule_is_critical(self):
        result = score_case(TRUTHS["L04-paracetamol"],
                            pred_of("L04-paracetamol", as_needed=False, times_per_day=3))
        self.assertEqual(set(kinds(result)), {"as_needed", "times_per_day"})
        self.assertEqual(len(result["critical"]), 2)

    def test_name_or_ic_in_output_is_a_leak(self):
        result = score_case(TRUTHS["L12-metoclopramide-name-visible"],
                            pred_of("L12-metoclopramide-name-visible", warnings=["For Contoh Pesakit"]))
        self.assertEqual(len(result["pii_leaks"]), 1)
        result = score_case(TRUTHS["L12-metoclopramide-name-visible"],
                            pred_of("L12-metoclopramide-name-visible", indication="IC 500101-00-0000"))
        self.assertEqual(len(result["pii_leaks"]), 1)
        self.assertFalse(result["all_correct"])

    def test_name_and_strength_are_compared_loosely(self):
        result = score_case(TRUTHS["L01-metformin"],
                            pred_of("L01-metformin", drug_name="Metformin Tablet", strength="500 mg"))
        self.assertEqual(kinds(result), {})

    def test_other_accepted_answers(self):
        result = score_case(TRUTHS["L13-salbutamol-inhaler-photo"],
                            pred_of("L13-salbutamol-inhaler-photo", quantity=200))
        self.assertEqual(kinds(result), {})

    def test_report_lists_mistakes(self):
        preds = {k: truth_as_prediction(v) for k, v in TRUTHS.items()}
        preds["L05-furosemide-smudged-dose"]["dose_amount"] = 1
        results = score_all(TRUTHS, preds)
        report = report_markdown(summarize(results, [2.0, 3.0]), results, "t")
        self.assertIn("**invented**", report)
        self.assertIn("2.5 / 3.0", report)


class Normalize(unittest.TestCase):
    def test_fractions_and_bad_values(self):
        label, problems = normalize({"dose_amount": "½", "form": "banana", "printed_times": ["evening", "morning", "lunch"],
                                     "dispensed_date": "20/11/2026", "drug_name": "metformin"})
        self.assertEqual(label["dose_amount"], 0.5)
        self.assertIsNone(label["form"])
        self.assertEqual(label["printed_times"], ["morning", "evening"])
        self.assertIsNone(label["dispensed_date"])
        self.assertEqual(label["drug_name"], "METFORMIN")
        self.assertEqual(len(problems), 3)

    def test_flagged_field_with_value_is_cleared(self):
        label, problems = normalize({"dose_amount": 1, "unclear_fields": ["dose_amount"]})
        self.assertIsNone(label["dose_amount"])
        self.assertEqual(problems, ["dose_amount: listed as unclear but has a value (value removed)"])

    def test_unreadable_evidence_clears_and_flags_the_field(self):
        label, problems = normalize({"dose_amount": 1, "times_per_day": 1, "strength": "40mg",
                                     "evidence": {"dose_text": "Take [unreadable] tablet(s)",
                                                  "frequency_text": "once daily", "strength_text": "40mg"}})
        self.assertIsNone(label["dose_amount"])
        self.assertEqual(label["unclear_fields"], ["dose_amount"])
        self.assertEqual(label["times_per_day"], 1)
        label, _ = normalize({"as_needed": True, "max_times_per_day": 3,
                              "evidence": {"dose_text": "1 tab", "frequency_text": "up to [unreadable] times", "strength_text": ""}})
        self.assertIsNone(label["max_times_per_day"])
        self.assertEqual(label["unclear_fields"], ["max_times_per_day"])

    def test_value_must_be_backed_by_copied_words(self):
        label, _ = normalize({"dose_amount": 1, "times_per_day": 1,
                              "evidence": {"dose_text": "Makan 1 biji", "frequency_text": "kali sehari, daily", "strength_text": "4mg"}})
        self.assertIsNone(label["times_per_day"])
        self.assertEqual(label["unclear_fields"], ["times_per_day"])
        for text, times in (("2 kali sehari", 2), ("Take 1 tab OD", 1), ("BD", 2), ("sekali sehari", 1), ("once daily", 1),
                            ("Take 1 tablet daily", 1), ("ON", 1), ("Setiap malam", 1), ("每晚", 1)):
            label, _ = normalize({"dose_amount": 1, "times_per_day": times,
                                  "evidence": {"dose_text": "1 tab", "frequency_text": text, "strength_text": ""}})
            self.assertEqual(label["times_per_day"], times, text)
        label, _ = normalize({"dose_amount": 1, "times_per_day": 1,
                              "evidence": {"dose_text": "Take tablet(s)", "frequency_text": "OD", "strength_text": ""}})
        self.assertIsNone(label["dose_amount"])

    def test_family_confirmed_value_survives_the_guards(self):
        smudged = {"dose_amount": 1, "times_per_day": 1, "strength": "40mg", "drug_name": "FUROSEMIDE",
                   "evidence": {"dose_text": "Take [unreadable] tablet(s)", "frequency_text": "once daily", "strength_text": "40mg"}}
        label, _ = normalize(dict(smudged, confirmed_fields=["dose_amount"]), allow_confirmed=True)
        self.assertEqual(label["dose_amount"], 1)
        self.assertEqual(label["unclear_fields"], [])
        # The model can never mark its own guess as confirmed.
        label, _ = normalize(dict(smudged, confirmed_fields=["dose_amount"]))
        self.assertIsNone(label["dose_amount"])
        self.assertEqual(label["unclear_fields"], ["dose_amount"])

    def test_schema_is_valid_json_and_lists_every_key_as_required(self):
        json.dumps(LABEL_SCHEMA)
        self.assertEqual(set(LABEL_SCHEMA["required"]), set(LABEL_SCHEMA["properties"]))


class Reader(unittest.TestCase):
    """read_label with a stand-in for the Bedrock client, so it runs without AWS."""

    class FakeClient:
        def __init__(self, tool_input):
            self.tool_input, self.request = tool_input, None

        def converse(self, **request):
            if "toolConfig" not in request:   # the parallel transcription (reader.transcribe)
                return {"output": {"message": {"content": [{"text": ""}]}}}
            self.request = request
            return {"output": {"message": {"content": [
                {"text": "Recording the label."},
                {"toolUse": {"toolUseId": "t1", "name": "record_label", "input": self.tool_input}},
            ]}}, "usage": {"inputTokens": 1500, "outputTokens": 200}, "stopReason": "tool_use"}

    def test_request_forces_the_tool_and_answer_is_normalized(self):
        from jam_ubat.reader import read_label
        client = self.FakeClient({"drug_name": "furosemide", "dose_amount": None, "unclear_fields": ["dose_amount"],
                                  "printed_times": ["morning"], "as_needed": False})
        result = read_label(b"png-bytes", "png", model_id="test-model", client=client,
                            guardrail={"guardrailIdentifier": "g1", "guardrailVersion": "1"})
        req = client.request
        self.assertEqual(req["modelId"], "test-model")
        self.assertEqual(req["toolConfig"]["toolChoice"], {"tool": {"name": "record_label"}})
        self.assertEqual(req["messages"][0]["content"][0]["image"]["source"]["bytes"], b"png-bytes")
        self.assertEqual(req["guardrailConfig"]["guardrailIdentifier"], "g1")
        self.assertEqual(result["label"]["drug_name"], "FUROSEMIDE")
        self.assertEqual(result["label"]["unclear_fields"], ["dose_amount"])
        self.assertEqual(result["problems"], [])

    def test_no_tool_call_is_an_error(self):
        from jam_ubat.reader import read_label

        class NoTool:
            def converse(self, **_):
                return {"output": {"message": {"content": [{"text": "I can't read this."}]}}, "stopReason": "end_turn"}

        with self.assertRaises(RuntimeError):
            read_label(b"x", model_id="m", client=NoTool())


if __name__ == "__main__":
    unittest.main()


class Creams(unittest.TestCase):
    """Feedback from a real user: a cream for the skin has no dose number and must still go on the clock."""

    def test_cream_without_a_dose_number_is_not_unclear(self):
        from jam_ubat.schema import normalize
        raw = {"evidence": {"dose_text": "Sapu nipis", "frequency_text": "2 kali sehari", "strength_text": "0.1%"},
               "drug_name": "BETAMETHASONE", "strength": "0.1%", "form": "cream", "dose_amount": 1, "dose_unit": None,
               "times_per_day": 2, "printed_times": [], "unclear_fields": ["dose_amount"]}
        label, _ = normalize(raw)
        self.assertEqual(label["dose_unit"], "application")
        self.assertIsNone(label["dose_amount"])
        self.assertEqual(label["unclear_fields"], [])

    def test_smudged_cream_frequency_is_still_unclear(self):
        from jam_ubat.schema import normalize
        raw = {"evidence": {"dose_text": "Sapu nipis", "frequency_text": "[unreadable] kali sehari", "strength_text": "0.1%"},
               "drug_name": "BETAMETHASONE", "strength": "0.1%", "form": "cream", "times_per_day": 2}
        label, _ = normalize(raw)
        self.assertIn("times_per_day", label["unclear_fields"])

    def test_cream_goes_on_the_clock(self):
        from jam_ubat.schedule import build_plan
        from datetime import date
        cream = {"drug_name": "BETAMETHASONE", "strength": "0.1%", "form": "cream", "dose_amount": None,
                 "dose_unit": "application", "times_per_day": 2, "printed_times": [], "quantity": 1, "unclear_fields": []}
        med = build_plan([cream], date(2026, 12, 7))["medicines"][0]
        self.assertEqual(med["status"], "scheduled")
        self.assertEqual(med["slots"], ["morning", "evening"])
        self.assertIsNone(med["run_out"])  # a tube has no tablet count to run out


class Units(unittest.TestCase):
    """Some medicines are counted (tablets, 粒, biji) and some measured (ml): a mix-up is never guessed between."""

    def read(self, **raw):
        from jam_ubat.schema import normalize
        base = {"drug_name": "X", "strength": "10mg", "dose_amount": 1, "times_per_day": 1,
                "evidence": {"name_text": "X 10mg", "dose_text": "", "frequency_text": "once daily", "strength_text": "10mg"}}
        evidence = {**base["evidence"], **raw.pop("evidence", {})}
        return normalize({**base, **raw, "evidence": evidence})

    def test_matching_units_are_kept(self):
        for form, unit, text in (("tablet", "tablet", "Makan 1 biji"), ("capsule", "capsule", "Makan 1 biji"),
                                 ("capsule", "capsule", "Take 1 cap"), ("liquid", "ml", "Ambil 1 ml"),
                                 ("inhaler", "puff", "Inhale 1 puff"), ("tablet", "tablet", "每次1粒"),
                                 ("tablet", "tablet", "Take 1 tablet(s)")):
            label, problems = self.read(form=form, dose_unit=unit, evidence={"dose_text": text})
            self.assertEqual((label["dose_unit"], label["dose_amount"], label["unclear_fields"]), (unit, 1, []), text)

    def test_ml_for_a_counted_dose_is_unclear(self):
        label, problems = self.read(form="tablet", dose_unit="ml", dose_amount=5, evidence={"dose_text": "Makan 1 biji"})
        self.assertIsNone(label["dose_amount"])
        self.assertIsNone(label["dose_unit"])
        self.assertIn("dose_amount", label["unclear_fields"])
        self.assertTrue(any("dose_unit" in p for p in problems))

    def test_tablets_for_a_measured_dose_is_unclear(self):
        label, _ = self.read(form="liquid", dose_unit="tablet", dose_amount=5, evidence={"dose_text": "Ambil 5 ml"})
        self.assertEqual((label["dose_amount"], label["unclear_fields"]), (None, ["dose_amount"]))

    def test_form_and_unit_disagree_when_the_words_say_nothing(self):
        label, _ = self.read(form="liquid", dose_unit="tablet", dose_amount=2, evidence={"dose_text": "Ambil 2"})
        self.assertIsNone(label["dose_amount"])

    def test_family_answer_wins(self):
        from jam_ubat.schema import normalize
        raw = {"drug_name": "X", "form": "liquid", "dose_amount": 10, "dose_unit": "ml", "times_per_day": 1,
               "confirmed_fields": ["dose_amount", "dose_unit"],
               "evidence": {"name_text": "X", "dose_text": "Makan [unreadable] biji", "frequency_text": "once daily", "strength_text": ""}}
        label, _ = normalize(raw, allow_confirmed=True)
        self.assertEqual((label["dose_amount"], label["dose_unit"], label["unclear_fields"]), (10, "ml", []))

    def test_one_bottle_or_inhaler_gives_no_refill_date(self):
        from jam_ubat.schedule import build_plan
        from datetime import date
        inhaler = {"drug_name": "BUDESONIDE", "strength": "200mcg", "form": "inhaler", "dose_amount": 2, "dose_unit": "puff",
                   "times_per_day": 2, "printed_times": [], "quantity": 1, "unclear_fields": []}
        med = build_plan([inhaler], date(2026, 12, 7))["medicines"][0]
        self.assertEqual(med["status"], "scheduled")
        self.assertIsNone(med["run_out"])  # before: 1 inhaler / 4 puffs a day said "runs out today"


if __name__ == "__main__":
    unittest.main()
