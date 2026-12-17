"""Read one pharmacy label photo with a vision model on Amazon Bedrock.

Uses the Converse API with a forced tool call, so the model must answer in the
schema in schema.py instead of free text.
"""

import difflib
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import guard
from .formulary import check as formulary_check
from .prompts import (COUNT_SYSTEM, COUNT_USER, READ_LABEL_SYSTEM, READ_LABEL_USER, READ_LABEL_USER_WITH_BOX,
                      TRANSCRIBE_SYSTEM, TRANSCRIBE_USER)
from .schema import FLAGGABLE, LABEL_SCHEMA, NOT_DAILY_PHRASE, UNREADABLE_MARK, normalize

TOOL_NAME = "record_label"
# Quoted words -> the field that is unreadable when those words are not really on the photo.
VERIFY_STRICT = {"name_text": "drug_name", "strength_text": "strength", "dose_text": "dose_amount",
                 "frequency_text": "times_per_day"}
VERIFY_SOFT = {"meal_text": "meal", "times_text": "printed_times"}  # dropped, not flagged: the clock still works
# A reading the guardrail stopped: nothing from it reaches the clock; the family retakes the photo or asks the pharmacist.
BLOCKED_FIELDS = ["drug_name", "dose_amount", "times_per_day"]

# Every Bedrock call fails fast enough for the page to say "try again" (infra/template.yaml: Lambda Timeout 25 s,
# API Gateway stops at 29 s). A label usually takes 3-4 s (docs/model-comparison.md); the slowest test run took 11 s.
#   - 3 s to connect, 10 s for the answer.
#   - Up to 3 tries in standard mode: busy/throttled, 5xx and dropped or slow connections are tried again,
#     waiting at most 1 s, then 2 s. Quick failures get all 3 tries in a few seconds.
#   - A call that hangs gets one fresh try: 10 + 1 + 10 = 21 s, inside the 25 s. The reading and the double-check
#     run at the same time, so their waits do not add up.
BEDROCK_TIMEOUTS = {"connect_timeout": 3, "read_timeout": 10,
                    "retries": {"mode": "standard", "total_max_attempts": 3}}


def make_client(region=None):
    import boto3  # imported here so the rest of the project runs without boto3
    from botocore.config import Config

    return boto3.client("bedrock-runtime", region_name=region or os.environ.get("AWS_REGION"),
                        config=Config(**BEDROCK_TIMEOUTS))


