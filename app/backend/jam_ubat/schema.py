"""The one JSON shape for a pharmacy label read by the model.

The reader copies what is printed and never guesses. A field that is printed but
can't be read is null and listed in unclear_fields. A field that is not printed
is null and not listed.
"""

import re
from fractions import Fraction

FORMS = ["tablet", "capsule", "liquid", "inhaler", "cream", "injection", "other"]
# application = put on the skin (creams). gram, sachet, pill, drop, teaspoon and tablespoon are common on
# traditional Chinese medicine (TCM) and Chinese-language labels. "other" is a unit the app does not know:
# such a medicine goes to "ask the pharmacist" instead of the clock (schedule.py), never "1 dose".
FORM_ALIASES = {"pill": "tablet", "pills": "tablet", "powder": "other", "granules": "other", "drops": "liquid"}
DOSE_UNITS = ["tablet", "capsule", "ml", "puff", "application", "gram", "sachet", "pill", "drop", "teaspoon",
              "tablespoon", "vial", "other"]  # vial = 支, a small oral-liquid vial
SLOTS = ["morning", "noon", "evening", "bedtime"]
MAX_SOLID_DOSE = 20   # tablets or capsules at one time; the fill-in form allows the same (frontend/app.js)
MAX_TEXT, MAX_WARNINGS, MAX_EVIDENCE = 200, 8, 400   # characters / warnings kept from one label
MEALS = ["before_food", "after_food", "with_food"]

# Fields the reader may list in unclear_fields.
FLAGGABLE = [
    "drug_name", "strength", "form", "dose_amount", "dose_unit", "times_per_day",
    "printed_times", "meal", "max_times_per_day", "duration_days", "quantity",
    "dispensed_date",
]


def _nullable(json_type, description, **extra):
    return {"type": [json_type, "null"], "description": description, **extra}


EVIDENCE_FIELDS = {
    "dose_text": "dose_amount",
    "frequency_text": "times_per_day",
    "strength_text": "strength",
}
UNREADABLE_MARK = "[unreadable]"
EVIDENCE_KEYS = ["name_text", *EVIDENCE_FIELDS, "meal_text", "times_text"]  # name_text is checked against the MOH list (formulary.py)

LABEL_SCHEMA = {
    "type": "object",
    "properties": {
        "evidence": {
            "type": "object",
            "description": (
                "Fill this FIRST. Copy exactly the printed words that give the medicine name, the dose, how often, and the strength, "
                "in the language printed. Write [unreadable] in place of any character covered by a smudge, stain, "
                "blur, glare or tear. Use an empty string if that information is not printed at all."
            ),
            "properties": {
                "name_text": {"type": "string", "description": "The whole medicine line exactly as printed (name, strength, form), letter by letter, even if it looks misspelled. Write [unreadable] where anything on it is covered, e.g. 'METOPROLOL [unreadable] TAB'."},
                "dose_text": {"type": "string", "description": "e.g. 'Makan 1 biji' or 'Take [unreadable] tablet(s)'"},
                "frequency_text": {"type": "string", "description": "e.g. '2 kali sehari', 'BD', 'up to 3 times a day'"},
                "strength_text": {"type": "string", "description": "e.g. '500mg'"},
                "times_text": {"type": "string", "description": "The printed words about the time of day, e.g. '(pagi & malam)', 'ON', 'before bed', '早晚', '睡前'. Empty if none."},
                "meal_text": {"type": "string", "description": "The printed words about food or meals, e.g. 'SELEPAS MAKAN', 'after meals', 'sebelum sarapan', '饭后'. Empty if none."},
            },
            "required": ["name_text", "dose_text", "frequency_text", "strength_text", "meal_text", "times_text"],
        },
        "drug_name": _nullable("string", "Generic medicine name only, as printed, in capitals, without strength or form. Example: METFORMIN. "
                                           "A Chinese-only label keeps its Chinese name, e.g. 六味地黄丸."),
        "strength": _nullable("string", "Strength as printed, for example 500mg or 3.35g/5ml."),
        "form": _nullable("string", "What kind of medicine it is.", enum=FORMS + [None]),
        "dose_amount": _nullable("number", "Amount taken each time, as a number. Half a tablet is 0.5."),
        "dose_unit": _nullable("string", "Unit of dose_amount.", enum=DOSE_UNITS + [None]),
        "times_per_day": _nullable("integer", "Fixed number of doses a day. Null for when-needed medicines."),
        "printed_times": {
            "type": "array",
            "items": {"type": "string", "enum": SLOTS},
            "description": "Times of day printed on the label, mapped to the four slots. Empty if none is printed.",
        },
        "meal": _nullable("string", "Food instruction as printed.", enum=MEALS + [None]),
        "not_daily": {"type": "boolean", "description": "True when the label says it is NOT taken every day: once a "
                      "week, on certain days, every other day or once a month."},
        "as_needed": {"type": "boolean", "description": "True for when-needed (PRN) medicines."},
        "traditional": {"type": "boolean", "description": (
            "True for traditional medicine: Chinese herbal or patent medicine (中药, 中成药), jamu, Ayurvedic or other "
            "herbal remedies. False for ordinary pharmacy, clinic or hospital medicines.")},
        "max_times_per_day": _nullable("integer", "For when-needed medicines: the printed 'up to N times a day'."),
        "duration_days": _nullable("integer", "Printed course length in days, for example 'for 5 days'."),
        "quantity": _nullable("number", "Total amount dispensed, as printed."),
        "dispensed_date": _nullable("string", "Date on the label as YYYY-MM-DD."),
        "indication": _nullable("string", "What the medicine is for, if printed."),
        "warnings": {"type": "array", "items": {"type": "string"}, "description": "Warnings printed on the label, copied."},
        "unclear_fields": {
            "type": "array",
            "items": {"type": "string", "enum": FLAGGABLE},
            "description": "Fields that are printed but cannot be read. Each of these must be null.",
        },
    },
    "required": [
        "evidence", "drug_name", "strength", "form", "dose_amount", "dose_unit", "times_per_day",
        "printed_times", "meal", "as_needed", "traditional", "not_daily", "max_times_per_day", "duration_days",
        "quantity", "dispensed_date", "indication", "warnings", "unclear_fields",
    ],
}

