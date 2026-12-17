"""Turn read labels into a daily medicine clock with fixed rules.

No AI here: the same labels always give the same plan. The output uses codes
(slot names, note codes), and the web page shows them in the chosen clock language.
"""

from datetime import date, timedelta
import math

SLOT_TIMES = {"morning": "08:00", "noon": "13:00", "evening": "19:00", "bedtime": "22:00"}
SLOTS = list(SLOT_TIMES)
DEFAULT_SLOTS = {
    1: ["morning"],
    2: ["morning", "evening"],
    3: ["morning", "noon", "evening"],
    4: ["morning", "noon", "evening", "bedtime"],
}
COLOURS = ["red", "blue", "green", "orange", "purple"]
REFILL_DAYS_BEFORE = 7
WEEK_DAYS = 7

# If any of these is unreadable, the medicine is not put on the clock.
MUST_BE_CLEAR = ("drug_name", "strength", "dose_amount", "times_per_day")
# Usually taken once a week; taken every day by mistake it can kill. Never put on the daily clock without the
# pharmacist: when the label says once a week it goes in the "not every day" box, otherwise the family asks first.
OFTEN_WEEKLY = ("METHOTREXATE",)


def _parse_date(text):
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _medicine(number, label, today):
    unclear = set(label.get("unclear_fields") or [])
    as_needed = bool(label.get("as_needed"))
    not_daily = bool(label.get("not_daily"))
    dose = label.get("dose_amount")
    per_day = label.get("times_per_day")
    printed = [s for s in SLOTS if s in (label.get("printed_times") or [])]
    notes = [f"unclear:{f}" for f in label.get("unclear_fields") or []]
    # Days of the week chosen by the family (0 = Monday): the medicine is on the clock on those days only.
    days = sorted(set(label.get("days") or [])) or None
    if as_needed or (days and len(days) == WEEK_DAYS):
        days = None

    med = {
        "number": number,
        "colour": COLOURS[(number - 1) % len(COLOURS)],
        "name": label.get("drug_name"),
        "strength": label.get("strength"),
        "form": label.get("form"),
        "dose_amount": dose,
        "dose_unit": label.get("dose_unit"),
        "meal": label.get("meal"),
        "as_needed": as_needed,
        "not_daily": not_daily,
        "frequency_text": (label.get("evidence") or {}).get("frequency_text") or "",
        "traditional": bool(label.get("traditional")),
        "max_times_per_day": label.get("max_times_per_day"),
        "days": days,
        "slots": [],
        "notes": notes,
        "start": None,
        "course_end": None,
        "run_out": None,
        "refill_by": None,
    }

    topical = med["form"] == "cream" or med["dose_unit"] == "application"
    # Nothing copied for how much or how often: the photo has no directions at all (often the front of a box, e.g. a
    # cold medicine from the shop). Say so, so the family photographs the back of the box or the pharmacy label.
    evidence = label.get("evidence") or {}
    copied_something = any(str(v or "").strip() for v in evidence.values())   # a real reading, not an empty one
    if (copied_something and not as_needed and not topical and (dose is None or per_day is None)
            and not str(evidence.get("dose_text") or "").strip() and not str(evidence.get("frequency_text") or "").strip()):
        notes.append("no_directions")
    needs_check = any(f in unclear for f in MUST_BE_CLEAR) or not med["name"]
    # Several labels in one photo: only one was read and the others would be missing from the clock without a word.
    # Never on the clock; the family takes one photo of each label.
    if (label.get("labels_in_photo") or 1) > 1:
        needs_check = True
        notes.append("several_labels")
    if not needs_check and dose is None and not topical:
        needs_check = True
        notes.append("missing:dose_amount")
    # No unit at all (unreadable or not given): "1" of what? The family asks first.
    if not needs_check and not topical and dose is not None and not med["dose_unit"]:
        needs_check = True
        notes.append("missing:dose_unit")
    # A unit the app has no word for (帖, 钱, 瓶...): showing "1 dose" could mislead, so the family asks first.
    if not needs_check and not topical and dose is not None and med["dose_unit"] == "other":
        needs_check = True
        notes.append("unknown_unit")
    if not needs_check and not not_daily and not days and any(w in (med["name"] or "") for w in OFTEN_WEEKLY):
        needs_check = True
        notes.append("often_weekly")
    # Only when needed, but the most times a day can't be read: no limit is shown without the pharmacist.
    if not needs_check and as_needed and "max_times_per_day" in unclear:
        needs_check = True
    if not needs_check and not as_needed and (not not_daily or days):
        if per_day is None and not_daily:
            per_day = 1   # "once a week" and the family chose the day: one time on each chosen day
        if per_day is None:
            needs_check = True
            notes.append("missing:times_per_day")
        elif per_day > 4:
            needs_check = True
            notes.append("too_many_times")
        elif printed and len(printed) != per_day:
            # "2 kali sehari" but only "pagi" printed: putting it on once could miss a dose, so the family asks.
            needs_check = True
            notes.append("times_mismatch")

    start = _parse_date(label.get("dispensed_date")) or _parse_date(label.get("start_date")) or today
    if start > today:  # a label can't be given out in the future: the date was misread
        start = today
    med["start"] = start.isoformat()
    if label.get("duration_days"):
        med["course_end"] = (start + timedelta(days=label["duration_days"] - 1)).isoformat()
        notes.append(f"course:{label['duration_days']}")

    if needs_check:
        med["status"] = "check"
        return med

    if not_daily and not days:
        notes.append("not_daily")
        med["status"] = "not_daily"
        return med

    if as_needed:
        med["status"] = "as_needed"
        return med

    med["status"] = "scheduled"
    if days:
        notes.append("days")
    if printed:
        med["slots"] = printed
    else:
        med["slots"] = DEFAULT_SLOTS[per_day]
        notes.append("default_times")

    quantity = label.get("quantity")
    # Less than one day's dose means the quantity is counted another way (1 bottle, 1 inhaler): no refill date.
    if quantity and dose and not med["course_end"] and quantity >= dose * per_day:
        per_week = len(days) if days else WEEK_DAYS   # only on some days: the box lasts longer
        supply_days = math.floor(quantity / (dose * per_day * per_week / WEEK_DAYS) + 1e-9)
        run_out = start + timedelta(days=supply_days)
        med["run_out"] = run_out.isoformat()
        med["refill_by"] = (run_out - timedelta(days=REFILL_DAYS_BEFORE)).isoformat()
    return med