def read_label(image_bytes, image_format="png", model_id=None, client=None, guardrail=None, extra_images=None):
    """Return {"label": ..., "problems": [...], "seconds": ..., "usage": ...}.

    usage adds up BOTH model calls (the reading and the second, separate transcription), so the cost per label is
    counted in full: {"inputTokens", "outputTokens", "totalTokens", "calls", "read": {...}, "check": {...}}.

    image_format is png, jpeg, gif or webp.
    extra_images: optional [(bytes, format)], e.g. a photo of the box that shows the strength.
    guardrail is an optional {"guardrailIdentifier": ..., "guardrailVersion": ...}, used on BOTH calls. If it stops
    either call (stopReason guardrail_intervened), the whole label comes back unread ("blocked": True): never half a
    reading on the clock.
    """
    model_id = model_id or os.environ["MODEL_ID"]
    client = client or make_client()
    request = {
        "modelId": model_id,
        "system": [{"text": READ_LABEL_SYSTEM}],
        "messages": [{
            "role": "user",
            "content": [
                {"image": {"format": image_format, "source": {"bytes": image_bytes}}},
                *[{"image": {"format": fmt, "source": {"bytes": data}}} for data, fmt in (extra_images or [])],
                {"text": READ_LABEL_USER_WITH_BOX if extra_images else READ_LABEL_USER},
            ],
        }],
        "toolConfig": {
            "tools": [{"toolSpec": {
                "name": TOOL_NAME,
                "description": "Record what is printed on one pharmacy label.",
                "inputSchema": {"json": LABEL_SCHEMA},
            }}],
            "toolChoice": {"tool": {"name": TOOL_NAME}},
        },
        "inferenceConfig": {"maxTokens": 1500, "temperature": 0},
    }
    if guardrail:
        request["guardrailConfig"] = guard.config(guardrail)

    started = time.perf_counter()
    check = os.environ.get("VERIFY_EVIDENCE", "on") != "off"
    images = [(image_bytes, image_format), *(extra_images or [])]
    with ThreadPoolExecutor(max_workers=2) as pool:
        # The second look and the count run at the same time as the reading, so they add no waiting. The count sees
        # the first photo only: a second photo is the box of the same medicine.
        transcript = pool.submit(transcribe, images, model_id, client, guardrail) if check else None
        counted = pool.submit(count_labels, images[0], model_id, client, guardrail)
        response = client.converse(**request)
        seconds = time.perf_counter() - started
        read_guard = guard.metrics(response)

        if response.get("stopReason") == guard.INTERVENED:
            check_usage, check_guard = _finish_quietly(transcript)
            _, count_usage, count_guard = _count_result(counted)
            return blocked_reading("reading", started, response.get("usage") or {}, check_usage,
                                   guard.add(guard.add(read_guard, check_guard), count_guard), count_usage)
        for block in response["output"]["message"]["content"]:
            if "toolUse" in block and block["toolUse"]["name"] == TOOL_NAME:
                label, problems = normalize(block["toolUse"]["input"])
                label["formulary"] = formulary_check(label, problems)  # second check against the MOH list; never fills in
                check_usage, check_guard = {}, {}
                if transcript is not None:
                    try:
                        text, check_usage, check_guard = transcript.result(timeout=20)
                    except guard.Blocked as error:   # the text on the photo tripped the filter: drop the whole reading
                        _, count_usage, count_guard = _count_result(counted)
                        return blocked_reading("double-check", started, response.get("usage") or {}, error.usage,
                                               guard.add(guard.add(read_guard, error.guardrail), count_guard), count_usage)
                    except Exception as error:  # fail closed in double_check
                        problems.append(f"double-check failed: {type(error).__name__}")
                        text = None
                    double_check(label, problems, text, demo=getattr(client, "demo_reader", False))
                    check_date(label, problems, text)
                count, count_usage, count_guard = _count_result(counted, problems)
                label["labels_in_photo"] = count
                if count > 1:
                    problems.append(f"labels_in_photo: {count} medicines in the photo, only one read (held)")
                seconds = time.perf_counter() - started
                usage = total_usage(response.get("usage") or {}, check_usage, count_usage)
                if guardrail:
                    usage["guardrail"] = guard.add(guard.add(read_guard, check_guard), count_guard)
                return {"label": label, "problems": problems, "seconds": seconds, "usage": usage}
    raise RuntimeError(f"Model did not call {TOOL_NAME}; stopReason={response.get('stopReason')}")


def _finish_quietly(transcript):
    """The transcription's usage after the reading was blocked (its text is not used)."""
    if transcript is None:
        return {}, {}
    try:
        _, usage, guardrail = transcript.result(timeout=20)
        return usage, guardrail
    except guard.Blocked as error:
        return error.usage, error.guardrail
    except Exception:
        return {}, {}


def blocked_reading(where, started, read_usage, check_usage, guardrail_metrics, count_usage=None):
    """The guardrail stopped the reading or its double-check: the label comes back with nothing read (name, dose and
    how often unclear), so it never goes on the clock and the page asks to retake the photo or ask the pharmacist."""
    label, _ = normalize({"unclear_fields": BLOCKED_FIELDS})
    problems = [f"guardrail: the content filter stopped the {where}; retake the photo or ask the pharmacist"]
    label["formulary"] = formulary_check(label, problems)
    usage = total_usage(read_usage, check_usage, count_usage)
    usage["guardrail"] = guardrail_metrics
    return {"label": label, "problems": problems, "seconds": time.perf_counter() - started, "usage": usage,
            "blocked": True}


def _mark_unclear(label, field, problems, why):
    if field == "times_per_day" and label.get("as_needed"):
        field = "max_times_per_day"
    if field in label.get("confirmed_fields", []):
        return
    label[field] = None
    if field not in label["unclear_fields"]:
        label["unclear_fields"] = [f for f in FLAGGABLE if f in {*label["unclear_fields"], field}]
    problems.append(f"{field}: {why}")


