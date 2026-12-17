"""Several labels in one photo (a live test, 16 Dec 2026): five labels in one picture, the app read METFORMIN and
dropped the other four with no word, so a family could think all five were on the clock.

A third, separate call counts the medicines in the photo (reader.count_labels); more than one means the medicine that
was read is held, never put on the clock, and the family is told to take one photo of each label. The reading's own
prompt and record_label tool are unchanged: a count field on the tool changed how synthetic label L15 was read (4 of 4
runs on Bedrock), so the count lives in its own call.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from jam_ubat.prompts import COUNT_SYSTEM, READ_LABEL_SYSTEM  # noqa: E402
from jam_ubat.reader import count_labels, read_label  # noqa: E402
from jam_ubat.schedule import build_plan  # noqa: E402
from jam_ubat.schema import LABEL_SCHEMA, normalize  # noqa: E402

FRONTEND = ROOT / "frontend"

METFORMIN = {
    "evidence": {"name_text": "METFORMIN 500mg Tab", "dose_text": "Ambil 1 biji", "frequency_text": "2 kali sehari",
                 "strength_text": "500mg", "meal_text": "selepas makan", "times_text": "pagi dan malam"},
    "drug_name": "METFORMIN", "strength": "500mg", "form": "tablet", "dose_amount": 1, "dose_unit": "tablet",
    "times_per_day": 2, "printed_times": ["morning", "evening"], "meal": "after_food", "as_needed": False,
    "traditional": False, "not_daily": False, "unclear_fields": [],
}
TRANSCRIPT = "KLINIK DESA\nMETFORMIN 500mg Tab\nAmbil 1 biji 2 kali sehari\npagi dan malam\nselepas makan"


class Client:
    """The reading (record_label), the transcription and the count, each answered like the real model."""

    def __init__(self, count="1", reading=METFORMIN, fail_count=False):
        self.count, self.reading, self.fail_count, self.requests = count, reading, fail_count, []

    def converse(self, **request):
        self.requests.append(request)
        if "toolConfig" in request:
            return {"output": {"message": {"content": [{"toolUse": {"name": "record_label", "input": self.reading}}]}}}
        if request["system"][0]["text"] == COUNT_SYSTEM:
            if self.fail_count:
                raise TimeoutError("slow")
            return {"output": {"message": {"content": [{"text": self.count}]}}, "usage": {"inputTokens": 800, "outputTokens": 2}}
        return {"output": {"message": {"content": [{"text": TRANSCRIPT}]}}, "usage": {"inputTokens": 1500, "outputTokens": 90}}


def plan_for(count, **reading):
    label = read_label(b"jpg", "jpeg", model_id="m", client=Client(count, dict(METFORMIN, **reading)))["label"]
    return label, build_plan([label], date(2026, 12, 16))


class TheReadingIsUnchanged(unittest.TestCase):
    def test_no_count_on_the_tool_or_in_the_reading_prompt(self):
        self.assertNotIn("labels_in_photo", LABEL_SCHEMA["properties"])
        self.assertNotIn("labels_in_photo", LABEL_SCHEMA["required"])
        self.assertNotIn("labels_in_photo", READ_LABEL_SYSTEM)
        self.assertNotIn("15.", READ_LABEL_SYSTEM)

    def test_rule_13_word_for_word(self):
        # A change to rule 13 once made a Chinese label lose its name (12 Dec).
        self.assertIn("13. You may get two photos of the same medicine: the pharmacy label and its box or packet. Record ONE medicine.\n"
                      "   Take the dose, how often, times of day, food instruction, course, quantity and date from the pharmacy label.\n"
                      "   Take the medicine name and strength from either photo; the box often prints the strength in mg.\n",
                      READ_LABEL_SYSTEM)


class TheCountCall(unittest.TestCase):
    def test_a_short_call_on_the_first_photo_only(self):
        client = Client("1")
        read_label(b"label", "jpeg", model_id="m", client=client, extra_images=[(b"box", "png")],
                   guardrail={"guardrailIdentifier": "g", "guardrailVersion": "1"})
        [count] = [r for r in client.requests if r["system"][0]["text"] == COUNT_SYSTEM]
        images = [c for c in count["messages"][0]["content"] if "image" in c]
        self.assertEqual([i["image"]["source"]["bytes"] for i in images], [b"label"])   # the box is the same medicine
        self.assertEqual(count["inferenceConfig"], {"maxTokens": 10, "temperature": 0})
        self.assertEqual(count["guardrailConfig"]["guardrailIdentifier"], "g")          # S2: every call
        self.assertIn("Malay and English lines of one label are one label", COUNT_SYSTEM)

    def test_answers(self):
        for reply, expected in (("5", 5), ("2.", 2), ("3 labels", 3), (" 1\n", 1), ("five", None), ("", None),
                                ("There are three labels on this table, I think", None)):
            self.assertEqual(count_labels((b"x", "jpeg"), "m", Client(reply))[0], expected, reply)

    def test_no_number_or_a_failed_call_counts_one_as_before(self):
        for client in (Client("several"), Client("0"), Client("99"), Client(fail_count=True)):
            result = read_label(b"jpg", "jpeg", model_id="m", client=client)
            self.assertEqual(result["label"]["labels_in_photo"], 1)
        failed = read_label(b"jpg", "jpeg", model_id="m", client=Client(fail_count=True))
        self.assertTrue(any("count failed" in p for p in failed["problems"]))

    def test_the_count_is_in_the_cost(self):
        usage = read_label(b"jpg", "jpeg", model_id="m", client=Client("1"))["usage"]
        self.assertEqual(usage["count"], {"inputTokens": 800, "outputTokens": 2})
        self.assertEqual(usage["calls"], 3)


class Normalize(unittest.TestCase):
    def count(self, value):
        raw = dict(METFORMIN) if value == "missing" else dict(METFORMIN, labels_in_photo=value)
        return normalize(raw)[0]["labels_in_photo"]

    def test_counts_are_kept_on_the_way_back_from_the_page(self):
        self.assertEqual(self.count(5), 5)
        self.assertEqual(self.count("2"), 2)
        label = normalize(dict(METFORMIN, labels_in_photo=5))[0]
        again = normalize(dict(label, confirmed_fields=["times_per_day"]), allow_confirmed=True)[0]
        self.assertEqual(again["labels_in_photo"], 5)

    def test_missing_or_nonsense_counts_as_one(self):
        for value in ("missing", None, 0, -3, 2.5, "two", 999):
            self.assertEqual(self.count(value), 1, value)


class ThePlanHoldsIt(unittest.TestCase):
    def test_one_label_goes_on_the_clock(self):
        label, plan = plan_for("1")
        self.assertEqual(label["labels_in_photo"], 1)
        self.assertEqual(plan["medicines"][0]["status"], "scheduled")
        self.assertEqual(plan["clock"]["morning"], [1])

    def test_five_labels_hold_the_one_that_was_read(self):
        result = read_label(b"jpg", "jpeg", model_id="m", client=Client("5"))
        label = result["label"]
        plan = build_plan([label], date(2026, 12, 16))
        med = plan["medicines"][0]
        self.assertEqual(label["labels_in_photo"], 5)
        self.assertIn("labels_in_photo: 5 medicines in the photo, only one read (held)", result["problems"])
        self.assertEqual(med["status"], "check")
        self.assertIn("several_labels", med["notes"])
        self.assertEqual(med["slots"], [])
        self.assertEqual(plan["check"], [1])
        self.assertFalse(any(plan["clock"].values()))

    def test_two_labels_are_held_too(self):
        self.assertEqual(plan_for("2")[1]["medicines"][0]["status"], "check")

    def test_not_even_a_when_needed_or_weekly_box(self):
        for extra in ({"as_needed": True, "times_per_day": None}, {"not_daily": True}):
            self.assertEqual(plan_for("3", **extra)[1]["medicines"][0]["status"], "check", extra)


class TheFamilyIsTold(unittest.TestCase):
    APP = (FRONTEND / "app.js").read_text(encoding="utf-8")
    I18N = (FRONTEND / "i18n.js").read_text(encoding="utf-8")

    def test_one_plain_reason_and_no_fill_in_form(self):
        self.assertIn('if (m.notes.includes("several_labels")) return [t.reasonSeveral];', self.APP)
        self.assertIn('["course_done", "no_directions", "several_labels"].some((n) => m.notes.includes(n)) ? u.plain(why)', self.APP)
        self.assertIn('const fix = m.notes.includes("several_labels") ? null : fixForm(m, label);', self.APP)

    def test_six_languages(self):
        lines = [l for l in self.I18N.splitlines() if l.startswith("    reasonSeveral: ")]
        self.assertEqual(len(lines), 6)
        self.assertIn("take one photo of each label", self.I18N)
        self.assertIn("请每张标签各拍一张照片", self.I18N)


if __name__ == "__main__":
    unittest.main()
