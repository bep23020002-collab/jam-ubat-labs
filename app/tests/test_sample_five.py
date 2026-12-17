"""17 Dec: the stage laptop is the organisers', so the several-labels test photo ships as a sample button."""
import hashlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
I18N = (ROOT / "frontend" / "i18n.js").read_text(encoding="utf-8")


class SampleFive(unittest.TestCase):
    def test_the_photo_is_the_made_up_test_photo(self):
        ship = (ROOT / "frontend" / "demo" / "five-in-one.jpg").read_bytes()
        test = (ROOT / "eval" / "multi" / "five.jpg").read_bytes()
        self.assertEqual(hashlib.sha256(ship).hexdigest(), hashlib.sha256(test).hexdigest())

    def test_the_button_is_on_the_page_and_loads_one_sample_photo(self):
        self.assertIn('<button id="demoFiveBtn" class="btn-sample" type="button">', HTML)
        self.assertIn('state.photos = [await samplePhoto("demo/five-in-one.jpg")];', APP)
        self.assertIn('$("#demoFiveBtn").disabled = busy;', APP)

    def test_it_is_a_sample_so_it_never_replaces_a_real_clock_without_asking(self):
        block = APP[APP.index('$("#demoFiveBtn").addEventListener'):]
        block = block[:block.index("run();")]
        self.assertIn("!window.confirm(U().replaceAsk)", block)
        self.assertIn('demo: true', APP[APP.index("async function samplePhoto"):APP.index("async function samplePhoto") + 400])

    def test_labels_in_english_chinese_and_malay(self):
        for text in ('samplesFive: "Try: 5 labels in 1 photo"', 'samplesFive: "试试：一张照片拍 5 张标签"',
                     'samplesFive: "Cuba: 5 label dalam 1 gambar"'):
            self.assertIn(text, I18N)


if __name__ == "__main__":
    unittest.main()
