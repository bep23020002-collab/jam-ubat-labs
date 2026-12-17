"""Known issue (c), 17 Dec: a WHEN NECESSARY label must not be fillable as "1 time a day".

When the copied dose / how-often / time words say "when needed", the fill-in list in app.js offers only the
when-needed choices. These tests run the real regex from app.js in node.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

APP = (Path(__file__).resolve().parent.parent / "frontend" / "app.js").read_text(encoding="utf-8")
REGEX_LINE = re.search(r"const WHEN_NEEDED_WORDS = (/.+/i);", APP)

SAYS_WHEN_NEEDED = [
    "WHEN NECESSARY", "1 tablet when needed", "Take as needed", "if necessary", "PRN", "1 tab p.r.n.",
    "Makan 1 biji jika perlu", "bila sakit", "apabila perlu", "Uminom kung kailangan",
    "需要时服用", "必要時", "有需要时吃",
]
DAILY = [
    "3 KALI SEHARI", "TWICE DAILY", "1 tablet every morning", "每日两次", "Makan 1 biji pagi",
    "SELEPAS MAKAN", "every 8 hours", "printed", "sprinkle", "Perlukan 2 biji",
]


class WhenNeededWords(unittest.TestCase):
    def test_the_regex_is_in_app_js(self):
        self.assertIsNotNone(REGEX_LINE)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_words_are_matched_in_node(self):
        script = (f"const re = {REGEX_LINE.group(1)};"
                  "const xs = JSON.parse(process.argv[1]);"
                  "console.log(JSON.stringify(xs.map((x) => re.test(x))));")
        out = subprocess.run(["node", "-e", script, json.dumps(SAYS_WHEN_NEEDED + DAILY)],
                             capture_output=True, text=True, check=True).stdout
        got = json.loads(out)
        for text, hit in zip(SAYS_WHEN_NEEDED + DAILY, got):
            self.assertEqual(hit, text in SAYS_WHEN_NEEDED, text)

    def test_daily_choices_are_left_out_when_the_label_says_when_needed(self):
        form = APP[APP.index("function fixForm("):APP.index("const note = el(\"div\", { class: \"hint\" });", APP.index("function fixForm("))]
        self.assertIn("...(printedWhenNeeded(label) ? [] : [1, 2, 3, 4].map(", form)
        self.assertIn('el("option", { value: "prn"', form)   # the when-needed choices stay

    def test_only_the_dose_how_often_and_time_words_are_read(self):
        body = APP[APP.index("const printedWhenNeeded"):APP.index("\n  };", APP.index("const printedWhenNeeded"))]
        self.assertIn("e.dose_text, e.frequency_text, e.times_text", body)
        self.assertNotIn("name_text", body)


if __name__ == "__main__":
    unittest.main()
