"""Traditional Chinese medicine (TCM) and Chinese-language labels: units, the traditional flag, and the safety rules."""

import json
import shutil
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))
from jam_ubat.schedule import build_plan  # noqa: E402
from jam_ubat.schema import DOSE_UNITS, normalize  # noqa: E402
from score import score_all, summarize  # noqa: E402

EXTRA = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "eval" / "truth-extra").glob("*.json")}


def raw(**fields):
    base = {"evidence": {"name_text": "三七粉", "dose_text": "每次 3 克", "frequency_text": "一日 2 次", "strength_text": ""},
            "drug_name": "三七粉", "form": "other", "dose_amount": 3, "dose_unit": "gram", "times_per_day": 2,
            "printed_times": [], "meal": None, "as_needed": False, "traditional": True, "unclear_fields": []}
    base.update(fields)
    return base


def label(label_id):
    return {k: v for k, v in EXTRA[label_id].items() if not k.startswith("_") and k != "accept"}


class Units(unittest.TestCase):
    def test_tcm_units_exist(self):
        for unit in ("gram", "sachet", "pill", "drop", "teaspoon", "tablespoon", "vial"):
            self.assertIn(unit, DOSE_UNITS)

    def test_chinese_label_keeps_name_unit_and_flag(self):
        out, problems = normalize(raw())
        self.assertEqual(problems, [])
        self.assertEqual((out["drug_name"], out["dose_amount"], out["dose_unit"], out["traditional"]), ("三七粉", 3, "gram", True))

    def test_unit_that_contradicts_the_printed_words_is_not_trusted(self):
        out, problems = normalize(raw(dose_unit="tablet"))  # label says 克 (grams)
        self.assertIsNone(out["dose_amount"])
        self.assertIn("dose_amount", out["unclear_fields"])
        self.assertTrue(any("dose_unit" in p for p in problems))

    def test_pill_form_counts_as_tablet(self):
        out, problems = normalize(raw(form="pill", dose_unit="pill", dose_amount=8, times_per_day=3,
                                      evidence={"name_text": "六味地黄丸", "dose_text": "每次 8 丸", "frequency_text": "一日 3 次",
                                                "strength_text": ""}))
        self.assertEqual((out["form"], out["dose_unit"], out["dose_amount"]), ("tablet", "pill", 8))
        self.assertEqual(problems, [])

    def test_chinese_numerals_count_as_numbers(self):
        out, problems = normalize(raw(evidence={"name_text": "银翘解毒丸", "dose_text": "每次一丸", "frequency_text": "一日两次",
                                                "strength_text": ""}, drug_name="银翘解毒丸", dose_amount=1, dose_unit="pill"))
        self.assertEqual((out["dose_amount"], out["times_per_day"], out["unclear_fields"]), (1, 2, []))
        self.assertEqual(problems, [])

    def test_missing_chinese_count_is_not_trusted(self):
        # 一日次: the count before 次 is missing; the 一 in 一日 means "per day", not "once".
        out, _ = normalize(raw(evidence={"name_text": "三七粉", "dose_text": "每次 3 克", "frequency_text": "一日次",
                                         "strength_text": ""}))
        self.assertIsNone(out["times_per_day"])
        self.assertIn("times_per_day", out["unclear_fields"])
        out, _ = normalize(raw(evidence={"name_text": "三七粉", "dose_text": "每次克", "frequency_text": "一日 2 次",
                                         "strength_text": ""}))
        self.assertIn("dose_amount", out["unclear_fields"])

    def test_vial_unit(self):
        out, problems = normalize(raw(evidence={"name_text": "复方阿胶浆", "dose_text": "每次 1 支", "frequency_text": "一日 3 次",
                                                "strength_text": ""}, drug_name="复方阿胶浆", form="liquid",
                                      dose_amount=1, dose_unit="vial", times_per_day=3))
        self.assertEqual((out["dose_unit"], problems), ("vial", []))

    def test_food_instruction_must_come_from_copied_words(self):
        ev = {"name_text": "板蓝根颗粒", "dose_text": "每次 1 包", "frequency_text": "一日 2 次", "strength_text": ""}
        out, problems = normalize(raw(evidence={**ev, "meal_text": ""}, meal="before_food", dose_unit="sachet", dose_amount=1))
        self.assertIsNone(out["meal"])                                   # 早晚开水冲服 says nothing about food
        self.assertTrue(any(p.startswith("meal:") for p in problems))
        out, _ = normalize(raw(evidence={**ev, "meal_text": "饭后"}, meal=None, dose_unit="sachet", dose_amount=1))
        self.assertEqual(out["meal"], "after_food")                      # printed 饭后, model left it empty
        out, _ = normalize(raw(evidence={**ev, "meal_text": "SELEPAS MAKAN"}, meal="before_food", dose_unit="sachet", dose_amount=1))
        self.assertEqual(out["meal"], "after_food")                      # the printed words win
        out, _ = normalize(raw(evidence={**ev, "meal_text": "sebelum tidur"}, meal=None, dose_unit="sachet", dose_amount=1))
        self.assertIsNone(out["meal"])                                   # before SLEEP is not a food instruction

    def test_time_of_day_must_come_from_copied_words(self):
        ev = {"name_text": "ATORVASTATIN 40mg TAB", "dose_text": "Take 1 tab", "frequency_text": "ON", "strength_text": "40mg",
              "meal_text": "", "times_text": "ON"}
        out, _ = normalize(raw(evidence=ev, drug_name="ATORVASTATIN", dose_unit="tablet", dose_amount=1, times_per_day=1,
                               printed_times=["bedtime"], traditional=False))
        self.assertEqual(out["printed_times"], ["evening"])               # ON = at night, swapped from bedtime
        ev = {"name_text": "六味地黄丸", "dose_text": "每次 8 丸", "frequency_text": "一日 3 次", "strength_text": "",
              "meal_text": "饭前温开水送服", "times_text": ""}
        out, _ = normalize(raw(evidence=ev, drug_name="六味地黄丸", dose_unit="pill", dose_amount=8, times_per_day=3,
                               printed_times=["morning"]))
        self.assertEqual(out["printed_times"], [])                        # no time printed: not invented
        ev = {**ev, "times_text": "早晚"}
        out, _ = normalize(raw(evidence=ev, drug_name="六味地黄丸", dose_unit="pill", dose_amount=8, times_per_day=2,
                               printed_times=["morning", "evening"]))
        self.assertEqual(out["printed_times"], ["morning", "evening"])    # printed 早晚: kept

    def test_strength_without_a_unit_is_not_trusted(self):
        ev = {"name_text": "MAGNESIUM OXIDE 2000000", "dose_text": "Take 1 tablet", "frequency_text": "twice daily",
              "strength_text": "2000000", "meal_text": "", "times_text": ""}
        out, problems = normalize(raw(evidence=ev, drug_name="MAGNESIUM OXIDE", strength="2000000", dose_unit="tablet",
                                      dose_amount=1, times_per_day=2, traditional=False))
        self.assertIsNone(out["strength"])
        self.assertIn("strength", out["unclear_fields"])
        for ok in ("500mg", "5mg/5ml", "0.5%", "10克", "100 IU", "500mg paracetamol and 173mg sodium", "1 g"):
            out, _ = normalize(raw(evidence={**ev, "strength_text": ok}, drug_name="X", strength=ok,
                                   dose_unit="tablet", dose_amount=1, times_per_day=2, traditional=False))
            self.assertEqual(out["strength"], ok, ok)

    def test_sachet_and_drop_words(self):
        out, _ = normalize(raw(evidence={"name_text": "板蓝根颗粒", "dose_text": "每次 1 包", "frequency_text": "一日 2 次",
                                         "strength_text": ""}, dose_amount=1, dose_unit="sachet"))
        self.assertEqual(out["dose_unit"], "sachet")
        out, _ = normalize(raw(evidence={"name_text": "TIMOLOL 0.5% EYE DROPS", "dose_text": "Titis 1 titis",
                                         "frequency_text": "2 kali sehari", "strength_text": "0.5%"},
                               drug_name="TIMOLOL", dose_amount=1, dose_unit="drop", traditional=False))
        self.assertEqual(out["dose_unit"], "drop")


