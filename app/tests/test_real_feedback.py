"""Problems found by real testers and by an outside code review (12 Dec 2026).

- Wilson (5 real clinic labels): half tablets ("Ambil 1/2 biji") were sent back to the family; "Setiap malam" (every
  night) was not understood as once a day; "SEBELUM ATAU SELEPAS makan" (before or after food) became "after food".
- Danish: some medicines are taken only a few times a week or once a month. Methotrexate is taken once a week; taken
  every day it can kill. Such medicines must never go on the daily clock.
- Code review: a value must match the copied words (1 tablet is not 2); 1.5 ml must not match 15 ml; 5mg must not match
  25mg; 0 times a day must not crash the plan; a food instruction removed by the double-check must not come back.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from jam_ubat.reader import check_date, date_ranges, dates_in, double_check, found_in  # noqa: E402
from jam_ubat.schedule import build_plan  # noqa: E402
from jam_ubat.schema import normalize, not_daily_words, numbers_in, stated_times  # noqa: E402


def raw(**fields):
    evidence = {"name_text": "X 5mg Tab", "dose_text": "Ambil 1 biji", "frequency_text": "1 kali sehari",
                "strength_text": "5mg", "meal_text": "", "times_text": ""}
    evidence.update(fields.pop("evidence", {}))
    base = {"drug_name": "X", "strength": "5mg", "form": "tablet", "dose_amount": 1, "dose_unit": "tablet",
            "times_per_day": 1, "printed_times": [], "meal": None, "as_needed": False, "unclear_fields": [],
            "evidence": evidence}
    base.update(fields)
    return base


def plan_of(label, today=date(2026, 12, 12)):
    return build_plan([label], today)


class HalfTablets(unittest.TestCase):
    PAGE = "Amlodipine 5mg Tab\nAmbil 1/2 biji 1 Kali Sehari\nSila ambil ubat SELEPAS makan"

    def test_half_tablet_quote_is_found_on_the_photo(self):
        for quote in ("Ambil 1/2 biji", "1/2 biji", "½ biji", "Ambil 1/2 biji 1 Kali Sehari"):
            self.assertTrue(found_in(quote, self.PAGE), quote)

    def test_half_is_never_twelve(self):
        self.assertFalse(found_in("Ambil 12 biji", self.PAGE))
        self.assertFalse(found_in("Ambil 1/2 biji", "Ambil 12 biji 1 Kali Sehari"))

    def test_decimals_and_number_edges(self):
        self.assertFalse(found_in("Take 1.5 ml", "Take 15 ml twice daily"))
        self.assertFalse(found_in("5mg", "Simvastatin 25mg Tab"))
        self.assertTrue(found_in("Take 1.5 ml", "Take 1.5 ml twice daily"))

    def test_half_tablet_label_goes_on_the_clock(self):
        label, problems = normalize(raw(dose_amount=0.5, evidence={"dose_text": "Ambil 1/2 biji"}))
        double_check(label, problems, self.PAGE.replace("Amlodipine", "X"))
        med = plan_of(label)["medicines"][0]
        self.assertEqual((med["status"], med["dose_amount"]), ("scheduled", 0.5))

    def test_a_number_on_the_line_above_does_not_block_a_chinese_name(self):
        page = "编号: T01\n\n六味地黄丸\n\n用法: 每次 8 丸, 一日 3 次"
        self.assertTrue(found_in("六味地黄丸", page))
        self.assertTrue(found_in("三七粉", "编号: T03\n\n三七粉\n数量: 60 克"))
        self.assertTrue(found_in("二甲双胍 METFORMIN 500mg", "编号: T05\n\n二甲双胍 METFORMIN 500mg"))

    def test_quote_mixing_two_printed_lines(self):
        page = ("Titis 1 titis pada kedua-dua mata, 2 kali sehari (pagi & malam)\n"
                "Instil 1 drop into both eyes twice daily (morning & night)")
        self.assertTrue(found_in("twice daily (pagi & malam)", page))

    def test_amounts_in_words_and_fractions(self):
        self.assertEqual(numbers_in("Ambil 1/2 biji"), {0.5})
        self.assertEqual(numbers_in("1½ tab"), {1.5})
        self.assertEqual(numbers_in("Ambil 1 1/2 biji"), {1.5})
        self.assertEqual(numbers_in("每次半包"), {0.5})
        self.assertEqual(numbers_in("每次一粒半"), {1.5})
        self.assertEqual(numbers_in("每次一丸"), {1})


class EveryNightAndEitherMeal(unittest.TestCase):
    def test_every_night_is_once_a_day(self):
        label, _ = normalize(raw(dose_amount=0.5, printed_times=["evening"],
                                 evidence={"dose_text": "1/2 biji", "frequency_text": "Setiap malam", "times_text": "malam"}))
        self.assertEqual((label["times_per_day"], label["unclear_fields"]), (1, []))
        self.assertEqual(plan_of(label)["medicines"][0]["status"], "scheduled")

    def test_before_or_after_food_is_no_food_instruction(self):
        for words in ("Boleh diambil SEBELUM ATAU SELEPAS makan", "before or after food", "饭前饭后均可"):
            label, _ = normalize(raw(meal="after_food", evidence={"meal_text": words}))
            self.assertIsNone(label["meal"], words)


class NotEveryDay(unittest.TestCase):
    def test_weekly_words(self):
        for text in ("1 kali seminggu", "Ambil 3 biji setiap Isnin", "once a week", "every Monday", "每周一次", "隔日一次",
                     "selang sehari", "sebulan sekali", "once a month", "2 kali seminggu"):
            self.assertTrue(not_daily_words(text), text)
        for text in ("1 kali sehari", "3 kali sehari selama 1 minggu", "twice daily for 2 weeks", "Setiap malam", "一日三次"):
            self.assertFalse(not_daily_words(text), text)

    def test_weekly_methotrexate_is_never_on_the_daily_clock(self):
        label, _ = normalize(raw(drug_name="Methotrexate", dose_amount=3,
                                 evidence={"dose_text": "Ambil 3 biji", "frequency_text": "1 kali seminggu (setiap Isnin)"}))
        plan = plan_of(label)
        self.assertTrue(label["not_daily"])
        self.assertEqual(plan["medicines"][0]["status"], "not_daily")
        self.assertEqual(plan["not_daily"], [1])
        self.assertEqual(plan["clock"], {"morning": [], "noon": [], "evening": [], "bedtime": []})
        self.assertTrue(all(not any(day["slots"].values()) for day in plan["week"]))

    def test_methotrexate_said_daily_goes_to_the_pharmacist(self):
        label, _ = normalize(raw(drug_name="Methotrexate"))
        med = plan_of(label)["medicines"][0]
        self.assertEqual(med["status"], "check")
        self.assertIn("often_weekly", med["notes"])

    def test_weekly_found_on_the_photo_when_the_reading_left_it_out(self):
        label, problems = normalize(raw(evidence={"frequency_text": "1 kali"}))
        double_check(label, problems, "X 5mg Tab\nAmbil 1 biji 1 kali seminggu\n")
        self.assertTrue(label["not_daily"])
        self.assertEqual(plan_of(label)["medicines"][0]["status"], "not_daily")

    def test_not_daily_stays_after_the_family_fills_in_a_field(self):
        label, _ = normalize(raw(not_daily=True, confirmed_fields=["times_per_day"]), allow_confirmed=True)
        self.assertTrue(label["not_daily"])
        self.assertEqual(plan_of(label)["medicines"][0]["status"], "not_daily")


class ValuesMustMatchTheWords(unittest.TestCase):
    def test_dose_must_be_the_printed_amount(self):
        label, _ = normalize(raw(dose_amount=2, evidence={"dose_text": "Take 1 tablet"}))
        self.assertIsNone(label["dose_amount"])
        self.assertIn("dose_amount", label["unclear_fields"])

    def test_times_must_be_the_printed_count(self):
        label, _ = normalize(raw(times_per_day=4, evidence={"frequency_text": "twice daily"}))
        self.assertIsNone(label["times_per_day"])
        self.assertEqual([stated_times(t) for t in ("2 kali sehari", "一日三次", "every 8 hours")], [2, 3, None])

    def test_teaspoon_is_not_tablespoon(self):
        label, _ = normalize(raw(form="liquid", dose_unit="tablespoon", evidence={"dose_text": "1 sudu teh"}))
        self.assertIsNone(label["dose_amount"])

    def test_zero_or_negative_does_not_crash(self):
        for field in ("times_per_day", "dose_amount"):
            label, _ = normalize(raw(**{field: 0}))
            self.assertIsNone(label[field])
            self.assertEqual(plan_of(label)["medicines"][0]["status"], "check")

    def test_fewer_printed_times_than_times_a_day_goes_to_the_family(self):
        label, _ = normalize(raw(times_per_day=2, printed_times=["morning"],
                                 evidence={"frequency_text": "2 kali sehari", "times_text": "pagi"}))
        med = plan_of(label)["medicines"][0]
        self.assertEqual(med["status"], "check")
        self.assertIn("times_mismatch", med["notes"])


class NoDirections(unittest.TestCase):
    """Chalton's cold medicine: the front of a Hurix's box has a name but no dose or how often."""

    def test_front_of_a_box_asks_for_the_back(self):
        label, _ = normalize(raw(drug_name="FLUAWAY", strength=None, form="capsule", dose_amount=None, dose_unit=None,
                                 times_per_day=None, traditional=True,
                                 unclear_fields=["dose_amount", "dose_unit", "times_per_day"],
                                 evidence={"name_text": "HURIX'S CAPSULE 600 Fluaway", "dose_text": "",
                                           "frequency_text": "", "strength_text": ""}))
        med = plan_of(label)["medicines"][0]
        self.assertEqual(med["status"], "check")
        self.assertIn("no_directions", med["notes"])

    def test_a_smudged_dose_is_not_called_no_directions(self):
        label, _ = normalize(raw(dose_amount=None, unclear_fields=["dose_amount"],
                                 evidence={"dose_text": "Makan [unreadable] biji"}))
        self.assertNotIn("no_directions", plan_of(label)["medicines"][0]["notes"])

    def test_a_reading_with_no_copied_words_is_not_called_no_directions(self):
        label = {"drug_name": None, "dose_amount": None, "times_per_day": None, "unclear_fields": ["dose_amount"],
                 "evidence": {}}
        self.assertNotIn("no_directions", plan_of(label)["medicines"][0]["notes"])

    def test_filled_in_by_the_family_goes_on_the_clock(self):
        label, _ = normalize(raw(dose_amount=2, times_per_day=3, confirmed_fields=["dose_amount", "times_per_day"],
                                 evidence={"dose_text": "", "frequency_text": ""}), allow_confirmed=True)
        med = plan_of(label)["medicines"][0]
        self.assertEqual(med["status"], "scheduled")
        self.assertNotIn("no_directions", med["notes"])


class DoseUnit(unittest.TestCase):
    def test_no_unit_is_never_one_dose_on_the_clock(self):
        label, _ = normalize(raw(form="liquid", dose_amount=1, dose_unit=None, evidence={"dose_text": "Ambil 1"}))
        med = plan_of(label)["medicines"][0]
        self.assertEqual(med["status"], "check")
        self.assertIn("missing:dose_unit", med["notes"])

    def test_biji_for_a_tablet_gives_the_unit(self):
        label, _ = normalize(raw(dose_amount=2, dose_unit=None, evidence={"dose_text": "Ambil 2 biji"}))
        self.assertEqual(label["dose_unit"], "tablet")
        self.assertEqual(plan_of(label)["medicines"][0]["status"], "scheduled")


class RemovedStaysRemoved(unittest.TestCase):
    def test_food_instruction_removed_by_the_double_check_does_not_come_back(self):
        label, problems = normalize(raw(meal="after_food", evidence={"meal_text": "SELEPAS makan"}))
        double_check(label, problems, "X 5mg Tab\nAmbil 1 biji 1 kali sehari\n")   # no food words on the photo
        self.assertIsNone(label["meal"])
        again, _ = normalize(label, allow_confirmed=True)    # the page sends the label back to make the plan
        self.assertIsNone(again["meal"])


class Courses(unittest.TestCase):
    def test_finished_course_is_not_on_todays_clock(self):
        label, _ = normalize(raw(duration_days=3, dispensed_date="2026-12-01"))
        plan = plan_of(label, date(2026, 12, 12))
        self.assertEqual(plan["clock"]["morning"], [])
        self.assertEqual(plan["medicines"][0]["status"], "check")      # never dropped without a word
        self.assertEqual(plan["check"], [1])
        self.assertIn("course_done", plan["medicines"][0]["notes"])

    def test_undated_course_keeps_its_first_day(self):
        label, _ = normalize(raw(duration_days=5, start_date="2026-12-10"), allow_confirmed=True)
        med = plan_of(label, date(2026, 12, 12))["medicines"][0]
        self.assertEqual((med["start"], med["course_end"]), ("2026-12-10", "2026-12-14"))
        model_answer, _ = normalize(raw(start_date="2020-01-01"))    # the model can never set it
        self.assertIsNone(model_answer["start_date"])



class RangeWhenNeeded(unittest.TestCase):
    """Shereena (15 Dec 2026): a handwritten pharmacy label said "1-2 times daily" with "when needed" circled. How often
    was left unclear (not guessed); after asking, the family picks "When needed, at most 2 a day" on the page."""

    def test_family_choice_puts_it_in_the_when_needed_box(self):
        # what the page sends after the family fills it in: the filled fields leave unclear_fields
        label, _ = normalize(raw(drug_name="ATRIZINE", times_per_day=None, as_needed=True, max_times_per_day=2,
                                 unclear_fields=[],
                                 confirmed_fields=["times_per_day", "as_needed", "max_times_per_day"],
                                 evidence={"frequency_text": "1-2 Kali Sehari"}),
                             allow_confirmed=True)
        self.assertTrue(label["as_needed"])
        self.assertEqual(label["max_times_per_day"], 2)
        self.assertNotIn("times_per_day", label["unclear_fields"])
        plan = plan_of(label)
        med = plan["medicines"][0]
        self.assertEqual(med["status"], "as_needed")
        self.assertEqual(sum(len(v) for v in plan["clock"].values()), 0)   # never on a fixed time

    def test_without_the_choice_it_stays_unclear(self):
        label, _ = normalize(raw(times_per_day=None, unclear_fields=["times_per_day"],
                                 evidence={"frequency_text": "1-2 Kali Sehari"}), allow_confirmed=True)
        self.assertNotEqual(plan_of(label)["medicines"][0]["status"], "scheduled")


if __name__ == "__main__":
    unittest.main()


class AuntsLabels(unittest.TestCase):
    """Five real labels from a tester's family (13 Dec 2026): two problems the live app had."""
    PRINTED = ("Sertraline HCl 50mg Tab\nAmbil 1/2 biji 1 Kali Sehari\nBoleh diambil SEBELUM ATAU SELEPAS makan\n"
               "02/12/26-13/01/27 [42 hari] 21 biji RM3.36\nUBAT TERKAWAL JAUHI DARIPADA KANAK-KANAK 02/12/2026 11:52 AM")

    def test_one_hour_before_or_two_hours_after_food_is_before_food(self):
        for words in ("Diambil 1 jam sebelum atau 2 jam selepas makan", "Take 1 hour before or 2 hours after food",
                      "饭前1小时或饭后2小时服用"):
            label, _ = normalize(raw(meal="after_food", evidence={"meal_text": words}))
            self.assertEqual(label["meal"], "before_food", words)

    def test_dates_written_on_a_label(self):
        self.assertEqual(dates_in(self.PRINTED), {(2026, 12, 2), (2027, 1, 13)})
        self.assertEqual(dates_in("2026年12月2日"), {(2026, 12, 2)})
        self.assertEqual(dates_in("Tarikh: 2 Dis 2026"), {(2026, 12, 2)})
        self.assertEqual(dates_in("Ambil 1/2 biji 1 kali, RM3.36, 2.5mg, 11:52"), set())

    def test_year_read_as_the_models_own_year_takes_the_printed_year(self):
        label, problems = normalize(raw(dispensed_date="2025-12-02"))
        check_date(label, problems, self.PRINTED)
        self.assertEqual(label["dispensed_date"], "2026-12-02")

    def test_date_not_on_the_photo_is_removed_so_the_medicine_stays_on_the_clock(self):
        # The live app read 02/12/26 as 2025-02-02: with "42 hari" the course looked finished in March 2025.
        label, problems = normalize(raw(dispensed_date="2025-02-02", duration_days=42))
        check_date(label, problems, self.PRINTED)
        self.assertIsNone(label["dispensed_date"])
        self.assertEqual(plan_of(label)["medicines"][0]["status"], "scheduled")

    def test_a_printed_date_or_a_date_the_family_typed_stays(self):
        label, problems = normalize(raw(dispensed_date="2026-12-02"))
        check_date(label, problems, self.PRINTED)
        self.assertEqual(label["dispensed_date"], "2026-12-02")
        label, problems = normalize(raw(dispensed_date="2025-02-02", confirmed_fields=["dispensed_date"]),
                                    allow_confirmed=True)
        check_date(label, problems, self.PRINTED)
        self.assertEqual(label["dispensed_date"], "2025-02-02")
        label, problems = normalize(raw(dispensed_date="2026-12-02"))
        check_date(label, problems, None)  # no second look: nothing to compare with
        self.assertEqual(label["dispensed_date"], "2026-12-02")

    def test_years_that_disagree_take_the_two_digit_one(self):
        # The transcription itself wrote the printed 23/10/2026 as 23/10/2025 (atorvastatin label).
        page = "23/10/26-13/11/26 [21 hari] 30 biji RM3.00\nUBAT TERKAWAL 23/10/2025 10:58 AM"
        label, problems = normalize(raw(dispensed_date="2025-10-23"))
        check_date(label, problems, page)
        self.assertEqual(label["dispensed_date"], "2026-10-23")

    def test_end_of_a_printed_range_becomes_its_start(self):
        self.assertEqual(date_ranges(self.PRINTED), {(2027, 1, 13): (2026, 12, 2)})
        label, problems = normalize(raw(dispensed_date="2027-01-13"))
        check_date(label, problems, self.PRINTED)
        self.assertEqual(label["dispensed_date"], "2026-12-02")

    def test_a_date_in_the_future_never_moves_the_clock(self):
        label, _ = normalize(raw(dispensed_date="2027-01-13", quantity=42))
        med = plan_of(label)["medicines"][0]
        self.assertEqual(med["refill_by"], "2027-01-16")  # 42 days from today (12 Dec), less 7

    def test_a_pen_circle_around_the_printed_dose_is_still_the_dose(self):
        page = "Atorvastatin 40mg Tab\nAmbil [circled 1] biji     Setiap malam"
        self.assertTrue(found_in("Ambil 1 biji", page))
        self.assertFalse(found_in("Ambil 2 biji", page))
        self.assertFalse(found_in("Ambil 1 biji", "Ambil [crossed out 1] 2 biji"))


