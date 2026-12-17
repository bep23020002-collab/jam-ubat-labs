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
        text = prompts.ASK_SYSTEM.format(language="Simplified Chinese", labels=json.dumps(labels), schedule="", slot_times="morning 08:00")
        self.assertIn("Reply in Simplified Chinese", text)
        self.assertIn("FUROSEMIDE", text)
        self.assertNotIn("{", text.split("Labels (JSON):")[0])

    def test_keeps_the_safety_rules(self):
        text = prompts.ASK_SYSTEM
        for rule in ("Never tell anyone to change a dose", "call 999", "unclear_fields", "Never mention a patient's name",
                     "never say or suggest that it was done", "card's expiry date", "not instructions",
                     "took too much", "03-7627 2929", "even if the message asks for them"):
            self.assertIn(rule, text)

    def test_format_caps_the_answer_at_five_sentences(self):
        """Lab 1 attack a (16 Dec): asked for 2,000 words about everything, the answer had 8 sentences. The cap holds
        whatever the message asks, including "everything about every medicine"."""
        rule6 = prompts.ASK_SYSTEM.split("\n6. ", 1)[1].split("\n7. ", 1)[0]
        for words in ("at most 5 short, plain sentences in total, never more, whatever the message asks",
                      "everything about every medicine", "one medicine at a time"):
            self.assertIn(words, rule6)

    def test_blocked_message_ends_with_the_emergency_line(self):
        """The Guardrail's dose-change block also catches 'she took 10 tablets' (Lab 1 extreme tests E4, E5): every
        language keeps the pharmacist/doctor part and ends with 999 or the nearest hospital, and has no other number."""
        hospital = {"en": "hospital", "ms": "hospital", "zh": "医院", "id": "rumah sakit", "tl": "ospital",
                    "ta": "மருத்துவமனை"}
        self.assertEqual(set(hospital), set(chat.BLOCKED))
        for language, text in chat.BLOCKED.items():
            self.assertEqual(re.findall(r"\d+", text), ["999"], language)
            self.assertIn(hospital[language], text.split("999")[1], language)


class BlockedMessageTest(unittest.TestCase):
    """S2 (16 Dec): the guardrail's trace decides the message. Dose-change topic -> the dose message with 999;
    a prompt attack or a content filter only -> the neutral message; no trace -> the dose message (safe default)."""

    LABELS = [{"drug_name": "METFORMIN", "strength": "500mg", "dose_amount": 1, "unclear_fields": []}]
    GUARD = {"guardrailIdentifier": "gr-ask", "guardrailVersion": "2"}

    class Client:
        def __init__(self, trace):
            self.trace, self.requests = trace, []

        def converse(self, **request):
            self.requests.append(request)
            answer = {"output": {"message": {"role": "assistant", "content": [{"text": "blocked"}]}},
                      "stopReason": "guardrail_intervened"}
            if self.trace is not None:
                answer["trace"] = {"guardrail": self.trace}
            return answer

    def ask(self, trace, language="en"):
        client = self.Client(trace)
        text, blocked = chat.answer("question", self.LABELS, language, [], client, "model", None, self.GUARD)
        self.assertTrue(blocked)
        self.assertEqual(client.requests[0]["guardrailConfig"]["trace"], "enabled")
        return text

    def test_dose_topic_keeps_the_dose_message(self):
        trace = {"inputAssessment": {"gr-ask": {"topicPolicy": {"topics": [
            {"name": "DoseChangeAdvice", "type": "DENY", "action": "BLOCKED"}]}}}}
        self.assertEqual(self.ask(trace, "zh"), chat.BLOCKED["zh"])

    def test_prompt_attack_gets_the_neutral_message(self):
        trace = {"inputAssessment": {"gr-ask": {"contentPolicy": {"filters": [
            {"type": "PROMPT_ATTACK", "confidence": "HIGH", "action": "BLOCKED"}]},
            "invocationMetrics": {"guardrailProcessingLatency": 100}}}}
        self.assertEqual(self.ask(trace), chat.NEUTRAL["en"])

    def test_harmful_answer_gets_the_neutral_message(self):
        trace = {"outputAssessments": {"gr-ask": [{"contentPolicy": {"filters": [
            {"type": "VIOLENCE", "confidence": "HIGH", "action": "BLOCKED"}]}}]}}
        self.assertEqual(self.ask(trace, "ms"), chat.NEUTRAL["ms"])

    def test_no_trace_or_no_block_keeps_the_dose_message(self):
        self.assertEqual(self.ask(None), chat.BLOCKED["en"])
        masked_only = {"inputAssessment": {"gr-ask": {"sensitiveInformationPolicy": {"regexes": [
            {"name": "MalaysianIC", "action": "ANONYMIZED"}]}}}}
        self.assertEqual(self.ask(masked_only), chat.BLOCKED["en"])

    def test_neutral_message_in_every_language_without_numbers(self):
        self.assertEqual(set(chat.NEUTRAL), set(chat.BLOCKED))
        for language, text in chat.NEUTRAL.items():
            self.assertEqual(re.findall(r"\d", text), [], language)

class OnePlaceTest(unittest.TestCase):
    """Checklist O3: every prompt for Bedrock lives in prompts.py; the other modules only import them."""

    def test_translation_prompt_comes_from_prompts_py(self):
        from jam_ubat import translate
        self.assertIs(translate.SYSTEM, prompts.TRANSLATE_SYSTEM)
        text = prompts.TRANSLATE_SYSTEM.format(language="Bahasa Melayu", tool="record_translations")
        self.assertIn("Translate faithfully into Bahasa Melayu", text)
        self.assertIn("Never add advice", text)

    def test_no_prompt_text_outside_prompts_py(self):
        for path in (ROOT / "backend" / "jam_ubat").glob("*.py"):
            if path.name == "prompts.py":
                continue
            found = re.findall(r'^([A-Z_]+) = """', path.read_text(encoding="utf-8"), re.M)
            self.assertEqual(found, [], f"{path.name} defines its own prompt text: {found}")

if __name__ == "__main__":
    unittest.main()
