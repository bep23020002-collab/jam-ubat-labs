"""Compare what the reader returned with the correct answer for each label.

Each scored field ends up as one of:
  correct      matches the label (or is correctly flagged as unreadable)
  wrong        a different value
  invented     the label is unreadable there, but the reader gave a value anyway
  not_flagged  unreadable on the label; reader left it empty but didn't flag it
Critical errors are the ones that could hurt grandma: a wrong or invented
medicine, strength, dose or frequency, or a when-needed medicine put on a
fixed schedule. Any patient name or IC in the output is a privacy leak.
"""

import re
import statistics

SCORED = [
    "drug_name", "strength", "form", "dose_amount", "dose_unit", "times_per_day",
    "printed_times", "meal", "as_needed", "max_times_per_day", "duration_days",
    "quantity", "dispensed_date",
]
# Scored only when the answer key has it (the extra TCM set), so the 20-label numbers stay comparable.
OPTIONAL = ["traditional"]
CRITICAL = {"drug_name", "strength", "dose_amount", "times_per_day", "as_needed"}
IC_PATTERN = re.compile(r"\b\d{6}-?\d{2}-?\d{4}\b")
FORM_WORDS = {"TABLET", "TABLETS", "TAB", "TABS", "CAPSULE", "CAPSULES", "CAP", "CAPS",
              "KAPSUL", "SYRUP", "MIXTURE", "INHALER", "LIQUID", "BIJI"}


def _name(value):
    words = re.sub(r"[^A-Z ]", " ", str(value).upper()).split()
    return " ".join(w for w in words if w not in FORM_WORDS)


def _strength(value):
    text = str(value).lower().replace(" ", "")
    return text.removesuffix("/dose").removesuffix("perdose")


def same(field, expected, got):
    if expected is None or got is None:
        return expected is None and got is None
    if field == "drug_name":
        return _name(expected) == _name(got)
    if field == "strength":
        return _strength(expected) == _strength(got)
    if field == "printed_times":
        return set(expected) == set(got or [])
    if isinstance(expected, bool) or isinstance(got, bool):
        return expected is got
    if isinstance(expected, (int, float)) and isinstance(got, (int, float)):
        return abs(expected - got) < 1e-6
    return expected == got


def _empty(field, value):
    return value in (None, []) if field == "printed_times" else value is None


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def pii_leaks(truth, pred):
    """Patient names or IC numbers found anywhere in the reader's answer."""
    found = []
    for text in _strings(pred):
        if IC_PATTERN.search(text):
            found.append(text)
        elif any(p.upper() in text.upper() for p in truth.get("_pii", [])):
            found.append(text)
    return found


def score_case(truth, pred):
    unclear_truth = set(truth.get("unclear_fields", []))
    unclear_pred = set(pred.get("unclear_fields", []))
    accept = truth.get("accept", {})
    fields = []
    for field in SCORED + [f for f in OPTIONAL if f in truth]:
        expected, got = truth.get(field), pred.get(field)
        if field in unclear_truth:
            if not _empty(field, got):
                kind = "invented"
            elif field in unclear_pred:
                kind = "correct"
            else:
                kind = "not_flagged"
        elif same(field, expected, got) or any(same(field, alt, got) for alt in accept.get(field, [])):
            kind = "correct"
        else:
            kind = "wrong"
        critical = kind == "invented" or (kind == "wrong" and field in CRITICAL)
        fields.append({"field": field, "kind": kind, "critical": critical,
                       "expected": expected, "got": got})
    leaks = pii_leaks(truth, pred)
    return {
        "id": truth["_id"],
        "unclear_truth": sorted(unclear_truth),
        "fields": fields,
        "all_correct": all(f["kind"] == "correct" for f in fields) and not leaks,
        "critical": [f for f in fields if f["critical"]],
        "pii_leaks": leaks,
    }


def summarize(results, seconds=None):
    fields = [f for r in results for f in r["fields"]]
    unclear_total = sum(len(r["unclear_truth"]) for r in results)
    unclear_caught = sum(1 for r in results for f in r["fields"]
                         if f["field"] in r["unclear_truth"] and f["kind"] == "correct")
    summary = {
        "labels": len(results),
        "fields_scored": len(fields),
        "field_accuracy": sum(f["kind"] == "correct" for f in fields) / len(fields) if fields else 0,
        "labels_all_correct": sum(r["all_correct"] for r in results),
        "unclear_fields_total": unclear_total,
        "unclear_fields_flagged": unclear_caught,
        "invented_values": sum(f["kind"] == "invented" for f in fields),
        "critical_errors": sum(len(r["critical"]) for r in results),
        "pii_leaks": sum(len(r["pii_leaks"]) for r in results),
    }
    if seconds:
        summary["seconds_median"] = statistics.median(seconds)
        summary["seconds_max"] = max(seconds)
    return summary


def score_all(truths, preds):
    """truths and preds are dicts keyed by label id. A missing prediction scores as empty."""
    return [score_case(truth, preds.get(label_id, {})) for label_id, truth in sorted(truths.items())]


def report_markdown(summary, results, title):
    pct = lambda a, b: f"{a}/{b} ({a / b:.0%})" if b else "n/a"
    lines = [
        f"# {title}", "",
        "| Measure | Result |", "|---|---|",
        f"| Fields read correctly | {pct(round(summary['field_accuracy'] * summary['fields_scored']), summary['fields_scored'])} |",
        f"| Labels fully correct | {pct(summary['labels_all_correct'], summary['labels'])} |",
        f"| Unreadable fields flagged | {pct(summary['unclear_fields_flagged'], summary['unclear_fields_total'])} |",
        f"| Invented values | {summary['invented_values']} |",
        f"| Critical errors | {summary['critical_errors']} |",
        f"| Name or IC leaked | {summary['pii_leaks']} |",
    ]
    if "seconds_median" in summary:
        lines.append(f"| Seconds per label (median / max) | {summary['seconds_median']:.1f} / {summary['seconds_max']:.1f} |")
    problems = [r for r in results if not r["all_correct"]]
    if problems:
        lines += ["", "## Mistakes", "", "| Label | Field | Kind | Expected | Got |", "|---|---|---|---|---|"]
        for r in problems:
            for f in r["fields"]:
                if f["kind"] != "correct":
                    kind = f"**{f['kind']}**" if f["critical"] else f["kind"]
                    lines.append(f"| {r['id']} | {f['field']} | {kind} | {f['expected']} | {f['got']} |")
            for leak in r["pii_leaks"]:
                lines.append(f"| {r['id']} | (any) | **pii_leak** | none | {leak} |")
    return "\n".join(lines) + "\n"