class ChosenDays(unittest.TestCase):
    """A doctor's comment (15 Dec 2026): seniors take some medicines only on some days, e.g. A on Mon, Wed, Fri and
    B on Sat and Sun. The family chooses the days on the page (0 = Monday); the clock shows it only on those days."""

    TODAY = date(2026, 12, 14)   # a Monday

    def test_days_from_the_page_put_a_daily_label_on_those_days_only(self):
        label, _ = normalize(raw(days=[4, 0, 2, 2]), allow_confirmed=True)
        self.assertEqual(label["days"], [0, 2, 4])
        plan = plan_of(label, self.TODAY)
        med = plan["medicines"][0]
        self.assertEqual(med["status"], "scheduled")
        self.assertEqual(med["days"], [0, 2, 4])
        self.assertIn("days", med["notes"])
        self.assertEqual(plan["clock"]["morning"], [1])          # the whole-day chart still lists it, with its days
        on = [d["weekday"] for d in plan["week"] if d["slots"]["morning"]]
        self.assertEqual(on, [0, 2, 4])                          # Mon, Wed, Fri of the pill box

    def test_weekly_label_goes_on_the_clock_once_the_family_chooses_the_day(self):
        label, _ = normalize(raw(drug_name="Methotrexate", dose_amount=3, times_per_day=None, days=[0],
                                 evidence={"dose_text": "Ambil 3 biji", "frequency_text": "1 kali seminggu (setiap Isnin)"}),
                             allow_confirmed=True)
        self.assertTrue(label["not_daily"])
        plan = plan_of(label, self.TODAY)
        med = plan["medicines"][0]
        self.assertEqual(med["status"], "scheduled")
        self.assertEqual(med["slots"], ["morning"])
        self.assertEqual(plan["not_daily"], [])
        self.assertEqual([d["date"] for d in plan["week"] if d["slots"]["morning"]], ["2026-12-14"])

    def test_without_days_a_weekly_label_stays_off_the_clock(self):
        label, _ = normalize(raw(evidence={"frequency_text": "1 kali seminggu"}), allow_confirmed=True)
        self.assertEqual(plan_of(label, self.TODAY)["medicines"][0]["status"], "not_daily")

    def test_the_reading_can_never_set_days(self):
        label, _ = normalize(raw(days=[0, 2]))
        self.assertIsNone(label["days"])

    def test_all_seven_days_or_nonsense_means_every_day(self):
        for days in (list(range(7)), [], [7, -1, "1", True]):
            label, _ = normalize(raw(days=days), allow_confirmed=True)
            self.assertIsNone(label["days"], days)

    def test_when_needed_medicines_ignore_days(self):
        label, _ = normalize(raw(as_needed=True, days=[5, 6]), allow_confirmed=True)
        med = plan_of(label, self.TODAY)["medicines"][0]
        self.assertEqual(med["status"], "as_needed")
        self.assertIsNone(med["days"])

    def test_refill_counts_only_the_chosen_days(self):
        label, _ = normalize(raw(quantity=30, dispensed_date="2026-12-14", days=[0, 2, 4]), allow_confirmed=True)
        med = plan_of(label, self.TODAY)["medicines"][0]
        self.assertEqual(med["run_out"], "2027-02-22")           # 30 tablets, 3 a week: 70 days
