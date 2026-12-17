"""Fixes from real testers' notes (docs/finals/caregiver-tests.md), 16 Dec 2026.

- Shereena (15 Dec) couldn't find how to add one more medicine without starting again: Today has "➕ Add a medicine",
  the same add flow as Family.
- Shereena's handwritten label said "when needed" and "1-2 times a day": the fill-in list has "When needed (no reminder)"
  for a label with no number. No most-times-a-day is made up: the clock says to ask the pharmacist.
- Responsible AI (be open): right under the Ask box, in the chosen language, a line says the answers are made by AI and
  can be wrong, and to check with the pharmacist or doctor.
- The Ask box's placeholder, the Ask button and "Print or save the clock" were still English in every language.
"""

import re
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from jam_ubat.schedule import build_plan  # noqa: E402
from jam_ubat.schema import normalize  # noqa: E402

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
APP = (FRONTEND / "app.js").read_text(encoding="utf-8")
HTML = (FRONTEND / "index.html").read_text(encoding="utf-8")
I18N = (FRONTEND / "i18n.js").read_text(encoding="utf-8")


class AddFromToday(unittest.TestCase):
    def today_actions(self):
        start = APP.index('el("div", { class: "today-actions" }')
        return APP[start:APP.index("renderNow();", start)]

    def test_today_has_the_add_button(self):
        actions = self.today_actions()
        self.assertIn("onclick: startAddMedicine }, t.fam.add)", actions)

    def test_family_and_today_open_the_same_add_flow(self):
        self.assertIn('$("#addMedBtn").addEventListener("click", startAddMedicine);', APP)
        body = re.search(r"function startAddMedicine\(\) \{(.*?)\n  \}", APP, re.S).group(1)
        self.assertIn('setView("setup")', body)
        self.assertIn("#stepInput", body)

    def test_no_unused_manage_phrase(self):
        self.assertNotIn("today.manage", APP)
        self.assertNotIn(" manage: ", I18N)



class WhenNeededWithNoNumber(unittest.TestCase):
    def test_the_fill_in_list_offers_it(self):
        self.assertIn('el("option", { value: "prn", text: f.whenNeeded || EN_FIX_WHEN_NEEDED })', APP)
        for phrase in ('whenNeeded: "When needed (no reminder)"', 'whenNeeded: "需要时才吃（不设提醒）"',
                       'whenNeeded: "Bila perlu sahaja (tiada peringatan)"'):
            self.assertIn(phrase, I18N)

    def test_no_number_is_made_up(self):
        self.assertIn('label.max_times_per_day = timesIn.value === "prn" ? null : Number(timesIn.value.slice(4));', APP)
        self.assertIn('whenNeeded && label.max_times_per_day && "max_times_per_day"', APP)

    def test_the_clock_and_the_whatsapp_list_say_ask_the_pharmacist(self):
        self.assertEqual(APP.count("m.max_times_per_day ? t.maxTimes(m.max_times_per_day) : t.maxAsk"), 2)

    def test_the_plan_puts_it_with_when_needed_never_at_a_fixed_time(self):
        # What the page sends back after the family picks "When needed (no reminder)" for an unclear how-often.
        sent = {"drug_name": "ATRIZINE", "strength": "10mg", "form": "tablet", "dose_amount": 1, "dose_unit": "tablet",
                "times_per_day": None, "printed_times": [], "meal": "after_food", "as_needed": True, "max_times_per_day": None,
                "unclear_fields": [], "confirmed_fields": ["times_per_day", "as_needed"],
                "evidence": {"name_text": "Atrizine 10mg", "dose_text": "1 tab", "frequency_text": "1-2 times daily",
                             "strength_text": "10mg", "meal_text": "after food", "times_text": ""}}
        label, problems = normalize(sent, allow_confirmed=True)
        self.assertEqual(problems, [])
        plan = build_plan([label], date(2026, 12, 16))
        self.assertEqual(plan["as_needed"], [1])
        self.assertEqual(plan["medicines"][0]["status"], "as_needed")
        self.assertIsNone(plan["medicines"][0]["max_times_per_day"])
        self.assertEqual(plan["medicines"][0]["slots"], [])
        self.assertFalse(any(1 in numbers for numbers in plan["clock"].values()))



class AiNoticeUnderAsk(unittest.TestCase):
    def test_the_notice_is_right_under_the_ask_box(self):
        ask = HTML[HTML.index('<form id="askForm"'):]
        after = ask[ask.index("</form>") + len("</form>"):].lstrip()
        self.assertTrue(after.startswith('<p id="askNote" class="hint ask-note">Answers are made by AI'), after[:80])

    def test_only_one_notice_in_the_ask_section(self):
        section = HTML[HTML.index('id="famAsk"'):HTML.index("</details>", HTML.index('id="famAsk"'))]
        self.assertNotIn("Answers come only from these labels", section)
        self.assertEqual(section.count("hint"), 2)   # the AI notice and the (hidden) microphone note

    def test_six_languages_each_say_ai(self):
        block = I18N[I18N.index("const ASK_NOTE = {"):I18N.index("};", I18N.index("const ASK_NOTE = {"))]
        lines = re.findall(r'^    (zh|ms|en|ta|id|tl): "(.+)",$', block, re.M)
        self.assertEqual({code for code, _ in lines}, {"zh", "ms", "en", "ta", "id", "tl"})
        for code, text in lines:
            self.assertIn("AI", text, code)
        self.assertIn('$("#askNote").textContent = t.askNote;', APP)



class NoEnglishLeftOnDailyPages(unittest.TestCase):
    def test_the_three_are_set_in_the_chosen_language(self):
        for line in ('$("#askInput").placeholder = t.askPh;', '$("#askBtn").textContent = t.askBtn;',
                     '$("#printBtn").textContent = t.printClock;'):
            self.assertIn(line, APP)
        self.assertIn('<button id="askBtn" class="primary" type="submit">Ask</button>', HTML)

    def test_six_languages_and_only_english_is_english(self):
        block = I18N[I18N.index("const WORDS = {"):I18N.index("  };", I18N.index("const WORDS = {"))]
        rows = dict(re.findall(r'^    (zh|ms|en|ta|id|tl): (\{.+\}),$', block, re.M))
        self.assertEqual(set(rows), {"zh", "ms", "en", "ta", "id", "tl"})
        for code, row in rows.items():
            if code != "en":
                for english in ("Ask about these medicines", '"Ask"', "Print or save"):
                    self.assertNotIn(english, row, code)


if __name__ == "__main__":
    unittest.main()
