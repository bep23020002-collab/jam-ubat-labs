#!/usr/bin/env python3
"""After a deploy: send the 28 made-up test labels (main 20 + extra 8) through the LIVE /read-label API and check that
the light guardrail (ReadGuardrail) blocks none of them, and what it costs per label.

  python3 eval/guardrail_check.py           # needs network; about USD 0.2 of Bedrock (2 model calls per label)
  python3 eval/guardrail_check.py --only T0 # only labels whose name contains T0

Address and key come from frontend/config.js (never printed), as in eval/live_check.py. Exit code 1 if any label is
blocked or fails: then lower the filter strength, or redeploy with LabelGuardrail=off.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from live_check import b64, post  # noqa: E402

USD_PER_1000_UNITS = 0.15   # Bedrock Guardrails content filters (text), per 1,000 text units of up to 1,000 characters


def label_photos(only=None):
    stems = [p.stem for folder in ("truth", "truth-extra") for p in sorted((HERE / folder).glob("*.json"))]
    return [HERE / "labels" / f"{stem}.png" for stem in stems if not only or only in stem]


def summary(rows):
    """rows: [{"name", "status", "blocked", "units", "ms", "seconds", "tokens"}] -> one dict for the whole run."""
    done = [r for r in rows if r["status"] == 200]
    n = max(len(done), 1)
    units = sum(r["units"] for r in done)
    return {"labels": len(rows), "ok": sum(1 for r in done if not r["blocked"]),
            "blocked": [r["name"] for r in done if r["blocked"]],
            "failed": [r["name"] for r in rows if r["status"] != 200],
            "units": units, "units_per_label": units / n, "usd_per_label": units / n * USD_PER_1000_UNITS / 1000,
            "guardrail_ms_per_label": sum(r["ms"] for r in done) / n,
            "seconds_per_label": sum(r["seconds"] for r in done) / n,
            "tokens_per_label": sum(r["tokens"] for r in done) / n}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    args = parser.parse_args()
    rows = []
    for photo in label_photos(args.only):
        status, body, secs = post("/read-label", {"image_base64": b64(photo), "format": "png"})
        usage = body.get("usage") or {}
        row = {"name": photo.stem, "status": status, "blocked": bool(body.get("blocked")),
               "units": int(usage.get("guardrailUnits") or 0), "ms": int(usage.get("guardrailMs") or 0),
               "seconds": secs, "tokens": int(usage.get("inputTokens") or 0) + int(usage.get("outputTokens") or 0)}
        rows.append(row)
        mark = "BLOCKED" if row["blocked"] else ("ok" if status == 200 else f"HTTP {status}")
        print(f"{mark:8} {photo.stem:38} {secs:5.1f}s  guardrail {row['units']} units, {row['ms']} ms")
    s = summary(rows)
    print(f"\n{s['ok']}/{s['labels']} read without a block. Blocked: {s['blocked'] or 'none'}. Failed: {s['failed'] or 'none'}.")
    print(f"Guardrail: {s['units_per_label']:.1f} text units per label = USD {s['usd_per_label']:.5f} per label "
          f"(at USD {USD_PER_1000_UNITS} per 1,000 units); {s['guardrail_ms_per_label']:.0f} ms of guardrail time per label.")
    print(f"Per label: {s['seconds_per_label']:.1f} s, {s['tokens_per_label']:.0f} model tokens (both calls).")
    if s["units"] == 0 and rows:
        print("No text units reported: is the stack deployed with LabelGuardrail=on?")
    sys.exit(1 if s["blocked"] or s["failed"] else 0)


if __name__ == "__main__":
    main()
