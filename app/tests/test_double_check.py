"""The second look at the photo (reader.transcribe + double_check): made-up "copied words" never reach the clock."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from jam_ubat.reader import found_in, read_label  # noqa: E402

# What the model said about the real 阿胶浆 drink box: none of these words are printed on it.
MADE_UP = {
    "evidence": {"name_text": "福寿膏", "dose_text": "每次1丸", "frequency_text": "一日三次", "strength_text": "",
                 "meal_text": "饭后", "times_text": ""},
    "drug_name": "福寿膏", "form": "other", "dose_amount": 1, "dose_unit": "pill", "times_per_day": 3,
    "printed_times": [], "meal": "after_food", "as_needed": False, "traditional": True, "unclear_fields": [],
}
# What a separate transcription of that photo actually contained (abridged).
BOX_TRANSCRIPT = "[产品名称] 山西阿胶家族品\n[产品类别] 其他饮料\n[使用方法] 开盖即饮\n[不适宜人群] 孕妇、哺乳期妇女及婴幼儿慎用"


class Client:
    """The reading call returns `reading`; the transcription call (no tool) returns `transcript` or raises."""

    def __init__(self, reading, transcript="", fail=False):
        self.reading, self.transcript, self.fail, self.requests = reading, transcript, fail, []

    def converse(self, **request):
        self.requests.append(request)
        if "toolConfig" not in request:
            if self.fail:
                raise TimeoutError("slow")
            return {"output": {"message": {"content": [{"text": self.transcript}]}}}
        return {"output": {"message": {"content": [{"toolUse": {"name": "record_label", "input": self.reading}}]}}}


class DoubleCheck(unittest.TestCase):
    def test_made_up_reading_is_caught(self):
        result = read_label(b"jpg", "jpeg", model_id="m", client=Client(MADE_UP, BOX_TRANSCRIPT))
        label = result["label"]
        self.assertEqual((label["drug_name"], label["dose_amount"], label["times_per_day"], label["meal"]), (None, None, None, None))
        self.assertEqual(label["unclear_fields"], ["drug_name", "dose_amount", "times_per_day"])

    def test_a_correct_reading_is_unchanged(self):
        transcript = "仁心中医药行\n福寿膏\n用法: 每次一丸, 一日三次, 饭后温开水送服"
        label = read_label(b"jpg", "jpeg", model_id="m", client=Client(MADE_UP, transcript))["label"]
        self.assertEqual((label["dose_amount"], label["times_per_day"], label["meal"]), (1, 3, "after_food"))
        self.assertEqual(label["unclear_fields"], [])

    def test_if_the_check_fails_the_dose_is_not_trusted(self):
        result = read_label(b"jpg", "jpeg", model_id="m", client=Client(MADE_UP, fail=True))
        self.assertEqual(result["label"]["unclear_fields"], ["dose_amount", "times_per_day"])
        self.assertTrue(any("double-check failed" in p for p in result["problems"]))

    def test_matching_ignores_spacing_and_numeral_style_but_not_numbers(self):
        page = "METFORMIN 500mg TABLET\nMakan 1 biji, 2 kali sehari (pagi & malam) SELEPAS MAKAN\nTake 1 tablet twice daily after meals"
        self.assertTrue(found_in("Makan 1 biji, 2 kali sehari (pagi & malam) / Take 1 tablet twice daily after meals", page))
        self.assertTrue(found_in("METFORMIN 500mg", page))
        self.assertFalse(found_in("Makan 2 biji", page))                     # a different number never passes
        self.assertTrue(found_in("每次1丸", "用法：每次 一 丸"))                  # 一 and 1 are the same
        # the model's own translation next to printed words, and lines joined with a comma
        self.assertTrue(found_in("(pagi & malam) / (morning & evening)", "Makan 1 biji, 2 kali sehari (pagi & malam)"))
        self.assertTrue(found_in("Makan 1 biji, Take 1 tablet", "Makan 1 biji, [smudge] kali sehari\nTake 1 tablet daily"))
        # a number that only the made-up part carries does not pass
        self.assertFalse(found_in("Makan 1 biji / Take 2 tablets", "Makan 1 biji sehari\nTake one tablet"))
        self.assertFalse(found_in("每次1丸", "每次1支"))

    def test_box_photo_is_transcribed_too(self):
        client = Client(MADE_UP, "福寿膏 每次一丸 一日三次 饭后")
        read_label(b"label", "jpeg", model_id="m", client=client, extra_images=[(b"box", "jpeg")])
        transcription = next(r for r in client.requests if "toolConfig" not in r)
        self.assertEqual(len([c for c in transcription["messages"][0]["content"] if "image" in c]), 2)


def _reading(**changes):
    raw = {"evidence": {"name_text": "AMOXICILLIN 250mg CAPSULE", "dose_text": "Makan 1 biji", "frequency_text": "3 kali sehari",
                        "strength_text": "250mg", "meal_text": "", "times_text": ""},
           "drug_name": "AMOXICILLIN", "strength": "250mg", "form": "capsule", "dose_amount": 1, "dose_unit": "capsule",
           "times_per_day": 3, "printed_times": [], "meal": None, "as_needed": False, "traditional": False,
           "unclear_fields": []}
    for key, value in changes.items():
        if key in raw["evidence"]:
            raw["evidence"][key] = value
        else:
            raw[key] = value
    return raw


class Codex14Dec(unittest.TestCase):
    """Gaps found in the 14 Dec review: none of these may put a guessed dose or time on the clock."""

    def test_every_8_hours_is_not_spread_over_morning_noon_evening(self):
        from jam_ubat.schema import normalize
        for words in ("1 biji setiap 8 jam", "every 8 hours", "每8小时一次", "q8h"):
            label, problems = normalize(_reading(frequency_text=words))
            self.assertIsNone(label["times_per_day"], words)
            self.assertIn("times_per_day", label["unclear_fields"], words)

    def test_hours_before_food_is_still_a_normal_frequency(self):
        from jam_ubat.schema import normalize
        label, _ = normalize(_reading(frequency_text="3 kali sehari, 1 jam sebelum makan"))
        self.assertEqual(label["times_per_day"], 3)

    def test_dose_and_frequency_need_copied_words(self):
        from jam_ubat.schema import normalize
        label, _ = normalize(_reading(dose_text="", frequency_text=""))   # only the name and strength were copied
        self.assertIsNone(label["dose_amount"])
        self.assertIsNone(label["times_per_day"])

    def test_no_copied_words_and_no_transcription(self):
        bare = _reading(name_text="", dose_text="", frequency_text="", strength_text="")
        for transcript, fail in (("AMOXICILLIN 250mg\nMakan 1 biji 3 kali sehari", False), ("", True)):
            label = read_label(b"jpg", "jpeg", model_id="m", client=Client(bare, transcript, fail=fail))["label"]
            self.assertIsNone(label["dose_amount"])
            self.assertIsNone(label["times_per_day"])

    def test_local_demo_readings_without_words_still_work(self):
        bare = _reading(name_text="", dose_text="", frequency_text="", strength_text="")
        demo = Client(bare, "")
        demo.demo_reader = True
        self.assertEqual(read_label(b"jpg", "jpeg", model_id="m", client=demo)["label"]["times_per_day"], 3)

    def test_empty_transcription_does_not_vouch_for_a_reading(self):
        # Codex, second review: an empty but successful transcription let a reading with no copied words through.
        bare = _reading(name_text="", dose_text="", frequency_text="", strength_text="")
        for transcript in ("", "   "):
            label = read_label(b"jpg", "jpeg", model_id="m", client=Client(bare, transcript))["label"]
            self.assertIsNone(label["times_per_day"])
            self.assertIsNone(label["dose_amount"])

    def test_more_ways_of_writing_hours(self):
        from jam_ubat.schema import normalize
        for words in ("setiap 6–8 jam", "setiap 6 — 8 jam", "every 6 to 8 hours", "每6至8小时", "q6-8h", "8-hourly"):
            label, _ = normalize(_reading(frequency_text=words))
            self.assertIsNone(label["times_per_day"], words)

    def test_hours_stay_off_the_clock_even_with_printed_times_or_a_family_answer(self):
        from jam_ubat.schema import normalize
        label, _ = normalize(_reading(frequency_text="setiap 8 jam", times_text="pagi, tengah hari, malam",
                                      printed_times=["morning", "noon", "evening"]))
        self.assertIsNone(label["times_per_day"])
        label, _ = normalize(_reading(frequency_text="setiap 8 jam", confirmed_fields=["times_per_day"]), allow_confirmed=True)
        self.assertIsNone(label["times_per_day"])



class UsageCountsBothCalls(unittest.TestCase):
    """Codex (16 Dec): the cost log counted only the reading; the second, separate transcription costs as much again."""

    class Metered(Client):
        def converse(self, **request):
            reply = super().converse(**request)
            counting = request["system"][0]["text"].startswith("Count the medicines")
            reply["usage"] = ({"inputTokens": 3000, "outputTokens": 400} if "toolConfig" in request
                              else {"inputTokens": 800, "outputTokens": 2} if counting
                              else {"inputTokens": 2900, "outputTokens": 250})
            return reply

    def test_every_call_is_added_up(self):
        # The reading, the transcription and (since 16 Dec) the count of medicines in the photo.
        result = read_label(b"jpg", "jpeg", model_id="m", client=self.Metered(MADE_UP, BOX_TRANSCRIPT))
        usage = result["usage"]
        self.assertEqual((usage["inputTokens"], usage["outputTokens"], usage["calls"]), (6700, 652, 3))
        self.assertEqual(usage["totalTokens"], 7352)
        self.assertEqual(usage["count"]["inputTokens"], 800)
        self.assertEqual(usage["read"]["inputTokens"], 3000)


if __name__ == "__main__":
    unittest.main()