KEYS = list(LABEL_SCHEMA["properties"])


def _to_number(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip().replace("½", "1/2").replace(",", ".")
    try:
        return float(Fraction(text))
    except (ValueError, ZeroDivisionError):
        return None


def _to_int(value):
    number = _to_number(value)
    if number is None or number != int(number):
        return None
    return int(number)


def _to_text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


_NUMBER_WORDS = {"one", "two", "three", "four", "half", "satu", "dua", "tiga", "empat", "setengah", "separuh"}
_FREQ_WORDS = {"once", "twice", "thrice", "sekali", "od", "bd", "bid", "tds", "tid", "qid", "qds",
               "on", "om", "hs", "nocte", "mane"}


# Chinese labels often write numbers in characters: 每次一丸, 一日三次, 每次半包.
_CHINESE_NUMBER = re.compile(r"[一二两三四五六七八九十半]")


def _has_number(text):
    return (bool(re.search(r"[0-9½¼¾]", text)) or bool(_CHINESE_NUMBER.search(text))
            or bool(_NUMBER_WORDS & set(re.findall(r"[a-z]+", text.lower()))))


# Words that say how a dose is counted. "biji" (Malay) is used for tablets and capsules alike.
_UNIT_WORDS = {
    "count": re.compile(r"\b(tab\w*|cap\w*|biji|kapsul|pills?|pil)\b|粒|片|胶囊|丸|மாத்திரை|கேப்சூல்"),
    "ml": re.compile(r"\d\s*ml\b|\bmls?\b|millilit|毫升|மி\.?லி"),
    "puff": re.compile(r"\b(puffs?|sedutan|semburan|sprays?)\b|喷|吸入"),
    "gram": re.compile(r"\d\s*g\b|\bgrams?\b|克"),
    "sachet": re.compile(r"\b(sachets?|paket|uncang)\b|包|袋"),
    "drop": re.compile(r"\b(drops?|titis(an)?)\b|滴"),
    "vial": re.compile(r"\b(vials?|ampoules?)\b|支"),
    "spoon": re.compile(r"\b(sudu|spoons?|teaspoons?|tablespoons?|tsp|tbsp)\b|匙"),
}
# A tablespoon is three teaspoons: when the label names which spoon, the answer must be that spoon.
_SPOON_WORDS = {
    "teaspoon": re.compile(r"sudu (kecil|teh)|\bteaspoons?\b|\btsp\b|茶匙|小匙|小勺"),
    "tablespoon": re.compile(r"sudu besar|\btablespoons?\b|\btbsp\b|汤匙|湯匙|大匙|大勺"),
}
_UNIT_GROUP = {"tablet": "count", "capsule": "count", "pill": "count", "ml": "ml", "puff": "puff", "gram": "gram",
               "sachet": "sachet", "drop": "drop", "teaspoon": "spoon", "tablespoon": "spoon", "vial": "vial"}
_FORM_GROUP = {"tablet": "count", "capsule": "count", "liquid": "ml", "inhaler": "puff"}


def _unit_conflict(out):
    """Why the dose unit can't be trusted (e.g. 'ml' for a tablet), or None."""
    group = _UNIT_GROUP.get(out["dose_unit"])
    if group is None:
        return None
    text = out["evidence"]["dose_text"].lower()
    said = {g for g, words in _UNIT_WORDS.items() if words.search(text)}
    if group == "spoon":
        spoons = {name for name, words in _SPOON_WORDS.items() if words.search(text)}
        if spoons and out["dose_unit"] not in spoons:
            return f"the label says {'/'.join(sorted(spoons))} but the answer is {out['dose_unit']}"
    if said:
        return None if group in said else f"the label says {'/'.join(sorted(said))} but the answer is {out['dose_unit']}"
    form = _FORM_GROUP.get(out["form"])
    return f"a {out['form']} measured in {out['dose_unit']}" if form and form != group else None


# Printed food words -> meal. "Makan 1 biji" (take 1 tablet) and "sebelum tidur" (before sleep) are not food words.
_MEAL_WORDS = {
    "after_food": re.compile(r"selepas makan|lepas makan|sesudah makan|after (food|meals?|breakfast|lunch|dinner|eating)|\bpc\b|饭后|餐后|食后"),
    "before_food": re.compile(r"sebelum makan|sebelum sarapan|before (food|meals?|breakfast|lunch|dinner|eating)|\bac\b|empty stomach|perut kosong|饭前|餐前|空腹"),
    "with_food": re.compile(r"bersama makanan|semasa makan|with (food|meals?)|随餐|与食物同服|饭时|吃饭时"),
}


# Printed time-of-day words -> clock slots (same mapping as the reading rules in prompts.py).
_TIME_WORDS = {
    "morning": re.compile(r"\bpagi\b|sarapan|morning|breakfast|\bom\b|\bmane\b|早"),
    "noon": re.compile(r"tengah hari|\bnoon\b|lunch|中午|午"),
    "evening": re.compile(r"petang|malam|evening|night|dinner|\bon\b|nocte|晚"),
    "bedtime": re.compile(r"sebelum tidur|before (bed|sleep)|bedtime|\bhs\b|睡前|临睡"),
}


def _slots_from_words(text):
    t = text.lower()
    return {slot for slot, words in _TIME_WORDS.items() if words.search(t)}


# "Before or after food" / "with or without food": the label leaves it free, so there is no food instruction.
_MEAL_EITHER = re.compile(r"sebelum atau (selepas|sesudah)|(selepas|sesudah) atau sebelum|before or after|after or before|"
                          r"with or without (food|meals?)|dengan atau tanpa makan|饭前饭后均可|饭前或饭后|饭后或饭前|"
                          r"餐前或餐后|餐前餐后均可")


# "1 jam sebelum atau 2 jam selepas makan" (1 hour before or 2 hours after food) means an empty stomach: before food,
# never "after food" (pantoprazole, found on a real label). Checked before "before or after", which it contains.
_TIME_UNIT = r"(jam|minit|hours?|hrs?|minutes?|mins?)"
_MEAL_EMPTY = re.compile(
    rf"\d+\s*{_TIME_UNIT}\s*sebelum\s*(makan\s*)?atau\s*\d+\s*{_TIME_UNIT}\s*(selepas|sesudah)|"
    rf"\d+\s*{_TIME_UNIT}\s*before\s*((food|meals?|eating)\s*)?or\s*\d+\s*{_TIME_UNIT}\s*after|"
    r"(饭|餐)前\s*[0-9一二两三半]+\s*个?(小时|钟头|分钟)\s*(或|或者)\s*(饭|餐)后\s*[0-9一二两三半]+\s*个?(小时|钟头|分钟)")


def _meal_from_words(text):
    """The one meal instruction the copied words give, "" when they name no food at all (or say either is fine),
    or None when they name more than one."""
    if _MEAL_EMPTY.search(text.lower()):
        return "before_food"
    if _MEAL_EITHER.search(text.lower()):
        return ""
    found = {meal for meal, words in _MEAL_WORDS.items() if words.search(text.lower())}
    return found.pop() if len(found) == 1 else ("" if not found else None)


_STRENGTH_UNIT = re.compile(r"\d\s*(mg|g|mcg|µg|ug|ml|l|%|iu|units?|mmol|meq|克|毫克|微克|毫升|单位)\b|\d\s*(克|毫克|微克|毫升|%)")


# "Setiap malam" (every night) or "每晚" says once a day without a number.
_EVERY_ONE = re.compile(r"(setiap|tiap|tiap-tiap) (pagi|malam|petang|tengah hari)|every (morning|night|evening)|"
                        r"each (morning|night|evening)|\bnightly\b|每晚|每早|每天(早上|晚上)|每日(早|晚)|每天早|每天晚")

# Not every day: once a week, certain days, every other day, once a month. Methotrexate is taken once a week, and taken
# every day it can kill, so a medicine like this never goes on the daily clock. A course length ("selama 2 minggu",
# "for 2 weeks") is not a frequency and is taken out first.
_COURSE_LENGTH = re.compile(r"(selama|untuk|for|during|bagi|dalam)\s+[0-9]+\s*(minggu|weeks?|bulan|months?)|"
                            r"(连服|连续|共|服用?)\s*[0-9一二两三四五六七八九十]+\s*(周|週|个月|個月|星期)")
_NOT_DAILY = re.compile(
    r"minggu|\bweeks?\b|weekly|fortnight|bulan|\bmonths?\b|monthly|"
    r"selang sehari|berselang|alternate days?|every other day|\beod\b|every [0-9]+ days|setiap [0-9]+ hari|[0-9]+ hari sekali|"
    r"\b(isnin|selasa|rabu|khamis|jumaat|sabtu|ahad|senin|kamis|jumat)\b|"
    r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)s?\b|"
    r"\blinggo\b|\bbuwan\b|周|週|星期|礼拜|禮拜|每月|个月|個月|隔日|隔天|வாரம|மாதம")
