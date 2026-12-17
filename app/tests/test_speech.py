"""Read aloud (frontend/speech.js): the sentences built from a real plan, and the phone voice chosen for each language."""

import json
import shutil
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from jam_ubat.schedule import build_plan  # noqa: E402
from jam_ubat.translate import LANGUAGES  # noqa: E402

TRUTH = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "eval" / "truth").glob("*.json")}
DEMO = ["L01-metformin", "L02-amlodipine", "L03-simvastatin", "L04-paracetamol", "L05-furosemide-smudged-dose"]

HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/i18n.js");
require(process.argv[1] + "/frontend/speech.js");
const S = window.JamSpeech;
const input = JSON.parse(require("fs").readFileSync(0, "utf8"));
const t = window.I18N[input.lang];
const h = {
  title: (m) => `${m.name || t.medicine(m.number)}${m.strength ? " " + m.strength : ""}`,
  dose: (m) => m.dose_amount == null ? "" : `${m.dose_amount} ${[].concat(t.unit[m.dose_unit] || t.unit.other)[0]}`,
  course: () => null,
  reasons: () => [t.reason.missing],
};
const fakeVoices = input.voices.map((lang, i) => ({ lang, name: "v" + i, localService: true }));
process.stdout.write(JSON.stringify({
  all: S.build(input.plan, t, h, null),
  morning: S.build(input.plan, t, h, "morning"),
  noon: S.build(input.plan, t, h, "noon"),
  voices: Object.fromEntries(Object.keys(window.I18N).map((c) => [c, (S.pickVoice(fakeVoices, c) || {}).lang || null])),
  times: ["08:00", "13:00", "22:00", "00:30", "soon"].map(S.spokenTime),
  names: ["METFORMIN HCL 500mg", "Paracetamol 500 mg", "MR"].map(S.spokenName),
  dates: { en: S.spokenDate("2026-12-09", "en"), zh: S.spokenDate("2026-12-09", "zh") },
}));
"""

PHONE_VOICES = ["en-US", "en-GB", "zh_CN", "ms-MY", "in-ID", "fil-PH"]  # no Tamil voice on this "phone"


def label(label_id):
    return {k: v for k, v in TRUTH[label_id].items() if not k.startswith("_") and k != "accept"}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class ReadAloud(unittest.TestCase):
    def run_js(self, lang):
        plan = build_plan([label(i) for i in DEMO], date(2026, 12, 4))
        result = subprocess.run(["node", "-e", HARNESS, str(ROOT)],
                                input=json.dumps({"plan": plan, "lang": lang, "voices": PHONE_VOICES}),
                                capture_output=True, text=True, check=True)
        return plan, json.loads(result.stdout)

    def test_whole_clock_in_chinese(self):
        plan, out = self.run_js("zh")
        texts = [item["text"] for item in out["all"]]
        spoken = " ".join(texts)
        self.assertEqual(texts[0], "每日吃药时钟.")
        self.assertIn("早上, 8:00.", texts)
        self.assertIn("睡前, 10:00.", texts)
        self.assertNotIn("中午", spoken)                  # nothing at noon: the whole clock skips it
        self.assertIn("Metformin", spoken)              # names are not spelled out in capitals
        self.assertNotIn("METFORMIN", spoken)
        self.assertIn("需要时才吃", spoken)               # paracetamol is read under "when needed"
        self.assertIn("先问药剂师", spoken)               # the smudged dose is read under "ask the pharmacist"
        # Every medicine on the clock is read once per time of day it appears in.
        on_clock = sum(len(plan["clock"][s]) for s in ("morning", "noon", "evening", "bedtime"))
        per_slot = [i for i in out["all"] if i["slot"] and "号" in i["text"]]
        self.assertEqual(len(per_slot), on_clock)
        for item in per_slot:
            self.assertTrue(item["text"].endswith("."), item["text"])

    def test_one_time_of_day(self):
        plan, out = self.run_js("en")
        self.assertTrue(all(i["slot"] == "morning" for i in out["morning"]))
        self.assertEqual(out["morning"][0]["text"], "Morning, 8:00.")
        self.assertEqual(len(out["morning"]), 1 + len(plan["clock"]["morning"]))
        # An empty time says so instead of staying silent.
        self.assertEqual([i["text"] for i in out["noon"]], [f"Noon, {out['times'][1]}.", "No medicine."])

    def test_every_language_builds(self):
        for code in LANGUAGES:
            _, out = self.run_js(code)
            self.assertGreater(len(out["all"]), 5, code)
            self.assertTrue(all(i["text"].strip() for i in out["all"]), code)

    def test_voice_for_each_language(self):
        _, out = self.run_js("en")
        self.assertEqual(out["voices"], {"zh": "zh_CN", "ms": "ms-MY", "en": "en-GB", "ta": None, "id": "in-ID", "tl": "fil-PH"})

    def test_times_names_and_dates_are_said_plainly(self):
        _, out = self.run_js("en")
        self.assertEqual(out["times"], ["8:00", "1:00", "10:00", "12:30", "soon"])
        self.assertEqual(out["names"], ["Metformin HCL 500 mg", "Paracetamol 500 mg", "MR"])
        self.assertEqual(out["dates"]["en"], "9 December 2026")
        self.assertIn("12月9日", out["dates"]["zh"])

    def test_page_loads_speech_before_app(self):
        html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertLess(html.index('src="speech.js"'), html.index('src="app.js"'))


if __name__ == "__main__":
    unittest.main()
