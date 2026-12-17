#!/usr/bin/env python3
"""Accuracy test on REAL pharmacy and clinic labels (the judges asked for "more real labels from different pharmacies").

The labels are tested through the LIVE app (the same API the web page uses; address and key from frontend/config.js),
so the result is what a family would get. No AWS sign-in is needed. About USD 0.003 per label.

  # 1. Add photos. One folder per pharmacy or clinic; the folder name becomes the source name.
  #    Photos are turned upright, shrunk like the web page does, and saved WITHOUT metadata (no GPS).
  python3 eval/real_labels.py add ~/Downloads/real-labels
  python3 eval/real_labels.py add ~/Desktop/photos --source "Farmasi ABC Sibu"

  # 2. Fill in eval/real/truth/R001.json ... with what each label really says (a person must check it),
  #    then mark the checked ones. A check sheet (photo next to the answer) helps:
  python3 eval/real_labels.py sheet          # -> eval/real/check-sheet.html
  python3 eval/real_labels.py check R001 R002 --by "Alvin"

  # 3. Run the test (only labels a person has checked, unless --include-unchecked):
  python3 eval/real_labels.py run
  python3 eval/real_labels.py status

  # Or compare another model: the same pipeline as the app (reading + transcription double-check + date check), called
  # from this computer straight on Amazon Bedrock with the sandbox profile (needs `aws sso login --profile sandbox`).
  # The photos go to Bedrock in that account only. summary.json then also counts the tokens of both calls.
  python3 eval/real_labels.py run --include-unchecked --model-id global.anthropic.claude-haiku-4-5-20251001-v1:0

Results go to eval/real/results/<time>/: predictions, summary.json and report.md (with a table per source).
Real photos stay on this computer: eval/real/ is in .gitignore. Cover the patient's name and IC before taking the photo.
"""

import argparse
import base64
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REAL = Path(os.environ.get("JAM_REAL_DIR") or HERE / "real")  # JAM_REAL_DIR: a scratch copy for trying the script
PHOTOS, TRUTH, RESULTS = REAL / "photos", REAL / "truth", REAL / "results"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend"))
import bedrock_eval  # noqa: E402
from score import SCORED, report_markdown, score_all, summarize  # noqa: E402

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp"}
EMPTY_TRUTH = {
    "drug_name": None, "strength": None, "form": None, "dose_amount": None, "dose_unit": None,
    "times_per_day": None, "printed_times": [], "meal": None, "as_needed": False, "max_times_per_day": None,
    "duration_days": None, "quantity": None, "dispensed_date": None, "unclear_fields": [],
}
HELP = {
    "drug_name": "medicine name as printed (generic name if both)",
    "strength": "e.g. 500mg, 5mg/5ml",
    "form": "tablet | capsule | liquid | inhaler | cream | injection | other",
    "dose_amount": "number per time (0.5 for half)",
    "dose_unit": "tablet | capsule | ml | puff | application | other",
    "times_per_day": "number",
    "printed_times": "list of morning / noon / evening / bedtime, only if printed",
    "meal": "before_food | after_food | with_food | null",
    "as_needed": "true if 'when needed' / bila perlu",
    "unclear_fields": "fields a person cannot read on the label (smudged, cut off)",
    "accept": "other answers that also count as right, e.g. {\"drug_name\": [\"PANADOL\"]}",
}


# ---------- small helpers ----------
def load_truths():
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(TRUTH.glob("R*.json"))}


