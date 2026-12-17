"""Every language grandma (or her helper) can pick has the same complete set of phrases, front and back."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from jam_ubat.chat import BLOCKED  # noqa: E402
from jam_ubat.translate import LANGUAGES  # noqa: E402

# Prints each language's phrase keys (nested, with "()" for phrases that take numbers or names)
# and the result of calling each of those phrases.
HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/i18n.js");
function shape(v) {
  if (typeof v === "function") return "()";
  if (Array.isArray(v)) return v.length;
  if (v && typeof v === "object") return Object.fromEntries(Object.keys(v).sort().map((k) => [k, shape(v[k])]));
  return typeof v;
}
const out = {};
for (const [code, t] of Object.entries(window.I18N)) {
  out[code] = { shape: shape(t), calls: [t.maxTimes(3), t.course(5, "9/12/2026"), t.medicine(2), t.alarm.title(t.slots.morning, "08:00"), t.alarm.refill("METFORMIN")] };
}
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Languages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run(["node", "-e", HARNESS, str(ROOT)], capture_output=True, text=True, check=True)
        cls.i18n = json.loads(result.stdout)

    def test_the_same_languages_everywhere(self):
        self.assertEqual(set(self.i18n), set(LANGUAGES))
        self.assertEqual(set(BLOCKED), set(LANGUAGES))
        self.assertEqual(set(LANGUAGES), {"zh", "ms", "en", "ta", "id", "tl"})

    def test_every_language_has_every_phrase(self):
        english = self.i18n["en"]["shape"]
        for code, data in self.i18n.items():
            shape = data["shape"]
            # English units are [singular, plural]; other languages use one word.
            self.assertEqual(set(shape), set(english), code)
            for key in english:
                if key != "unit":
                    self.assertEqual(shape[key], english[key], f"{code}.{key}")
            self.assertEqual(set(shape["unit"]), set(english["unit"]), code)
            self.assertEqual(shape["weekdays"], 7, code)
            self.assertEqual(shape["chips"], 3, code)

    def test_phrases_with_numbers_fill_them_in(self):
        for code, data in self.i18n.items():
            max_times, course, medicine, alarm, refill = data["calls"]
            self.assertIn("3", max_times, code)
            self.assertIn("5", course, code)
            self.assertIn("9/12/2026", course, code)
            self.assertIn("2", medicine, code)
            self.assertIn("08:00", alarm, code)
            self.assertIn("METFORMIN", refill, code)

    def test_page_offers_every_language(self):
        html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        for code in LANGUAGES:
            self.assertIn(f'name="lang" value="{code}"', html, code)


if __name__ == "__main__":
    unittest.main()