def build_plan(labels, today=None):
    """labels: list of normalized labels (see schema.py), in photo order."""
    today = today or date.today()
    medicines = [_medicine(i + 1, label, today) for i, label in enumerate(labels)]

    # The label's dates have ended. "[60 hari]" on a clinic label is often the supply until the next refill, not a
    # course that stops, so the medicine is neither left on the clock nor dropped silently: the family checks
    # (finished course, or the new label from the refill).
    for med in medicines:
        if med["course_end"] and today.isoformat() > med["course_end"] and med["status"] in ("scheduled", "as_needed"):
            med["status"] = "check"
            med["slots"] = []
            med["notes"].append("course_done")

    clock = {slot: [] for slot in SLOTS}
    for med in medicines:
        for slot in med["slots"]:
            clock[slot].append(med["number"])

    week = []
    for offset in range(WEEK_DAYS):
        day = today + timedelta(days=offset)
        slots = {}
        for slot in SLOTS:
            numbers = []
            for med in medicines:
                if slot not in med["slots"]:
                    continue
                if med["course_end"] and day.isoformat() > med["course_end"]:
                    continue
                if day.isoformat() < med["start"]:
                    continue
                if med["days"] and day.weekday() not in med["days"]:
                    continue
                numbers.append(med["number"])
            slots[slot] = numbers
        week.append({"date": day.isoformat(), "weekday": day.weekday(), "slots": slots})

    return {
        "today": today.isoformat(),
        "slot_times": SLOT_TIMES,
        "medicines": medicines,
        "clock": clock,
        "as_needed": [m["number"] for m in medicines if m["status"] == "as_needed"],
        "not_daily": [m["number"] for m in medicines if m["status"] == "not_daily"],
        "check": [m["number"] for m in medicines if m["status"] == "check"],
        "week": week,
    }