def save_truth(truth):
    TRUTH.mkdir(parents=True, exist_ok=True)
    (TRUTH / f"{truth['_id']}.json").write_text(json.dumps(truth, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def is_filled(truth):
    return bool(truth.get("drug_name") or truth.get("unclear_fields"))


def next_number(truths):
    numbers = [int(k[1:]) for k in truths if re.fullmatch(r"R\d+", k)]
    return max(numbers, default=0) + 1


def api_config():
    text = (ROOT / "frontend" / "config.js").read_text(encoding="utf-8")
    url = re.search(r'apiUrl:\s*"([^"]*)"', text).group(1).rstrip("/")
    key = re.search(r'apiKey:\s*"([^"]*)"', text).group(1)
    if not url or not key:
        sys.exit("frontend/config.js has no API address or key.")
    return url, key


# ---------- add ----------
def cmd_add(args):
    folder = Path(args.folder).expanduser()
    if not folder.is_dir():
        sys.exit(f"Not a folder: {folder}")
    files = sorted(p for p in folder.rglob("*") if p.suffix.lower() in IMAGE_TYPES and not p.name.startswith("."))
    if not files:
        sys.exit(f"No photos in {folder}")
    truths = load_truths()
    seen = {t.get("_sha1") for t in truths.values()}
    number = next_number(truths)
    PHOTOS.mkdir(parents=True, exist_ok=True)
    jobs, new = [], []
    for path in files:
        digest = hashlib.sha1(path.read_bytes()).hexdigest()
        if digest in seen:
            print(f"skip (already added): {path.name}")
            continue
        seen.add(digest)
        label_id = f"R{number:03d}"
        number += 1
        source = args.source or (path.parent.name if path.parent != folder else "unknown")
        jobs += [str(path), str(PHOTOS / f"{label_id}.jpg")]
        new.append({**EMPTY_TRUTH, "_id": label_id, "_image": f"photos/{label_id}.jpg", "_source": source,
                    "_original": path.name, "_sha1": digest, "_pii": [], "_checked_by": None, "_notes": "",
                    "accept": {}})
    if not new:
        print("Nothing new.")
        return
    shrink = subprocess.run(["swift", str(ROOT / "tools" / "shrink_photo.swift"), *jobs], capture_output=True, text=True)
    ok = {line.split()[1] for line in shrink.stdout.splitlines() if line.startswith("OK ")}
    for truth in new:
        if str(PHOTOS / f"{truth['_id']}.jpg") in ok:
            save_truth(truth)
            print(f"{truth['_id']}  {truth['_source']:<28}  {truth['_original']}")
        else:
            print(f"FAILED {truth['_original']}: {shrink.stdout} {shrink.stderr}".strip())
    print(f"\nAdded {sum(str(PHOTOS / (t['_id'] + '.jpg')) in ok for t in new)} photo(s). "
          f"Next: fill in eval/real/truth/*.json, then `real_labels.py sheet` and `check`.")


# ---------- check ----------
def cmd_check(args):
    truths = load_truths()
    for label_id in args.ids:
        truth = truths.get(label_id)
        if not truth:
            print(f"{label_id}: no such label")
        elif not is_filled(truth):
            print(f"{label_id}: the answer is still empty; fill it in first")
        else:
            truth["_checked_by"] = args.by
            save_truth(truth)
            print(f"{label_id}: checked by {args.by}")


# ---------- sheet ----------
# Plain-language names for the check sheet (Chinese first, then English), so a family member can check it on a phone.
SHEET_FIELDS = {
    "drug_name": "药名 Medicine", "strength": "强度 Strength", "form": "剂型 Form", "dose_amount": "每次吃多少 Each time",
    "dose_unit": "单位 Unit", "times_per_day": "一天几次 Times a day", "printed_times": "标签印的时间 Printed time",
    "meal": "饭前/饭后 Food", "as_needed": "需要时才吃 When needed", "max_times_per_day": "一天最多几次 Max a day",
    "duration_days": "天数 [N hari] Days", "quantity": "总数量 Quantity", "dispensed_date": "日期 Date",
}
SHEET_WORDS = {
    "after_food": "饭后 after food", "before_food": "饭前 before food", "with_food": "随餐 with food",
    "morning": "早上", "noon": "中午", "evening": "晚上", "bedtime": "睡前",
    "tablet": "药片 tablet", "capsule": "胶囊 capsule", "liquid": "药水 liquid",
}


def _sheet_value(field, value):
    if value is None or value == []:
        return "— （不填：标签上没有，或不适用）"
    if isinstance(value, bool):
        return "是 yes" if value else "否 no"
    if isinstance(value, list):
        return "、".join(SHEET_WORDS.get(v, str(v)) for v in value)
    if field == "dose_amount" and value == 0.5:
        return "½（半粒）"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return SHEET_WORDS.get(value, str(value)) if isinstance(value, str) else str(value)


def _sheet_photo(photo):
    """The photo as a smaller JPEG inside the page, so the sheet is one file that opens on a phone."""
    if not photo.exists():
        return ""
    data = photo.read_bytes()
    small = photo.with_name(photo.stem + ".sheet.jpg")
    try:
        subprocess.run(["swift", str(ROOT / "tools" / "shrink_photo.swift"), str(photo), str(small)], check=True,
                       capture_output=True, env={**os.environ, "JAM_MAX_PX": "900"})
        data = small.read_bytes()
        small.unlink()
    except (OSError, subprocess.CalledProcessError):
        pass
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


def cmd_sheet(_args):
    truths = load_truths()
    rows = []
    for label_id, t in truths.items():
        state = f"checked by {t['_checked_by']}" if t.get("_checked_by") else ("NOT checked yet" if is_filled(t) else "EMPTY")
        values = "".join(
            f"<tr><th>{SHEET_FIELDS.get(f, f)}</th><td>{html.escape(_sheet_value(f, t.get(f)))}</td></tr>" for f in SCORED)
        if t.get("unclear_fields"):
            values += f"<tr><th>看不清 Unclear</th><td>{html.escape(', '.join(t['unclear_fields']))}</td></tr>"
        for f, alts in (t.get("accept") or {}).items():
            shown = " / ".join(_sheet_value(f, alt) for alt in alts)
            values += f"<tr class='alt'><th>也算对 Also OK: {SHEET_FIELDS.get(f, f)}</th><td>{html.escape(shown)}</td></tr>"
        src = _sheet_photo(REAL / "photos" / f"{label_id}.jpg")
        rows.append(f"""<section><img src="{src}" alt="{label_id}">
<div><h2>{label_id} <small>{html.escape(t.get('_source', ''))} · {html.escape(state)}</small></h2>
<table>{values}</table><p class="notes">{html.escape(t.get('_notes', ''))}</p></div></section>""")
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Real labels: check sheet</title><style>
body{{font:15px/1.4 system-ui,sans-serif;margin:20px;color:#1D1B16}} section{{display:grid;grid-template-columns:minmax(0,1fr) 380px;
gap:18px;border-top:2px solid #E2DED5;padding:16px 0}} img{{width:100%;border-radius:8px}} h2{{margin:0 0 8px;font-size:20px}}
small{{font-weight:400;color:#4A463D}} th{{text-align:left;padding:3px 10px 3px 0;color:#4A463D;font-weight:600}}
td{{font-weight:700;font-size:17px}} tr.alt th,tr.alt td{{color:#6B665B;font-weight:400;font-size:14px}}
.notes{{color:#6B665B}} .small{{color:#6B665B;font-size:13px}} th,td{{border-bottom:1px solid #EFECE6;vertical-align:top}}
@media(max-width:760px){{section{{grid-template-columns:1fr}}}}</style></head><body>
<h1>真实标签核对表 · Real labels check sheet</h1>
<p><b>怎么核对：</b>每一张，看照片，再看右边（手机上是下面）每一行，是不是和标签上写的一样。
"不填"表示标签上没有写这一项。全部对的话回复"全部对"；有错的话说是哪一张（例如 R002）、哪一行、应该是什么。</p>
<p class="small">{len(truths)} labels. Wrong answers: fix eval/real/truth/&lt;id&gt;.json. Right: run
<code>python3 eval/real_labels.py check &lt;id&gt; --by "your name"</code>.</p>{''.join(rows)}</body></html>"""
    (REAL / "check-sheet.html").write_text(page, encoding="utf-8")
    print(f"Wrote {REAL / 'check-sheet.html'}")


# ---------- status ----------
def cmd_status(_args):
    truths = load_truths()
    sources = {}
    for t in truths.values():
        s = sources.setdefault(t.get("_source", "unknown"), {"photos": 0, "filled": 0, "checked": 0})
        s["photos"] += 1
        s["filled"] += is_filled(t)
        s["checked"] += bool(t.get("_checked_by")) and is_filled(t)
    print(f"{'Source':<32} photos  filled  checked")
    for name, s in sorted(sources.items()):
        print(f"{name:<32} {s['photos']:>6}  {s['filled']:>6}  {s['checked']:>7}")
    total = {k: sum(s[k] for s in sources.values()) for k in ("photos", "filled", "checked")}
    print(f"{'TOTAL (' + str(len(sources)) + ' sources)':<32} {total['photos']:>6}  {total['filled']:>6}  {total['checked']:>7}")


# ---------- run ----------
def read_live(url, key, image_bytes):
    body = json.dumps({"image_base64": base64.b64encode(image_bytes).decode(), "format": "jpeg"}).encode()
    req = urllib.request.Request(url + "/read-label", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "x-api-key": key})
    started = time.perf_counter()
    with urllib.request.urlopen(req, timeout=60) as resp:
        out = json.loads(resp.read())
    return out, time.perf_counter() - started


def per_source(truths, results):
    by_id = {r["id"]: r for r in results}
    table = {}
    for label_id, t in truths.items():
        table.setdefault(t.get("_source", "unknown"), []).append(by_id[label_id])
    lines = ["", "## By source", "", "| Source | Labels | Fields correct | Invented values | Critical errors |",
             "|---|---|---|---|---|"]
    for name, rs in sorted(table.items()):
        s = summarize(rs)
        lines.append(f"| {name} | {s['labels']} | {s['field_accuracy']:.0%} | {s['invented_values']} | {s['critical_errors']} |")
    return "\n".join(lines) + "\n", len(table)


def _read_local(client, model_id, image_bytes):
    """The app's own reader (backend/jam_ubat/reader.py), as handlers.read_label calls it, on this computer."""
    from jam_ubat.reader import read_label

    result = read_label(image_bytes, "jpeg", model_id=model_id, client=client)
    return result, result["seconds"]


def cmd_run(args):
    truths = {k: v for k, v in load_truths().items() if is_filled(v)}
    if not args.include_unchecked:
        truths = {k: v for k, v in truths.items() if v.get("_checked_by")}
    if args.only:
        truths = {k: v for k, v in truths.items() if args.only in k}
    if not truths:
        sys.exit("No labels to test. Fill in and check some answers first (see `status`).")
    local = bool(args.model_id)
    if local:
        client = bedrock_eval.make_client(args.profile, args.region, args.tool_choice)
        short = re.sub(r"[^a-z0-9.]+", "-", re.sub(r"^(global|apac|us|eu)\.", "", args.model_id.lower())).strip("-")
        out = RESULTS / f"{time.strftime('%Y%m%d-%H%M%S')}-{short[:40]}"
    else:
        url, key = api_config()
        out = RESULTS / time.strftime("%Y%m%d-%H%M%S")
    (out / "predictions").mkdir(parents=True)
    preds, seconds, problems, usage, stopped = {}, [], {}, {}, False
    for label_id, truth in truths.items():
        image = (REAL / truth["_image"]).read_bytes()
        if local:
            mark = client.mark()
            try:
                result, secs = _read_local(client, args.model_id, image)
            except Exception as error:  # keep going; the label scores as empty
                print(f"{label_id}: ERROR {error}")
                problems[label_id] = [f"error: {error}"]
                usage[label_id] = client.usage_since(mark)  # a failed reading may still have cost tokens
                if bedrock_eval.is_fatal(error):
                    print("Stopped: this model cannot be used with this account or sign-in.")
                    stopped = True
                    break
                continue
            usage[label_id] = client.usage_since(mark)
        else:
            try:
                result, secs = read_live(url, key, image)
            except (urllib.error.URLError, TimeoutError, ValueError) as error:
                print(f"{label_id}: ERROR {error}")
                problems[label_id] = [f"error: {error}"]
                continue
        preds[label_id] = result["label"]
        seconds.append(secs)
        if result.get("problems"):
            problems[label_id] = result["problems"]
        (out / "predictions" / f"{label_id}.json").write_text(
            json.dumps(result["label"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{label_id}: {secs:.1f}s  {truth.get('_source', '')}")
        if not local:
            time.sleep(0.5)  # stay well under the API's rate limit

    results = score_all(truths, preds)
    summary = summarize(results, seconds)
    by_source, n_sources = per_source(truths, results)
    summary.update(sources=n_sources, checked_by_person=sum(bool(t.get("_checked_by")) for t in truths.values()),
                   reader="local Bedrock" if local else "live API", schema_problems=problems)
    if local:
        summary.update(model_id=args.model_id, region=args.region, tool_choice=args.tool_choice,
                       errors=sum(1 for p in problems.values() if p[0].startswith("error:")), stopped_early=stopped,
                       usage=bedrock_eval.usage_summary(usage))
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    where = f"local Bedrock, {args.model_id}" if local else "live app"
    title = f"Real labels: {summary['labels']} labels from {n_sources} pharmacies/clinics ({where})"
    report = report_markdown(summary, results, title) + by_source
    if summary["checked_by_person"] < summary["labels"]:
        report += f"\nNote: only {summary['checked_by_person']} of {summary['labels']} answers were checked by a person.\n"
    (out / "report.md").write_text(report, encoding="utf-8")
    print(report)
    if local:
        print(bedrock_eval.usage_line(summary["usage"]))
    print(f"Saved to {out}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add", help="add photos from a folder")
    p.add_argument("folder")
    p.add_argument("--source", help="pharmacy or clinic name (default: each photo's folder name)")
    p.set_defaults(func=cmd_add)
    p = sub.add_parser("check", help="mark answers as checked by a person")
    p.add_argument("ids", nargs="+")
    p.add_argument("--by", required=True)
    p.set_defaults(func=cmd_check)
    sub.add_parser("sheet", help="write eval/real/check-sheet.html").set_defaults(func=cmd_sheet)
    sub.add_parser("status", help="count photos and answers per source").set_defaults(func=cmd_status)
    p = sub.add_parser("run", help="run the test through the live app (or, with --model-id, straight on Bedrock)")
    p.add_argument("--include-unchecked", action="store_true")
    p.add_argument("--only")
    p.add_argument("--model-id", help="test this Bedrock model from this computer instead of the live app")
    p.add_argument("--region", default="ap-southeast-5")
    p.add_argument("--profile", default="sandbox", help="AWS CLI profile, with --model-id")
    p.add_argument("--tool-choice", choices=bedrock_eval.TOOL_CHOICES, default="tool",
                   help="with --model-id: tool = force record_label, as the app does; any / auto for models that refuse it")
    p.set_defaults(func=cmd_run)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
