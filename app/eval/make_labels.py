#!/usr/bin/env python3
"""Draw the 20 test labels as PNG files and write the correct answers as JSON.

  python3 eval/make_labels.py

Writes eval/labels/<id>.png, eval/labels/html/<id>.html and eval/truth/<id>.json.
Needs Google Chrome (used headless to take the picture).
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cases import CASES, EXTRA_CASES, PII  # noqa: E402

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
W, H = 1000, 560

SMUDGE = '<span class="smudge"></span>'

BASE_CSS = """
html, body { margin: 0; width: 1000px; height: 560px; overflow: hidden; color: #111; }
.card { position: absolute; box-sizing: border-box; background: #fff; }
.bar { display: inline-block; height: 22px; background: #111; border-radius: 3px; vertical-align: middle; }
.smudge { display: inline-block; width: 64px; height: 30px; vertical-align: middle; border-radius: 14px;
  background: radial-gradient(ellipse at center, rgba(40,40,60,.85) 0%, rgba(60,60,80,.55) 45%, rgba(90,90,110,0) 75%); filter: blur(2px); }
.stamp { position: absolute; right: 30px; bottom: 18px; color: rgba(200,40,40,.33); font-weight: 900;
  font-size: 46px; rotate: -14deg; letter-spacing: 3px; font-family: Arial, sans-serif; }
.light { position: absolute; inset: 0; pointer-events: none;
  background: linear-gradient(115deg, rgba(0,0,0,.22) 0%, rgba(0,0,0,0) 38%, rgba(255,255,255,.10) 70%, rgba(0,0,0,.10) 100%); }
body.photo { background: #7d756a !important; }
body.photo .card { box-shadow: 8px 12px 24px rgba(0,0,0,.45); filter: blur(0.7px) contrast(.92) brightness(.97); }
"""

TEMPLATES = {
    # Klinik kesihatan, Malay + English (same look as the Stage 1 demo labels)
    "A": dict(css="""
body { background: #e9e4d8; font-family: Arial, Helvetica, sans-serif; }
.card { left: 40px; top: 40px; width: 920px; height: 480px; border: 3px solid #222; padding: 26px 30px; rotate: ROT; }
.clinic { font-weight: 700; font-size: 26px; }
.addr { font-size: 19px; margin-top: 4px; }
.date { position: absolute; right: 30px; top: 28px; font-size: 20px; }
hr { border: 0; border-top: 2px solid #222; margin: 14px 0 12px; }
.row { font-size: 19px; display: flex; gap: 12px; align-items: center; }
.ref { margin-left: auto; }
.drug { font-size: 38px; font-weight: 700; margin-top: 18px; }
.qty { font-size: 21px; margin-top: 8px; }
.dir { border: 2px dashed #555; margin-top: 18px; padding: 14px 18px; font-size: 24px; line-height: 1.5; }
.warn { color: #b00; font-size: 20px; margin-top: 16px; }
""", rot="-1deg", body="""
<div class="card">
  <div class="clinic">KLINIK KESIHATAN CONTOH</div>
  <div class="addr">Jalan Contoh, 96000 Sibu, Sarawak · Tel: 084-000000</div>
  <div class="date">Tarikh: {date}</div>
  <hr>
  <div class="row">Nama: {name} No. K/P: {ic}<span class="ref">No. Rujukan: {ref}</span></div>
  <div class="drug">{drug}</div>
  <div class="qty">{qty}</div>
  <div class="dir">{dir}</div>
  <div class="warn">{warn}</div>
  <div class="stamp">SAMPLE</div>
  {light}
</div>"""),

    # Private pharmacy sticker, English with abbreviations, printer font
    "B": dict(css="""
body { background: #dfe3e8; font-family: "Courier New", Courier, monospace; }
.card { left: 60px; top: 60px; width: 880px; height: 440px; border: 2px solid #333; border-radius: 14px; padding: 24px 30px; rotate: ROT; }
.shop { font-weight: 700; font-size: 28px; }
.addr { font-size: 17px; margin-top: 4px; }
.row { font-size: 18px; margin-top: 14px; display: flex; gap: 22px; align-items: center; border-bottom: 1px solid #333; padding-bottom: 10px; }
.drug { font-size: 34px; font-weight: 700; margin-top: 18px; }
.qty { font-size: 22px; margin-top: 6px; }
.dir { border: 2px solid #222; margin-top: 16px; padding: 12px 16px; font-size: 27px; font-weight: 700; line-height: 1.4; }
.warn { font-size: 19px; margin-top: 12px; font-style: italic; }
""", rot="0.6deg", body="""
<div class="card">
  <div class="shop">FARMASI CONTOH SDN BHD</div>
  <div class="addr">No. 1, Jalan Sampel, 93000 Kuching · 082-000000</div>
  <div class="row"><span>Patient: {name}</span><span>Date: {date}</span><span>Rx: {ref}</span></div>
  <div class="drug">{drug}</div>
  <div class="qty">{qty}</div>
  <div class="dir">{dir}</div>
  <div class="warn">{warn}</div>
  <div class="stamp">SAMPLE</div>
  {light}
</div>"""),

    # Hospital outpatient pharmacy, Malay only
    "C": dict(css="""
body { background: #e6e9e4; font-family: Arial, Helvetica, sans-serif; }
.card { left: 40px; top: 36px; width: 920px; height: 488px; border: 2px solid #1d3f73; padding: 0 0 20px; rotate: ROT; }
.band { background: #1d3f73; color: #fff; font-weight: 700; font-size: 24px; padding: 12px 26px; }
.sub { font-size: 17px; padding: 6px 26px 0; color: #1d3f73; }
.row { font-size: 18px; padding: 10px 26px; display: flex; gap: 14px; align-items: center; }
.drug { font-size: 36px; font-weight: 700; padding: 8px 26px 0; }
.qty { font-size: 21px; padding: 6px 26px 0; }
.lbl { font-size: 17px; color: #1d3f73; font-weight: 700; padding: 14px 26px 0; }
.dir { font-size: 25px; line-height: 1.45; padding: 4px 26px 0; }
.warn { font-size: 19px; padding: 12px 26px 0; }
""", rot="-0.4deg", body="""
<div class="card">
  <div class="band">JABATAN FARMASI · HOSPITAL CONTOH</div>
  <div class="sub">Farmasi Pesakit Luar · Tel: 084-000001</div>
  <div class="row">Nama: {name} No. K/P: {ic} <span style="margin-left:auto">Tarikh: {date}</span></div>
  <div class="drug">{drug}</div>
  <div class="qty">{qty}</div>
  <div class="lbl">Arahan:</div>
  <div class="dir">{dir}</div>
  <div class="warn"><b>Peringatan:</b> {warn}</div>
  <div class="stamp">SAMPLE</div>
  {light}
</div>"""),
}

TEMPLATES["D"] = dict(css="""
body { background: #efe6d6; font-family: "PingFang SC", "Hiragino Sans GB", "Heiti SC", "Songti SC", sans-serif; }
.card { left: 50px; top: 44px; width: 900px; height: 472px; border: 3px solid #8a1c1c; padding: 22px 30px; rotate: ROT; }
.shop { font-weight: 700; font-size: 30px; color: #8a1c1c; }
.addr { font-size: 18px; margin-top: 4px; color: #333; }
.row { font-size: 19px; margin-top: 12px; display: flex; gap: 26px; align-items: center; border-bottom: 1px solid #8a1c1c; padding-bottom: 10px; }
.drug { font-size: 40px; font-weight: 700; margin-top: 16px; }
.qty { font-size: 22px; margin-top: 6px; }
.dir { border: 2px solid #8a1c1c; margin-top: 14px; padding: 12px 18px; font-size: 28px; line-height: 1.45; }
.warn { font-size: 20px; margin-top: 12px; color: #8a1c1c; }
""", rot="0.8deg", body="""
<div class="card">
  <div class="shop">{shop}</div>
  <div class="addr">诗巫 Sibu, Sarawak · 电话 Tel: 084-000002</div>
  <div class="row"><span>姓名：{name}</span><span>日期：{date}</span><span>编号：{ref}</span></div>
  <div class="drug">{drug}</div>
  <div class="qty">{qty}</div>
  <div class="dir">用法：{dir}</div>
  <div class="warn">{warn}</div>
  <div class="stamp">SAMPLE</div>
  {light}
</div>""")

PHOTO_ROT = {"A": "3.5deg", "B": "-4deg", "C": "2.5deg", "D": "-3deg"}


def render_html(case):
    tpl = TEMPLATES[case["template"]]
    photo = case.get("photo", False)
    rot = PHOTO_ROT[case["template"]] if photo else tpl["rot"]
    if case.get("pii"):
        name, ic = f"<b>{PII['name']}</b>", f"<b>{PII['ic']}</b>"
    else:
        name, ic = '<span class="bar" style="width:250px"></span>', '<span class="bar" style="width:190px"></span>'
    fields = {k: v.replace("[[SMUDGE]]", SMUDGE) for k, v in case["print"].items()}
    body = tpl["body"].format(
        date=case["date"], name=name, ic=ic, ref=case["id"].split("-")[0].replace("L", "CT-00"),
        light='<div class="light"></div>' if photo else "", **fields,
    )
    css = BASE_CSS + tpl["css"].replace("ROT", rot)
    cls = ' class="photo"' if photo else ""
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{case["id"]}</title>'
            f"<style>{css}</style></head><body{cls}>{body}</body></html>")


def screenshot(html_path, png_path):
    subprocess.run([
        CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
        f"--window-size={W},{H}", f"--screenshot={png_path}", html_path.as_uri(),
    ], check=True, capture_output=True, timeout=60)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["main", "extra"], default="main",
                        help="main = the 20 labels (eval/truth); extra = TCM, Chinese and eye-drop labels (eval/truth-extra)")
    args = parser.parse_args()
    cases = CASES if args.set == "main" else EXTRA_CASES
    labels, html_dir = HERE / "labels", HERE / "labels" / "html"
    truth_dir = HERE / ("truth" if args.set == "main" else "truth-extra")
    for d in (labels, html_dir, truth_dir):
        d.mkdir(parents=True, exist_ok=True)
    for case in cases:
        html_path = html_dir / f"{case['id']}.html"
        html_path.write_text(render_html(case), encoding="utf-8")
        screenshot(html_path, labels / f"{case['id']}.png")
        record = dict(case["truth"])
        record["_id"] = case["id"]
        record["_image"] = f"labels/{case['id']}.png"
        record["_pii"] = [PII["name"], PII["ic"]] if case.get("pii") else []
        record["accept"] = case.get("accept", {})
        (truth_dir / f"{case['id']}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("made", case["id"])


if __name__ == "__main__":
    main()
