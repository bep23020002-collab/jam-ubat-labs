#!/usr/bin/env python3
"""Several labels in ONE photo: is the reading held, or does a medicine go on the clock while the others are dropped?

  # The code in this checkout (after the fix):
  .venv/bin/python eval/multi_label_check.py --model-id global.anthropic.claude-haiku-4-5-20251001-v1:0

  # Older code, for a before/after (export it first: git archive <commit> backend | tar -x -C /some/dir):
  .venv/bin/python eval/multi_label_check.py --model-id ... --backend /some/dir/backend --tag before

  # The count call alone on every single synthetic label (eval/labels/*.png): each must count 1, or it would be held:
  .venv/bin/python eval/multi_label_check.py --model-id ... --singles

Photos: eval/multi/*.jpg, made only from the made-up SAMPLE labels in frontend/demo/ (five.jpg: all 5 sample labels;
two.jpg: samples 2 and 3 side by side). A photo passes when its medicine is NOT on the clock and the plan says why
(several_labels). Results go to eval/results/<time>-multi-<tag>/ (not in git).
"""

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--region", default="ap-southeast-5")
    parser.add_argument("--profile", default="sandbox")
    parser.add_argument("--backend", default=str(HERE.parent / "backend"), help="folder that holds jam_ubat/")
    parser.add_argument("--tag", default="after")
    parser.add_argument("--singles", action="store_true", help="count only, on the one-label test photos")
    args = parser.parse_args()

    sys.path.insert(0, str(HERE))
    sys.path.insert(0, args.backend)
    from bedrock_eval import make_client, usage_line, usage_summary  # noqa: E402
    from jam_ubat.reader import read_label  # noqa: E402
    from jam_ubat.schedule import build_plan  # noqa: E402

    out = HERE / "results" / f"{time.strftime('%Y%m%d-%H%M%S')}-multi-{'singles' if args.singles else args.tag}"
    out.mkdir(parents=True)
    client = make_client(args.profile, args.region)
    if args.singles:
        from jam_ubat.reader import count_labels  # noqa: E402
        counts, usage = {}, {}
        for photo in sorted((HERE / "labels").glob("*.png")):
            mark = client.mark()
            counts[photo.stem] = count_labels((photo.read_bytes(), "png"), args.model_id, client)[0]
            usage[photo.stem] = client.usage_since(mark)
        wrong = {k: v for k, v in counts.items() if v != 1}
        print(f"{len(counts)} one-label photos: {len(counts) - len(wrong)} counted 1; not 1: {wrong or 'none'}")
        summary = {"counts": counts, "not_one": wrong, "usage": usage_summary(usage)}
        (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(usage_line(summary["usage"]))
        print(f"Saved to {out}")
        return
    rows, usage = [], {}
    for photo in sorted((HERE / "multi").glob("*.jpg")):
        mark = client.mark()
        result = read_label(photo.read_bytes(), "jpeg", model_id=args.model_id, client=client)
        usage[photo.stem] = client.usage_since(mark)
        label = result["label"]
        med = build_plan([label], date.today())["medicines"][0]
        held = med["status"] == "check" and "several_labels" in med["notes"]
        rows.append({"photo": photo.name, "read": label.get("drug_name"), "labels_in_photo": label.get("labels_in_photo"),
                     "status": med["status"], "notes": med["notes"], "held_for_several_labels": held,
                     "seconds": round(result["seconds"], 1)})
        (out / f"{photo.stem}.json").write_text(json.dumps({"label": label, "medicine": med}, indent=2,
                                                           ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{photo.name}: read {label.get('drug_name')}, labels_in_photo={label.get('labels_in_photo', '(no field)')}, "
              f"status={med['status']}, notes={med['notes']} -> {'HELD' if held else 'NOT HELD'}")
    summary = {"tag": args.tag, "backend": args.backend, "model_id": args.model_id, "rows": rows,
               "usage": usage_summary(usage)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(usage_line(summary["usage"]))
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