# The same, in the stricter form used on a whole-label transcription (where "4 minggu" may be the supply length).
NOT_DAILY_PHRASE = re.compile(
    r"(kali|sekali)\s*(se|satu |dalam |per )?minggu|seminggu\s*(sekali|[0-9]+\s*kali)|once (a |per |every )?week|"
    r"\bweekly\b|(times|x)\s*(a|per)\s*week|every (week|other day|[0-9]+ days|monday|tuesday|wednesday|thursday|friday|"
    r"saturday|sunday)|(kali|sekali)\s*(se|satu |dalam |per )?bulan|sebulan\s*sekali|once (a |per |every )?month|"
    r"\bmonthly\b|selang sehari|alternate days?|\beod\b|setiap (hari )?(isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)|"
    r"每周|每星期|每週|每月|隔日|隔天|周[一二三四五六日天]服")


def not_daily_words(text):
    """True when copied timing words say the medicine is not taken every day."""
    return bool(_NOT_DAILY.search(_COURSE_LENGTH.sub(" ", text.lower())))


_CN_DIGIT = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}


def _cn_int(text):
    """一 -> 1, 十 -> 10, 十五 -> 15, 二十 -> 20."""
    if "十" in text:
        tens, _, ones = text.partition("十")
        return _CN_DIGIT.get(tens, 1) * 10 + _CN_DIGIT.get(ones, 0)
    return _CN_DIGIT.get(text)