class Plan(unittest.TestCase):
    def test_tcm_goes_on_the_clock_with_its_unit(self):
        plan = build_plan([label("T03-sanqi-gram"), label("T05-metformin-chinese")], date(2026, 12, 6))
        tcm, metformin = plan["medicines"]
        self.assertEqual(tcm["status"], "scheduled")
        self.assertEqual((tcm["dose_amount"], tcm["dose_unit"], tcm["traditional"]), (3, "gram", True))
        self.assertFalse(metformin["traditional"])
        self.assertEqual(plan["clock"]["morning"], [1, 2])   # 2 times a day -> morning and evening
        self.assertEqual(tcm["run_out"], "2026-12-15")         # 60 g / (3 g x 2) = 10 days

    def test_unknown_unit_goes_to_ask_not_the_clock(self):
        decoction = dict(label("T01-liuwei-pills"), dose_unit="other", dose_amount=1)  # e.g. 1 帖
        plan = build_plan([decoction], date(2026, 12, 6))
        med = plan["medicines"][0]
        self.assertEqual(med["status"], "check")
        self.assertIn("unknown_unit", med["notes"])
        self.assertEqual(plan["check"], [1])

    def test_extra_answer_key_scores_itself_perfectly(self):
        preds = {k: label(k) for k in EXTRA}
        summary = summarize(score_all(EXTRA, preds))
        self.assertEqual(summary["labels"], 8)
        self.assertEqual(summary["labels_all_correct"], 8)
        self.assertEqual(summary["fields_scored"], 8 * 14)  # 13 usual fields + "traditional"


HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/i18n.js");
require(process.argv[1] + "/frontend/speech.js");
const input = JSON.parse(require("fs").readFileSync(0, "utf8"));
const out = {};
for (const [code, t] of Object.entries(window.I18N)) {
  const h = { title: (m) => m.name, dose: (m) => `${m.dose_amount} ${[].concat(t.unit[m.dose_unit])[0]}`,
              course: () => null, reasons: (m) => [t.reason.unit] };
  out[code] = { items: window.JamSpeech.build(input.plan, t, h, null).map((i) => i.text), herb: t.herbNote,
                units: ["gram", "sachet", "pill", "drop", "teaspoon", "tablespoon", "vial"].map((u) => [].concat(t.unit[u])[0]) };
}
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Page(unittest.TestCase):
    def test_every_language_says_the_units_and_the_herb_note(self):
        plan = build_plan([label("T03-sanqi-gram"), label("T05-metformin-chinese")], date(2026, 12, 6))
        result = subprocess.run(["node", "-e", HARNESS, str(ROOT)], input=json.dumps({"plan": plan}),
                                capture_output=True, text=True, check=True)
        out = json.loads(result.stdout)
        self.assertIn("3 克", " ".join(out["zh"]["items"]))
        for code, data in out.items():
            self.assertTrue(all(data["units"]), code)
            self.assertTrue(data["items"][-1].startswith(data["herb"][:10]), code)  # read last, after the clock

    def test_no_herb_note_without_both_kinds(self):
        plan = build_plan([label("T05-metformin-chinese")], date(2026, 12, 6))
        result = subprocess.run(["node", "-e", HARNESS, str(ROOT)], input=json.dumps({"plan": plan}),
                                capture_output=True, text=True, check=True)
        out = json.loads(result.stdout)
        self.assertNotIn(out["en"]["herb"] + ".", out["en"]["items"])


if __name__ == "__main__":
    unittest.main()
