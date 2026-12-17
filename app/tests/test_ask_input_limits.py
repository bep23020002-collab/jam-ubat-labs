"""S3 on screen (17 Dec): an empty question and a too-long question each get a clear message.

Empty: the Ask box is `required` (and must hold a non-space character), so the browser says "Please fill out this
field" in the phone's own language. Too long: the box lets more than 500 characters through, so the back end's
"Please keep the question under 500 characters." reaches the chat (a 500 limit in the box used to cut a pasted
600-character question silently and send it).
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
HANDLERS = (ROOT / "backend" / "handlers.py").read_text(encoding="utf-8")


class AskInputLimits(unittest.TestCase):
    def setUp(self):
        self.box = re.search(r'<input id="askInput"[^>]*>', HTML).group(0)

    def test_empty_is_refused_by_the_browser_with_its_own_message(self):
        self.assertIn(" required", self.box)
        self.assertIn('pattern=".*\\S.*"', self.box)

    def test_the_box_lets_the_back_end_refuse_a_long_question(self):
        box_limit = int(re.search(r'maxlength="(\d+)"', self.box).group(1))
        server_limit = int(re.search(r"^MAX_QUESTION = (\d+)", HANDLERS, re.M).group(1))
        self.assertGreater(box_limit, server_limit)
        self.assertIn('Please keep the question under {MAX_QUESTION} characters.', HANDLERS)


if __name__ == "__main__":
    unittest.main()