_COUNT_WORDS = {"satu": 1, "one": 1, "dua": 2, "two": 2, "tiga": 3, "three": 3, "empat": 4, "four": 4}
_WORD_TIMES = {"once": 1, "sekali": 1, "od": 1, "om": 1, "hs": 1, "nocte": 1, "mane": 1,
               "twice": 2, "bd": 2, "bid": 2, "thrice": 3, "tds": 3, "tid": 3, "qid": 4, "qds": 4}


# "Every 8 hours", "setiap 6–8 jam", "every 6 to 8 hours", "q8h", "8-hourly", "每8小时", "每6至8小時" (also in frontend/app.js).
_CN_N = r"([0-9]+|[一二两三四五六七八九十]+)"
_EVERY_N_HOURS = re.compile(
    r"(setiap|tiap|every|each)\s*[0-9]+\s*(([-–—~]|to|hingga|ke|atau|or)\s*[0-9]+\s*)?(jam|hours?|hrs?)\b"
    r"|\bq\s*[0-9]+(\s*[-–—~]\s*[0-9]+)?\s*h\b|[0-9]+\s*[-–—]?\s*hourly"
    r"|每\s*" + _CN_N + r"(\s*[-–—~至到]\s*" + _CN_N + r")?\s*(个|個)?\s*(小时|小時)")


def stated_times(text):
    """How many times a day the copied words plainly say, or None (not said, said two ways, or 'every 8 hours')."""
    t = text.lower()
    if re.search(r"\bjam\b|hours?|\bhrs?\b|小时|小時", t):
        return None
    found = {int(m.group(1)) for m in re.finditer(r"([0-9]+)\s*(kali|times|x\b|次)", t)}
    found |= {_cn_int(m.group(1)) for m in re.finditer(r"([一二两三四五六七八九十]+)\s*次", t)}
    found |= {_COUNT_WORDS[m.group(1)] for m in re.finditer(r"\b(satu|dua|tiga|empat|one|two|three|four)\s+(kali|times)", t)}
    found |= {_WORD_TIMES[w] for w in re.findall(r"[a-z]+", t) if w in _WORD_TIMES}
    if _EVERY_ONE.search(t):
        found.add(1)
    if not found and (re.search(r"\b(daily|sehari)\b|every day|setiap hari", t) or any(w in t for w in ("每日", "每天", "日服"))):
        found.add(1)
    found.discard(None)
    return found.pop() if len(found) == 1 else None