def total_usage(read, check, count=None):
    """Tokens of the reading, the transcription and the count together (the 4 Dec cost table counted the reading only)."""
    count = count or {}
    out = {key: int(read.get(key) or 0) + int(check.get(key) or 0) + int(count.get(key) or 0)
           for key in ("inputTokens", "outputTokens")}
    out["totalTokens"] = out["inputTokens"] + out["outputTokens"]
    out["calls"] = 1 + (1 if check else 0) + (1 if count else 0)
    out["read"] = dict(read)
    out["check"] = dict(check)
    out["count"] = dict(count)
    return out


def count_labels(image, model_id, client, guardrail=None):
    """How many medicines the photo shows (a separate, short call). Returns (count or None, usage, guardrail metrics).
    None when the answer is not a plain number or the guardrail stopped it; the caller then counts one."""
    data, fmt = image
    request = {
        "modelId": model_id,
        "system": [{"text": COUNT_SYSTEM}],
        "messages": [{"role": "user", "content": [
            {"image": {"format": fmt, "source": {"bytes": data}}},
            {"text": COUNT_USER},
        ]}],
        "inferenceConfig": {"maxTokens": 10, "temperature": 0},
    }
    if guardrail:
        request["guardrailConfig"] = guard.config(guardrail)
    response = client.converse(**request)
    usage, metrics = response.get("usage") or {}, guard.metrics(response)
    if response.get("stopReason") == guard.INTERVENED:
        return None, usage, metrics
    text = "".join(b.get("text", "") for b in response["output"]["message"]["content"]).strip()
    match = re.match(r"(\d{1,2})\b", text) if len(text) <= 20 else None
    return (int(match.group(1)) if match else None), usage, metrics


def _count_result(counted, problems=None):
    """(count, usage, guardrail metrics) of the count call. If it failed, one medicine is assumed, as before the count
    existed: the reading itself is unchanged and still double-checked."""
    try:
        count, usage, metrics = counted.result(timeout=20)
    except Exception as error:
        if problems is not None:
            problems.append(f"labels_in_photo: count failed ({type(error).__name__}), one assumed")
        return 1, {}, {}
    return (count if count and 1 <= count <= 50 else 1), usage, metrics


def transcribe(images, model_id, client, guardrail=None):
    """Everything readable on the photo(s), written out by the model without seeing the first reading.
    Returns (text, usage, guardrail metrics). This plain-text answer is what the guardrail's content filters really see
    of the photo; if they stop it, guard.Blocked is raised."""
    request = {
        "modelId": model_id,
        "system": [{"text": TRANSCRIBE_SYSTEM}],
        "messages": [{"role": "user", "content": [
            *[{"image": {"format": fmt, "source": {"bytes": data}}} for data, fmt in images],
            {"text": TRANSCRIBE_USER},
        ]}],
        "inferenceConfig": {"maxTokens": 1500, "temperature": 0},
    }
    if guardrail:
        request["guardrailConfig"] = guard.config(guardrail)
    response = client.converse(**request)
    metrics = guard.metrics(response)
    if response.get("stopReason") == guard.INTERVENED:
        raise guard.Blocked("double-check", response.get("usage") or {}, metrics)
    return ("".join(b.get("text", "") for b in response["output"]["message"]["content"]),
            response.get("usage") or {}, metrics)


_DIGITS = {"零": "0", "〇": "0", "一": "1", "二": "2", "两": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7",
           "八": "8", "九": "9", "十": "10"}


_FRACTION = "ǀ"   # stands for the slash in 1/2: kept, so half a tablet never matches 12
_DECIMAL = "ǁ"    # stands for the point in 1.5: kept, so 1.5 ml never matches 15 ml
_GAP = "ǂ"        # a space or mark between two numbers ("T01 六味" -> t01ǂ6味), so they never join into one


def _plain(text):
    """Lower case, Chinese numerals as digits, no spaces or punctuation: '每次 一 丸。' -> '每次1丸'.
    Fractions and decimals keep a mark between their digits: 'Ambil 1/2 biji' -> 'ambil1ǀ2biji', '1.5' -> '1ǁ5'."""
    text = str(text).lower().replace("½", "1/2").replace("¼", "1/4").replace("¾", "3/4")
    text = "".join(_DIGITS.get(ch, ch) for ch in text)
    text = re.sub(r"(\d)\s*/\s*(?=\d)", r"\1" + _FRACTION, text)
    text = re.sub(r"(\d)[.,](?=\d)", r"\1" + _DECIMAL, text)
    text = re.sub(r"(\d)[\W_]+(?=\d)", r"\1" + _GAP, text)
    return re.sub(r"[\W_]+", "", text)


