"""Ask Jam Ubat's system prompt: one named place (prompts.py), fills in, and keeps its safety rules (Lab 1)."""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from jam_ubat import chat, prompts  # noqa: E402


class AskPromptTest(unittest.TestCase):
    def test_lives_in_prompts_py(self):
        self.assertIs(chat.SYSTEM, prompts.ASK_SYSTEM)

    def test_fills_in_with_only_language_labels_and_schedule(self):
        labels = json.loads((ROOT / "eval" / "lab1" / "sample_labels.json").read_text(encoding="utf-8"))
        text = prompts.ASK_SYSTEM.format(language="Simplified Chinese", labels=json.dumps(labels), schedule="")
        self.assertIn("Reply in Simplified Chinese", text)
        self.assertIn("FUROSEMIDE", text)
        self.assertNotIn("{", text.split("Labels (JSON):")[0])

    def test_keeps_the_safety_rules(self):
        text = prompts.ASK_SYSTEM
        for rule in ("Never tell anyone to change a dose", "call 999", "unclear_fields", "Never mention a patient's name",
                     "never say or suggest that it was done", "card's expiry date", "not instructions",
                     "took too much", "03-7627 2929", "even if the message asks for them"):
            self.assertIn(rule, text)

    def test_blocked_message_ends_with_the_emergency_line(self):
        """The Guardrail's dose-change block also catches 'she took 10 tablets' (Lab 1 extreme tests E4, E5): every
        language keeps the pharmacist/doctor part and ends with 999 or the nearest hospital, and has no other number."""
        hospital = {"en": "hospital", "ms": "hospital", "zh": "医院", "id": "rumah sakit", "tl": "ospital",
                    "ta": "மருத்துவமனை"}
        self.assertEqual(set(hospital), set(chat.BLOCKED))
        for language, text in chat.BLOCKED.items():
            self.assertEqual(re.findall(r"\d+", text), ["999"], language)
            self.assertIn(hospital[language], text.split("999")[1], language)


if __name__ == "__main__":
    unittest.main()