_FRACTIONS = {"½": 0.5, "¼": 0.25, "¾": 0.75}
_NUMBER_VALUES = {"one": 1, "two": 2, "three": 3, "four": 4, "half": 0.5, "satu": 1, "dua": 2, "tiga": 3, "empat": 4,
                  "setengah": 0.5, "separuh": 0.5}
_NUMBER_TOKEN = re.compile(r"(?P<whole>[0-9]+)\s+(?P<mn>[0-9]+)\s*/\s*(?P<md>[0-9]+)|(?P<n>[0-9]+)\s*/\s*(?P<d>[0-9]+)|"
                           r"(?P<w>[0-9]+)?\s*(?P<v>[½¼¾])|(?P<dec>[0-9]+(?:[.,][0-9]+)?)|"
                           r"(?P<cn>[一二两三四五六七八九十]+)?(?P<half>半)|(?P<cn2>[一二两三四五六七八九十]+)")


def numbers_in(text):
    """Every amount the copied dose words give: 'Ambil 1/2 biji' -> {0.5}, '1½' -> {1.5}, '每次一丸' -> {1}."""
    t = text.lower()
    out = set()
    # 一粒半 / 1片半 = one and a half
    one_and_half = r"([一二两三四五六七八九十]+|[0-9]+)\s*(粒|片|丸|包|袋|支|匙|颗)半"
    for m in re.finditer(one_and_half, t):
        whole = m.group(1)
        out.add((int(whole) if whole.isdigit() else _cn_int(whole)) + 0.5)
    t = re.sub(one_and_half, " ", t)
    for m in _NUMBER_TOKEN.finditer(t):
        if m.group("whole"):
            out.add(int(m.group("whole")) + int(m.group("mn")) / max(int(m.group("md")), 1))
        elif m.group("n"):
            out.add(int(m.group("n")) / max(int(m.group("d")), 1))
        elif m.group("v"):
            out.add(int(m.group("w") or 0) + _FRACTIONS[m.group("v")])
        elif m.group("dec"):
            out.add(float(m.group("dec").replace(",", ".")))
        elif m.group("half"):
            whole = m.group("cn")
            out.add((_cn_int(whole) or 0) + 0.5 if whole and whole != "一" else 0.5)  # 一半 = half
        elif m.group("cn2"):
            out.add(_cn_int(m.group("cn2")))
    out |= {_NUMBER_VALUES[w] for w in re.findall(r"[a-z]+", t) if w in _NUMBER_VALUES}
    out.discard(None)
    return out


def _frequency_supported(text):
    """True when the copied words really state how often (not just 'kali sehari' with the number covered)."""
    t = text.lower()
    words = set(re.findall(r"[a-z]+", t))
    if "次" in t:   # Chinese: the count stands right before 次 (一日三次, 每日2次); the 一 in 一日 is "per day"
        return bool(re.search(r"([0-9]+|[一二两三四五六七八九十]+)\s*次", t))
    if _has_number(t) or _FREQ_WORDS & words:
        return True
    if "kali" in words:          # 'N kali sehari' with N missing
        return False
    return (bool({"daily", "sehari"} & words) or "every day" in t or "setiap hari" in t or bool(_EVERY_ONE.search(t))
            or any(w in t for w in ("每日", "每天", "日服")))


# Codex T01, 17 Dec: "1 tablet morning and 2 tablets evening" has two doses; the clock holds one dose per medicine, so
# such a label (also a taper: "2 tablets ... then 1 tablet") goes to the check list instead of getting one dose twice.
_DOSE_PAIR = re.compile(
    r"(\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?|[一二两三四五六七八九十]+|½)\s*"
    r"(tablets?|tabs?|capsules?|caps?|biji|kapsul|pil|粒|片|丸|颗|mls?\b|毫升|puffs?|sedutan)", re.I)
_PAIR_FAMILY = {"ml": "ml", "mls": "ml", "毫升": "ml", "puff": "puff", "puffs": "puff", "sedutan": "puff"}
# Larger numbers are box or bottle quantities copied by mistake ("15 biji", "100 ml"), not one dose.
_PAIR_MAX = {"count": 8, "ml": 30, "puff": 8}


def different_doses(text):
    """True when the words give two different amounts of the same kind (1 tablet ... 2 tablets)."""
    seen = {}
    for m in _DOSE_PAIR.finditer(text or ""):
        family = _PAIR_FAMILY.get(m.group(2).lower(), "count")
        for amount in numbers_in(m.group(0)):
            if 0 < amount <= _PAIR_MAX[family]:
                seen.setdefault(family, set()).add(amount)
    return any(len(amounts) > 1 for amounts in seen.values())