def _cuts_number(page, start, end):
    """True when page[start:end] begins or ends in the middle of a number (the 5 of 25)."""
    return ((start > 0 and page[start - 1].isdigit() and page[start:start + 1].isdigit())
            or (end < len(page) and page[end].isdigit() and page[end - 1:end].isdigit()))


def _part_found(piece, page):
    """One normalised piece is on the page: exactly, or nearly (letters only) in a stretch with the same numbers."""
    lead = r"(?<!\d)" if piece[0].isdigit() else ""
    tail = r"(?!\d)" if piece[-1].isdigit() else ""
    if re.search(lead + re.escape(piece) + tail, page):
        return True
    numbers, size = re.findall(r"\d+", piece), len(piece)
    best = max((difflib.SequenceMatcher(None, piece, page[i:i + size]).ratio()
                for i in range(0, max(1, len(page) - size + 1))
                if re.findall(r"\d+", page[i:i + size]) == numbers and not _cuts_number(page, i, i + size)),
               default=0)
    return best >= 0.85


# The transcription may describe a pen mark on printed words: "Ambil [circled 1] biji" still prints "Ambil 1 biji".
# Crossed-out and handwritten words are not included: they are not the printed instruction.
_PEN_MARK = re.compile(r"\[\s*(?:circled|underlined|highlighted|boxed|ticked|marked)\s*:?\s*([^\]]*)\]", re.IGNORECASE)


def found_in(quote, transcript):
    """True when the quote is backed by the transcription. A quote may join lines or add the model's own translation
    ('(pagi & malam) / (morning & evening)', 'Makan 1 biji, Take 1 tablet'), so it is split into pieces at slashes,
    commas and line breaks: at least one piece must be on the page, and every number in the quote must be in the
    pieces that are. A quote with no piece on the page (made up from small or blurred print) never passes."""
    page = _plain(_PEN_MARK.sub(r"\1", str(transcript)))
    pieces = [_plain(p) for p in re.split(r"(?<!\d)[/,]|[/,](?!\d)|[|\n，;；、()（）]", quote)]
    pieces = [p for p in pieces if len(p) >= 2]
    if not pieces:
        return True
    found = [p for p in pieces if _part_found(p, page)]
    if not found:
        return False
    numbers = set(re.findall(r"\d+", " ".join(pieces)))
    return numbers <= set(re.findall(r"\d+", " ".join(found)))


_MONTH_WORDS = {"jan": 1, "feb": 2, "mac": 3, "mar": 3, "apr": 4, "mei": 5, "may": 5, "jun": 6, "jul": 7, "ogo": 8,
                "aug": 8, "sep": 9, "okt": 10, "oct": 10, "nov": 11, "dis": 12, "dec": 12}


def _full_year(text):
    year = int(text)
    return year + 2000 if year < 100 else year


_DATE = r"(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})"


def dates_in(transcript, short_years=False):
    """Every date written on the photo as (year, month, day): 02/12/26, 2/12/2026, 02-12-2026, 2026-12-02,
    2026年12月2日, 2 Dis 2026. Malaysian labels write the day first. short_years: only dates written with a
    two-digit year (02/12/26)."""
    text = str(transcript).lower()
    found = set()
    for day, month, year in re.findall(r"(?<!\d)" + _DATE + r"(?!\d)", text):
        if not short_years or len(year) == 2:
            found.add((_full_year(year), int(month), int(day)))
    if not short_years:
        for year, month, day in re.findall(r"(?<!\d)(\d{4})\s*[/.\-年]\s*(\d{1,2})\s*[/.\-月]\s*(\d{1,2})(?!\d)", text):
            found.add((int(year), int(month), int(day)))
        for day, word, year in re.findall(r"(?<!\d)(\d{1,2})\s*([a-z]{3})[a-z]*\.?\s*,?\s*(\d{4}|\d{2})(?!\d)", text):
            if word in _MONTH_WORDS:
                found.add((_full_year(year), _MONTH_WORDS[word], int(day)))
    return {d for d in found if 1 <= d[1] <= 12 and 1 <= d[2] <= 31}


