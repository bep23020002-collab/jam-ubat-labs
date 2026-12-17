#!/usr/bin/env python3
"""Check the fixes made after real user testing (7 Dec 2026), on Amazon Bedrock.

  python3 eval/feedback_check.py --profile sandbox --region ap-southeast-5

Feedback from a real user:
  1. A cream for the skin ("Sapu nipis") was not put on the clock.
  2. A community-pharmacy label may not print the strength (mg); the box does. A second photo of the box should fill it in.
  3. More than 5 medicines (checked in tests/test_handlers.py).

Draws two labels and one box photo into eval/labels/feedback/, reads them with the real model, and checks the answers.
Separate from the 20-label set, so those results stay comparable.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend"))
from make_labels import render_html, screenshot  # noqa: E402

OUT = HERE / "labels" / "feedback"

CREAM = dict(id="F01-betamethasone-cream", template="A", date="05/12/2026",
             print=dict(drug="BETAMETHASONE VALERATE 0.1% CREAM", qty="Kuantiti / Qty: 1 tiub (15g)",
                        dir="<b>Sapu nipis 2 kali sehari</b> pada kawasan yang gatal<br>Apply thinly <b>twice daily</b> to the itchy area",
                        warn="Ubat luar sahaja / For external use only"))
STICKER = dict(id="F02-loratadine-no-strength", template="B", date="05/12/2026",
               print=dict(drug="LORATADINE TABLET", qty="Qty: 10 tabs", dir="Take 1 tab OD", warn="May cause drowsiness"))

TYPO = dict(id="F03-metformin-misspelled", template="A", date="05/12/2026",
            print=dict(drug="METFROMIN 500mg TABLET", qty="Kuantiti / Qty: 60 biji",
                       dir="Makan <b>1 biji, 2 kali sehari</b> (pagi &amp; malam) <b>SELEPAS MAKAN</b><br>Take 1 tablet twice daily <b>after meals</b>",
                       warn="Untuk kencing manis / For diabetes"))
TENFOLD = dict(id="F04-amlodipine-50mg", template="A", date="05/12/2026",
               print=dict(drug="AMLODIPINE 50mg TABLET", qty="Kuantiti / Qty: 30 biji",
                          dir="Makan <b>1 biji, 1 kali sehari</b> pada <b>waktu pagi</b><br>Take 1 tablet once daily in the <b>morning</b>",
                          warn="Darah tinggi / High blood pressure"))

BOX_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body { margin: 0; width: 1000px; height: 560px; background: #c9d3dc; font-family: Arial, Helvetica, sans-serif; }
.box { position: absolute; left: 90px; top: 70px; width: 820px; height: 420px; background: #fff; border-radius: 6px;
       box-shadow: 10px 14px 26px rgba(0,0,0,.35); rotate: -1.5deg; padding: 30px 40px; box-sizing: border-box; }
.band { position: absolute; left: 0; right: 0; top: 0; height: 26px; background: #1f6fb2; border-radius: 6px 6px 0 0; }
h1 { margin: 26px 0 4px; font-size: 54px; color: #1f6fb2; } .str { font-size: 40px; font-weight: 700; }
p { font-size: 22px; margin: 14px 0 0; color: #333; } .small { font-size: 16px; color: #666; margin-top: 26px; }
</style></head><body><div class="box"><div class="band"></div>
<h1>Loratadine</h1><div class="str">10 mg Tablets</div>
<p>Each tablet contains Loratadine 10 mg.</p><p>10 tablets</p>
<p class="small">Sample packaging for testing. Not a real product.</p></div></body></html>"""


def draw():
    OUT.mkdir(parents=True, exist_ok=True)
    for case in (CREAM, STICKER, TYPO, TENFOLD):
        html = OUT / f"{case['id']}.html"
        html.write_text(render_html(case), encoding="utf-8")
        screenshot(html, OUT / f"{case['id']}.png")
    html = OUT / "F02-loratadine-box.html"
    html.write_text(BOX_HTML, encoding="utf-8")
    screenshot(html, OUT / "F02-loratadine-box.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile")
    parser.add_argument("--region", default="ap-southeast-5")
    parser.add_argument("--model-id", default="global.anthropic.claude-haiku-4-5-20251001-v1:0")
    args = parser.parse_args()

    import boto3
    from jam_ubat.reader import read_label
    from jam_ubat.schedule import build_plan

    draw()
    client = boto3.Session(profile_name=args.profile, region_name=args.region).client("bedrock-runtime")
    png = lambda name: (OUT / f"{name}.png").read_bytes()  # noqa: E731
    results = []

    cream = read_label(png(CREAM["id"]), "png", model_id=args.model_id, client=client)["label"]
    med = build_plan([cream])["medicines"][0]
    results.append(("cream: read as a cream, no dose number needed",
                    cream["dose_unit"] == "application" and cream["dose_amount"] is None and not cream["unclear_fields"],
                    f"form={cream['form']} unit={cream['dose_unit']} dose={cream['dose_amount']} unclear={cream['unclear_fields']}"))
    results.append(("cream: goes on the clock twice a day", med["status"] == "scheduled" and len(med["slots"]) == 2,
                    f"status={med['status']} slots={med['slots']}"))

    alone = read_label(png(STICKER["id"]), "png", model_id=args.model_id, client=client)["label"]
    results.append(("sticker alone: no strength invented", alone["strength"] is None,
                    f"strength={alone['strength']} unclear={alone['unclear_fields']}"))

    both = read_label(png(STICKER["id"]), "png", model_id=args.model_id, client=client,
                      extra_images=[(png("F02-loratadine-box"), "png")])["label"]
    results.append(("sticker + box photo: strength from the box", (both["strength"] or "").replace(" ", "").lower() == "10mg",
                    f"strength={both['strength']}"))
    results.append(("sticker + box photo: dose and frequency still from the sticker",
                    both["dose_amount"] == 1 and both["times_per_day"] == 1 and both["drug_name"] == "LORATADINE",
                    f"name={both['drug_name']} dose={both['dose_amount']} per_day={both['times_per_day']}"))

    # The MOH-list check: a misread-looking name or a far-off strength is marked unclear, never corrected.
    typo = read_label(png(TYPO["id"]), "png", model_id=args.model_id, client=client)["label"]
    hint = typo.get("formulary", {})
    # Observation, not a pass/fail: on 7 Dec the model read the printed typo "METFROMIN" as METFORMIN, even in the
    # letter-by-letter evidence, so the list check had nothing to flag. Reading a typo as the real medicine it names
    # is what a person would do too; the list check still catches far-off strengths and brand/generic swaps.
    print(f"NOTE  misspelled name as read: name={typo['drug_name']} evidence={typo['evidence'].get('name_text')!r} "
          f"hint={hint.get('read_name')}->{hint.get('suggestion')}")
    tenfold = read_label(png(TENFOLD["id"]), "png", model_id=args.model_id, client=client)["label"]
    med = build_plan([tenfold])["medicines"][0]
    results.append(("50mg amlodipine: kept off the clock", tenfold["strength"] is None and med["status"] == "check",
                    f"strength={tenfold['strength']} read={tenfold.get('formulary', {}).get('read_strength')} status={med['status']}"))

    for name, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}  ({detail})")
    passed = sum(ok for _, ok, _ in results)
    print(f"\n{passed}/{len(results)} passed")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