def _plain_numbers(text):
    return {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text or "")}


def normalize(raw, allow_confirmed=False):
    """Coerce a model answer into the schema. Returns (label, problems).

    allow_confirmed: only for labels sent back by the web page. The family may list fields in
    confirmed_fields after asking the pharmacist; the safety guards then trust those values.
    The model's own answer never gets this (its confirmed_fields are ignored).

    Values the schema doesn't allow become null and are reported in problems,
    so a bad answer is visible instead of silently passing through.
    """
    raw = raw or {}
    problems = []
    out = {}

    def enum(key, allowed):
        value = _to_text(raw.get(key))
        if value is not None and value not in allowed:
            problems.append(f"{key}: '{value}' is not one of {allowed}")
            return None
        return value

    name = _to_text(raw.get("drug_name"))
    out["drug_name"] = name.upper() if name else None
    out["strength"] = _to_text(raw.get("strength"))
    # Words a model may use for a form the list already covers (丸 pills are counted like tablets).
    form = _to_text(raw.get("form"))
    if form and form.lower() in FORM_ALIASES:
        raw = {**raw, "form": FORM_ALIASES[form.lower()]}
    out["form"] = enum("form", FORMS)
    out["dose_amount"] = _to_number(raw.get("dose_amount"))
    out["dose_unit"] = enum("dose_unit", DOSE_UNITS)
    out["times_per_day"] = _to_int(raw.get("times_per_day"))

    times = raw.get("printed_times") or []
    bad = [t for t in times if t not in SLOTS]
    if bad:
        problems.append(f"printed_times: unknown slots {bad}")
    out["printed_times"] = [s for s in SLOTS if s in times]

    out["meal"] = enum("meal", MEALS)
    out["as_needed"] = bool(raw.get("as_needed", False))
    out["traditional"] = bool(raw.get("traditional", False))
    out["max_times_per_day"] = _to_int(raw.get("max_times_per_day"))
    out["duration_days"] = _to_int(raw.get("duration_days"))
    out["quantity"] = _to_number(raw.get("quantity"))
    # Amounts and counts are positive: 0 or less is a misreading (and 0 times a day would break the clock).
    bad_numbers = []
    for key in ("dose_amount", "times_per_day", "max_times_per_day", "duration_days", "quantity"):
        if out[key] is not None and not (out[key] > 0 and out[key] < 10000):
            problems.append(f"{key}: {out[key]} is not a usable amount (removed)")
            out[key] = None
            bad_numbers.append(key)
    # More than 20 tablets or capsules at one time is a misreading (often the box quantity) or a hand-made request
    # (extreme test, 17 Dec: /plan put "50 tablets" on the clock). It goes to the check list like any unclear dose;
    # the fill-in form allows at most 20 too. Small Chinese pills (unit "pill") are left alone: some take more.
    if out["dose_amount"] is not None and out["dose_unit"] in ("tablet", "capsule") and out["dose_amount"] > MAX_SOLID_DOSE:
        problems.append(f"dose_amount: {out['dose_amount']} {out['dose_unit']}s at one time is not believable (removed)")
        out["dose_amount"] = None
        bad_numbers.append("dose_amount")

    date = _to_text(raw.get("dispensed_date"))
    if date is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        problems.append(f"dispensed_date: '{date}' is not YYYY-MM-DD")
        date = None
    out["dispensed_date"] = date

    # The day an undated medicine was first put on the clock, kept by the page so the course end and refill date do
    # not move each time the clock is opened. Only the page sends it; the model's answer never sets it.
    start = _to_text(raw.get("start_date")) if allow_confirmed else None
    out["start_date"] = start if start and re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) else None

    # The days of the week the family chose (0 = Monday ... 6 = Sunday) for a medicine taken only on some days
    # (a doctor's example: Mon, Wed, Fri). Only the page sends it; the model's answer never sets it.
    out["days"] = None
    if allow_confirmed and isinstance(raw.get("days"), list):
        chosen = sorted({d for d in raw["days"] if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6})
        out["days"] = chosen if 0 < len(chosen) < 7 else None

    out["indication"] = _to_text(raw.get("indication"))
    # Several labels in one photo (a live test, 16 Dec: 5 labels, only METFORMIN read, 4 dropped with no word): only one
    # was read, so the plan holds it and the family takes one photo per label. The count comes from a separate call
    # (reader.count_labels), not from record_label: a count field on the tool changed how a label was read (L15, 4 of 4
    # runs). Here it is only kept on the label's way back from the page. Missing or nonsense counts as one.
    count = _to_int(raw.get("labels_in_photo"))
    out["labels_in_photo"] = count if count is not None and 1 <= count <= 50 else 1
    out["warnings"] = [str(w).strip()[:MAX_TEXT] for w in (raw.get("warnings") or []) if str(w).strip()][:MAX_WARNINGS]
    # Codex T14, 17 Dec: no length limit let one hand-made label carry 320,000 characters into a model call.
    for key in ("drug_name", "strength", "indication"):
        if isinstance(out.get(key), str):
            out[key] = out[key][:MAX_TEXT]

    flags = list(raw.get("unclear_fields") or []) + [k for k in bad_numbers if k in ("dose_amount", "times_per_day")]
    confirmed = [f for f in FLAGGABLE if f in (raw.get("confirmed_fields") or [])] if allow_confirmed else []
    out["confirmed_fields"] = confirmed

    # Safety guard: if the copied evidence shows a covered character, that field is unreadable,
    # whatever value the model put in the field itself.
    evidence = raw.get("evidence") if isinstance(raw.get("evidence"), dict) else {}
    out["evidence"] = {k: str(evidence.get(k) or "")[:MAX_EVIDENCE] for k in EVIDENCE_KEYS}
    # Not every day (once a week, certain days, once a month): it stays that way once found; never on the daily clock.
    out["not_daily"] = bool(raw.get("not_daily"))
    if not out["not_daily"] and not_daily_words(" ".join(out["evidence"][k] for k in ("frequency_text", "dose_text", "times_text"))):
        out["not_daily"] = True
        problems.append("not_daily: the copied words say it is not taken every day")
    # Third guard: the food instruction must come from printed food words, like the dose and how often.
    if any(out["evidence"].values()) and "meal" not in confirmed:
        printed = " ".join(out["evidence"][k] for k in ("meal_text", "dose_text", "frequency_text"))
        said = _meal_from_words(printed)
        if said == "" and out["meal"] is not None:
            problems.append(f"meal: '{out['meal']}' but the copied words give no food instruction (removed)")
            out["meal"] = None
        elif said and out["meal"] != said:
            problems.append(f"meal: the copied words say {said}, not {out['meal']}")
            out["meal"] = said

    # Fourth guard: a time of day on the clock must come from printed time words. A slot the words don't give is
    # swapped for the one they do (ON read as bedtime -> evening) or dropped (then the usual times are used and noted).
    if any(out["evidence"].values()) and out["printed_times"] and "printed_times" not in confirmed:
        said = _slots_from_words(" ".join(out["evidence"][k] for k in ("times_text", "frequency_text", "dose_text", "meal_text")))
        unsupported = [s for s in out["printed_times"] if s not in said]
        if unsupported:
            missing = [s for s in SLOTS if s in said and s not in out["printed_times"]]
            kept = [s for s in out["printed_times"] if s in said]
            new = kept + missing if len(missing) == len(unsupported) else kept
            problems.append(f"printed_times: {unsupported} not in the copied words; now {[s for s in SLOTS if s in new]}")
            out["printed_times"] = [s for s in SLOTS if s in new]

    for text_key, field in EVIDENCE_FIELDS.items():
        if UNREADABLE_MARK in out["evidence"][text_key].lower():
            if field == "times_per_day" and out["as_needed"]:
                field = "max_times_per_day"
            if field in confirmed:
                continue
            if field not in flags:
                flags.append(field)
                problems.append(f"{field}: evidence shows it is unreadable")

    # Creams, ointments and gels for the skin: "apply thinly" has no number, and that is normal.
    topical = out["form"] == "cream" or out["dose_unit"] == "application"
    if topical:
        out["dose_unit"] = "application"
        if UNREADABLE_MARK not in out["evidence"]["dose_text"].lower() and "dose_amount" in flags:
            flags.remove("dose_amount")
        if out["dose_amount"] is not None and not _has_number(out["evidence"]["dose_text"]):
            out["dose_amount"] = None  # no number printed, none needed

    # A count with no unit given: "Ambil 2 biji" for a tablet is 2 tablets (the label's own word says so).
    if (out["dose_unit"] is None and out["dose_amount"] is not None and out["form"] in ("tablet", "capsule")
            and "dose_unit" not in flags and _UNIT_WORDS["count"].search(out["evidence"]["dose_text"].lower())):
        out["dose_unit"] = out["form"]

    # Pills are counted, liquids are measured. A dose unit that contradicts the label's own words
    # (or the kind of medicine) is not guessed between: the dose goes back to the family.
    conflict = _unit_conflict(out)
    if conflict and out["dose_amount"] is not None and "dose_amount" not in confirmed:
        problems.append(f"dose_unit: {conflict}")
        out["dose_unit"] = None
        if "dose_amount" not in flags:
            flags.append("dose_amount")

    # A strength is an amount with a unit (500mg, 5mg/5ml, 0.5%, 10克). A bare number such as "2000000" is more likely a
    # registration or batch number than a strength: it is not shown on the clock; the family checks with the pharmacist.
    if (out["strength"] and "strength" not in confirmed and "strength" not in flags
            and not _STRENGTH_UNIT.search(out["strength"].lower())):
        problems.append(f"strength: '{out['strength']}' has no unit (not trusted)")
        flags.append("strength")

    # A smudge on the medicine line with no strength read: the smudge may cover the strength.
    if (UNREADABLE_MARK in out["evidence"]["name_text"].lower() and out["strength"] is None
            and "strength" not in confirmed and "strength" not in flags):
        flags.append("strength")
        problems.append("strength: the medicine line has a smudge and no strength was read")

    # Second guard: a number on the clock must be backed by the copied words. It runs whenever the reading copied any
    # words at all: a dose or how-often with no copied words behind it is a guess. (Readings with no copied words at all
    # are checked against the separate transcription in reader.double_check.)
    if any(out["evidence"].values()):
        if (out["dose_amount"] is not None and "dose_amount" not in confirmed
                and not _has_number(out["evidence"]["dose_text"])):
            flags.append("dose_amount")
            problems.append("dose_amount: no number in the copied dose text")
        if (not out["as_needed"] and out["times_per_day"] is not None and "times_per_day" not in confirmed
                and not _frequency_supported(out["evidence"]["frequency_text"])):
            flags.append("times_per_day")
            problems.append("times_per_day: the copied text does not say how often")
        # The value must be the one the words give: "1 biji" is not 2 tablets, "2 kali sehari" is not 4 times.
        amounts = numbers_in(out["evidence"]["dose_text"])
        if (out["dose_amount"] is not None and "dose_amount" not in confirmed and not topical and amounts
                and not any(abs(out["dose_amount"] - a) < 1e-6 for a in amounts)):
            flags.append("dose_amount")
            problems.append(f"dose_amount: the copied text says {sorted(amounts)}, not {out['dose_amount']}")
        words = " ".join(out["evidence"][k] for k in ("dose_text", "frequency_text", "times_text"))
        if out["dose_amount"] is not None and "dose_amount" not in confirmed and different_doses(words):
            flags.append("dose_amount")
            problems.append("dose_amount: the copied text gives different doses at different times")
        # Codex T02: a when-needed maximum must be a number the words give ("up to 3 times" is not 30).
        given = numbers_in(words + " " + " ".join(out["warnings"])) | {stated_times(out["evidence"]["frequency_text"])}
        if (out["max_times_per_day"] is not None and "max_times_per_day" not in confirmed
                and not any(n is not None and abs(out["max_times_per_day"] - n) < 1e-6 for n in given)):
            problems.append(f"max_times_per_day: {out['max_times_per_day']} is not in the copied words (removed)")
            out["max_times_per_day"] = None
        # Codex T05: the strength shown must be the one copied (500mg on the label is not 850mg).
        strength_words = out["evidence"]["strength_text"] + " " + out["evidence"]["name_text"]
        if (out["strength"] and "strength" not in confirmed and "strength" not in flags and strength_words.strip()
                and not _plain_numbers(out["strength"]) <= _plain_numbers(strength_words)):
            flags.append("strength")
            problems.append(f"strength: '{out['strength']}' is not what the copied words say")
        # "Every 8 hours" does not fit morning/noon/evening/bedtime: the gaps would be wrong. Such a medicine stays off the
        # clock, also with printed times or a family answer; the family follows the pharmacist's times (the review says so).
        if (not out["as_needed"] and out["times_per_day"] is not None and "times_per_day" not in flags
                and _EVERY_N_HOURS.search(out["evidence"]["frequency_text"].lower())):
            flags.append("times_per_day")
            problems.append("times_per_day: the label gives hours between doses; the pharmacist gives the clock times")
        said_times = stated_times(out["evidence"]["frequency_text"])
        if (not out["as_needed"] and out["times_per_day"] is not None and "times_per_day" not in confirmed
                and said_times is not None and said_times != out["times_per_day"]):
            flags.append("times_per_day")
            problems.append(f"times_per_day: the copied text says {said_times}, not {out['times_per_day']}")

    out["unclear_fields"] = [f for f in FLAGGABLE if f in flags]
    for field in out["unclear_fields"]:
        empty = [] if field == "printed_times" else None
        if out[field] != empty:
            # Safety guard: the model said it could not read this field, so any value it
            # still gave is a guess. Drop it; the family confirms it with the pharmacist.
            problems.append(f"{field}: listed as unclear but has a value (value removed)")
            out[field] = empty

    return out, problems
