#!/usr/bin/env python3
"""Run the label reader on all 20 test labels and score it.

  # Check the scoring pipeline without AWS (should score 100%):
  python3 eval/run_eval.py --reader truth

  # Real test on Amazon Bedrock:
  python3 eval/run_eval.py --reader bedrock --model-id global.anthropic.claude-haiku-4-5-20251001-v1:0

  # A model that does not accept a forced tool in the Converse API (the app itself always forces it):
  python3 eval/run_eval.py --reader bedrock --model-id <id> --tool-choice any     # or auto

Results go to eval/results/<time>-<reader>/: predictions, summary.json and report.md. With --reader bedrock,
summary.json also has "usage": the tokens of every model call (the reading AND the transcription), for the cost.
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "backend"))
from bedrock_eval import TOOL_CHOICES, is_fatal, make_client, usage_line, usage_summary  # noqa: E402
from score import report_markdown, score_all, summarize  # noqa: E402


def load_truths(which="main"):
    folder = HERE / ("truth" if which == "main" else "truth-extra")
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}


def truth_as_prediction(truth):
    return {k: v for k, v in truth.items() if not k.startswith("_") and k != "accept"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reader", choices=["truth", "bedrock"], required=True)
    parser.add_argument("--model-id")
    parser.add_argument("--region", default="ap-southeast-5")
    parser.add_argument("--profile", default="sandbox", help="AWS CLI profile (the tutorial calls it sandbox)")
    parser.add_argument("--only", help="run only label ids containing this text")
    parser.add_argument("--set", choices=["main", "extra"], default="main",
                        help="main = the 20 labels; extra = TCM, Chinese and eye-drop labels")
    parser.add_argument("--tool-choice", choices=TOOL_CHOICES, default="tool",
                        help="tool = force record_label, as the app does (default); any / auto for models that refuse it")
    args = parser.parse_args()

    truths = load_truths(args.set)
    if args.only:
        truths = {k: v for k, v in truths.items() if args.only in k}

    out = HERE / "results" / f"{time.strftime('%Y%m%d-%H%M%S')}-{args.reader}{'' if args.set == 'main' else '-' + args.set}"
    (out / "predictions").mkdir(parents=True)

    preds, seconds, problems, usage, stopped = {}, [], {}, {}, False
    if args.reader == "bedrock":
        if not args.model_id:
            parser.error("--model-id is required with --reader bedrock")
        from jam_ubat.reader import read_label
        client = make_client(args.profile, args.region, args.tool_choice)

    for label_id, truth in truths.items():
        if args.reader == "truth":
            preds[label_id] = truth_as_prediction(truth)
        else:
            image = (HERE / truth["_image"]).read_bytes()
            mark = client.mark()
            try:
                result = read_label(image, "png", model_id=args.model_id, client=client)
            except Exception as error:  # keep going; the label scores as empty
                print(f"{label_id}: ERROR {error}")
                problems[label_id] = [f"error: {error}"]
                usage[label_id] = client.usage_since(mark)  # a failed reading may still have cost tokens
                if is_fatal(error):
                    print("Stopped: this model cannot be used with this account or sign-in.")
                    stopped = True
                    break
                continue
            usage[label_id] = client.usage_since(mark)
            preds[label_id] = result["label"]
            seconds.append(result["seconds"])
            if result["problems"]:
                problems[label_id] = result["problems"]
            print(f"{label_id}: {result['seconds']:.1f}s")
        (out / "predictions" / f"{label_id}.json").write_text(
            json.dumps(preds[label_id], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    results = score_all(truths, preds)
    summary = summarize(results, seconds)
    summary.update(reader=args.reader, model_id=args.model_id, region=args.region, schema_problems=problems)
    if args.reader == "bedrock":
        summary.update(tool_choice=args.tool_choice, errors=sum(1 for p in problems.values() if p[0].startswith("error:")),
                       stopped_early=stopped, usage=usage_summary(usage))
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    title = f"Label reading test: {args.model_id or args.reader}"
    report = report_markdown(summary, results, title)
    (out / "report.md").write_text(report, encoding="utf-8")
    print(report)
    if args.reader == "bedrock":
        print(usage_line(summary["usage"]))
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