def date_ranges(transcript):
    """Printed date ranges, end -> start: '02/12/26-13/01/27 [42 hari]' gives {(2027, 1, 13): (2026, 12, 2)}."""
    ranges = {}
    for d1, m1, y1, d2, m2, y2 in re.findall(r"(?<!\d)" + _DATE + r"\s*[-–~至到]\s*" + _DATE + r"(?!\d)",
                                             str(transcript).lower()):
        ranges[(_full_year(y2), int(m2), int(d2))] = (_full_year(y1), int(m1), int(d1))
    return ranges


def check_date(label, problems, transcript):
    """The date must be printed on the photo. Models tend to write a year as their own "this year" (2026 as 2025, even
    in the transcription), and a wrong date makes a refill look due today or a course look finished, which takes a
    medicine off the clock. So: the printed year is used; when the photo's years disagree, the two-digit one
    (02/12/26) wins, because it is copied, not recognised; the end of a printed range becomes its start (the day the
    medicine was given); a date that is not on the photo is removed (the clock then counts from today)."""
    date = label.get("dispensed_date")
    if not date or not transcript or "dispensed_date" in label.get("confirmed_fields", []):
        return
    try:
        year, month, day = (int(part) for part in date.split("-"))
    except ValueError:
        return
    ranges = date_ranges(transcript)
    if (year, month, day) in ranges:
        year, month, day = ranges[(year, month, day)]
    years = {y for (y, m, d) in dates_in(transcript) if (m, d) == (month, day)}
    if len(years) > 1:
        years = {y for (y, m, d) in dates_in(transcript, short_years=True) if (m, d) == (month, day)}
    if len(years) == 1:
        fixed = f"{years.pop():04d}-{month:02d}-{day:02d}"
        if fixed != date:
            label["dispensed_date"] = fixed
            problems.append(f"dispensed_date: the photo says {fixed}, not {date}")
        return
    label["dispensed_date"] = None
    problems.append(f"dispensed_date: '{date}' was not found on the photo, or its year is unclear (removed)")


def double_check(label, problems, transcript, demo=False):
    """Every quoted piece of evidence must be in a separate transcription of the photo. Words that are not there
    make their field unreadable (the family asks the pharmacist). If there is no transcription, the dose and how
    often are treated as unreadable too: the clock never trusts an unchecked reading."""
    evidence = label.get("evidence") or {}
    # The whole photo is checked for "once a week" and the like, in case the reading left those words out.
    if transcript and not label.get("not_daily") and NOT_DAILY_PHRASE.search(transcript.lower()):
        label["not_daily"] = True
        problems.append("not_daily: the photo says it is not taken every day")
    quotes = {k: v for k, v in evidence.items()
              if k in {**VERIFY_STRICT, **VERIFY_SOFT} and v.strip() and UNREADABLE_MARK not in v.lower()}
    if not quotes:
        # Nothing copied backs the dose or how often, so they are guesses: the family asks the pharmacist. Only the local
        # stand-in reader (dev/fake_bedrock.py, demo=True), whose sample readings carry no copied words, is left alone.
        if not demo:
            for field in ("dose_amount", "times_per_day"):
                value = label.get("max_times_per_day" if field == "times_per_day" and label.get("as_needed") else field)
                if value is not None:
                    _mark_unclear(label, field, problems, "no copied words on the photo back it up")
        return
    if transcript is None:
        for field in ("dose_amount", "times_per_day"):
            _mark_unclear(label, field, problems, "could not be double-checked on the photo")
        return
    for key, text in quotes.items():
        if found_in(text, transcript):
            continue
        if key in VERIFY_STRICT:
            _mark_unclear(label, VERIFY_STRICT[key], problems, f"'{text}' was not found on the photo")
        elif key == "meal_text":
            if label.get("meal") is not None:
                label["meal"] = None
                problems.append(f"meal: '{text}' was not found on the photo (removed)")
            evidence["meal_text"] = ""   # so the next check of this label can't bring the food instruction back
        elif key == "times_text":
            if label.get("printed_times"):
                label["printed_times"] = []
                problems.append(f"printed_times: '{text}' was not found on the photo (removed)")
            evidence["times_text"] = ""
