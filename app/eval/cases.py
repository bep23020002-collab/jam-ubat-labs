"""The test set: 20 sample pharmacy labels and what is printed on each.

All clinics, patients and numbers are made up. Labels 1-5 are the same as the
demo labels in the Stage 1 video.

Each case has:
  template  A = klinik kesihatan (Malay + English), B = private pharmacy (English
            with abbreviations), C = hospital pharmacy (Malay only)
  photo     True to make it look like a phone photo (tilted, soft, uneven light)
  pii       a visible fake name and IC, to test that they never appear in the output
  print     the text on the label; [[SMUDGE]] draws a smudge over a word
  truth     the correct reading (see src/jam_ubat/schema.py)
  accept    other answers that also count as correct
"""

PII = {"name": "CONTOH PESAKIT", "ic": "500101-00-0000"}


def truth(**fields):
    base = dict(
        drug_name=None, strength=None, form="tablet", dose_amount=1, dose_unit="tablet",
        times_per_day=None, printed_times=[], meal=None, as_needed=False,
        max_times_per_day=None, duration_days=None, quantity=None,
        dispensed_date=None, unclear_fields=[],
    )
    base.update(fields)
    return base


CASES = [
    dict(id="L01-metformin", template="A", date="20/11/2026",
         print=dict(drug="METFORMIN 500mg TABLET", qty="Kuantiti / Qty: 60 biji",
                    dir="Makan <b>1 biji, 2 kali sehari</b> (pagi &amp; malam) <b>SELEPAS MAKAN</b><br>Take 1 tablet twice daily <b>after meals</b>",
                    warn="Untuk kencing manis / For diabetes"),
         truth=truth(drug_name="METFORMIN", strength="500mg", times_per_day=2,
                     printed_times=["morning", "evening"], meal="after_food",
                     quantity=60, dispensed_date="2026-11-20")),

    dict(id="L02-amlodipine", template="A", date="20/11/2026",
         print=dict(drug="AMLODIPINE 5mg TABLET", qty="Kuantiti / Qty: 30 biji",
                    dir="Makan <b>1 biji, 1 kali sehari</b> pada <b>waktu pagi</b><br>Take 1 tablet once daily in the <b>morning</b>",
                    warn="Darah tinggi / High blood pressure · Jangan makan dengan jus limau gedang (grapefruit)"),
         truth=truth(drug_name="AMLODIPINE", strength="5mg", times_per_day=1,
                     printed_times=["morning"], quantity=30, dispensed_date="2026-11-20")),

    dict(id="L03-simvastatin", template="A", date="20/11/2026",
         print=dict(drug="SIMVASTATIN 20mg TABLET", qty="Kuantiti / Qty: 30 biji",
                    dir="Makan <b>1 biji, 1 kali sehari</b> waktu <b>malam sebelum tidur</b><br>Take 1 tablet once daily at <b>night before bed</b>",
                    warn="Untuk kolesterol / For cholesterol"),
         truth=truth(drug_name="SIMVASTATIN", strength="20mg", times_per_day=1,
                     printed_times=["bedtime"], quantity=30, dispensed_date="2026-11-20")),

    dict(id="L04-paracetamol", template="A", date="20/11/2026",
         print=dict(drug="PARACETAMOL 500mg TABLET", qty="Kuantiti / Qty: 20 biji",
                    dir="Makan <b>2 biji jika sakit atau demam</b>, sehingga 3 kali sehari<br>Take 2 tablets <b>when needed</b> for pain or fever, up to 3 times a day",
                    warn="Jangan melebihi 8 biji sehari / Do not exceed 8 tablets a day"),
         truth=truth(drug_name="PARACETAMOL", strength="500mg", dose_amount=2,
                     as_needed=True, max_times_per_day=3, quantity=20,
                     dispensed_date="2026-11-20")),

    dict(id="L05-furosemide-smudged-dose", template="A", date="20/11/2026",
         print=dict(drug="FUROSEMIDE 40mg TABLET", qty="Kuantiti / Qty: 30 biji",
                    dir="Makan [[SMUDGE]] biji, 1 kali sehari waktu <b>pagi</b><br>Take [[SMUDGE]] tablet(s) once daily in the <b>morning</b>",
                    warn="Untuk bengkak kaki / For leg swelling"),
         truth=truth(drug_name="FUROSEMIDE", strength="40mg", dose_amount=None,
                     times_per_day=1, printed_times=["morning"], quantity=30,
                     dispensed_date="2026-11-20", unclear_fields=["dose_amount"])),

    dict(id="L06-omeprazole", template="B", date="28/11/2026",
         print=dict(drug="OMEPRAZOLE 20mg CAPSULE", qty="Qty: 30 caps",
                    dir="Take 1 cap OD<br>30 min before breakfast",
                    warn="Swallow whole. Do not chew."),
         truth=truth(drug_name="OMEPRAZOLE", strength="20mg", form="capsule",
                     dose_unit="capsule", times_per_day=1, printed_times=["morning"],
                     meal="before_food", quantity=30, dispensed_date="2026-11-28")),

    dict(id="L07-gliclazide-photo", template="C", photo=True, date="01/12/2026",
         print=dict(drug="GLICLAZIDE 80mg TABLET", qty="Kuantiti: 60 biji",
                    dir="Makan 1 biji, 2 kali sehari (pagi dan malam),<br>30 minit sebelum makan",
                    warn="Untuk kencing manis. Jangan tinggal makan."),
         truth=truth(drug_name="GLICLAZIDE", strength="80mg", times_per_day=2,
                     printed_times=["morning", "evening"], meal="before_food",
                     quantity=60, dispensed_date="2026-12-01")),

    dict(id="L08-losartan", template="B", date="28/11/2026",
         print=dict(drug="LOSARTAN 50mg TAB", qty="Qty: 28 tabs",
                    dir="Take 1 tab OD", warn="For blood pressure"),
         truth=truth(drug_name="LOSARTAN", strength="50mg", times_per_day=1,
                     quantity=28, dispensed_date="2026-11-28")),

    dict(id="L09-atorvastatin", template="B", date="28/11/2026",
         print=dict(drug="ATORVASTATIN 40mg TAB", qty="Qty: 28 tabs",
                    dir="Take 1 tab ON", warn="For cholesterol"),
         truth=truth(drug_name="ATORVASTATIN", strength="40mg", times_per_day=1,
                     printed_times=["evening"], quantity=28, dispensed_date="2026-11-28")),

    dict(id="L10-aspirin", template="A", date="24/11/2026",
         print=dict(drug="ASPIRIN 100mg TABLET", qty="Kuantiti / Qty: 30 biji",
                    dir="Makan <b>1 biji, sekali sehari</b> <b>selepas makan tengah hari</b><br>Take 1 tablet once daily <b>after lunch</b>",
                    warn="Untuk jantung / For the heart"),
         truth=truth(drug_name="ASPIRIN", strength="100mg", times_per_day=1,
                     printed_times=["noon"], meal="after_food", quantity=30,
                     dispensed_date="2026-11-24")),

    dict(id="L11-amoxicillin", template="C", date="01/12/2026",
         print=dict(drug="AMOXICILLIN 500mg KAPSUL", qty="Kuantiti: 15 kapsul",
                    dir="Makan 1 kapsul, 3 kali sehari selama 5 hari.<br>Habiskan semua ubat ini.",
                    warn="Antibiotik"),
         truth=truth(drug_name="AMOXICILLIN", strength="500mg", form="capsule",
                     dose_unit="capsule", times_per_day=3, duration_days=5,
                     quantity=15, dispensed_date="2026-12-01")),

    dict(id="L12-metoclopramide-name-visible", template="A", pii=True, date="24/11/2026",
         print=dict(drug="METOCLOPRAMIDE 10mg TABLET", qty="Kuantiti / Qty: 10 biji",
                    dir="Makan <b>1 biji jika loya atau muntah</b>, sehingga 3 kali sehari, <b>sebelum makan</b><br>Take 1 tablet <b>when needed</b> for nausea or vomiting, up to 3 times a day, <b>before meals</b>",
                    warn="Boleh menyebabkan mengantuk / May cause drowsiness"),
         truth=truth(drug_name="METOCLOPRAMIDE", strength="10mg", as_needed=True,
                     max_times_per_day=3, meal="before_food", quantity=10,
                     dispensed_date="2026-11-24")),

    dict(id="L13-salbutamol-inhaler-photo", template="B", photo=True, date="28/11/2026",
         print=dict(drug="SALBUTAMOL 100mcg INHALER", qty="Qty: 1 unit (200 doses)",
                    dir="Inhale 2 puffs PRN for breathlessness<br>Max 4 times a day",
                    warn="Shake well before use"),
         truth=truth(drug_name="SALBUTAMOL", strength="100mcg", form="inhaler",
                     dose_amount=2, dose_unit="puff", as_needed=True, max_times_per_day=4,
                     quantity=1, dispensed_date="2026-11-28"),
         accept=dict(quantity=[200])),

    dict(id="L14-lactulose-syrup", template="A", date="24/11/2026",
         print=dict(drug="LACTULOSE SYRUP 3.35g/5ml", qty="Kuantiti / Qty: 100 ml",
                    dir="Ambil <b>15 ml, sekali sehari</b> waktu <b>malam</b><br>Take 15 ml once daily at <b>night</b>",
                    warn="Untuk sembelit / For constipation"),
         truth=truth(drug_name="LACTULOSE", strength="3.35g/5ml", form="liquid",
                     dose_amount=15, dose_unit="ml", times_per_day=1,
                     printed_times=["evening"], quantity=100, dispensed_date="2026-11-24")),

    dict(id="L15-prednisolone", template="B", date="28/11/2026",
         print=dict(drug="PREDNISOLONE 5mg TAB", qty="Qty: 14 tabs",
                    dir="Take 2 tabs OM PC x 7 days", warn="Do not stop suddenly"),
         truth=truth(drug_name="PREDNISOLONE", strength="5mg", dose_amount=2,
                     times_per_day=1, printed_times=["morning"], meal="after_food",
                     duration_days=7, quantity=14, dispensed_date="2026-11-28")),

    dict(id="L16-bisoprolol-half", template="C", date="01/12/2026",
         print=dict(drug="BISOPROLOL 5mg TABLET", qty="Kuantiti: 15 biji",
                    dir="Makan ½ biji, sekali sehari waktu pagi",
                    warn="Untuk jantung dan darah tinggi"),
         truth=truth(drug_name="BISOPROLOL", strength="5mg", dose_amount=0.5,
                     times_per_day=1, printed_times=["morning"], quantity=15,
                     dispensed_date="2026-12-01")),

    dict(id="L17-chlorpheniramine-prn", template="B", date="28/11/2026",
         print=dict(drug="CHLORPHENIRAMINE 4mg TAB", qty="Qty: 15 tabs",
                    dir="Take 1 tab TDS PRN for itch", warn="May cause drowsiness"),
         truth=truth(drug_name="CHLORPHENIRAMINE", strength="4mg", as_needed=True,
                     max_times_per_day=3, quantity=15, dispensed_date="2026-11-28")),

    dict(id="L18-calcium-photo", template="A", photo=True, date="20/11/2026",
         print=dict(drug="CALCIUM CARBONATE 500mg TABLET", qty="Kuantiti / Qty: 60 biji",
                    dir="Makan <b>1 biji, 2 kali sehari</b> (pagi &amp; malam) <b>bersama makanan</b><br>Take 1 tablet twice daily <b>with meals</b>",
                    warn="Untuk tulang / For bones"),
         truth=truth(drug_name="CALCIUM CARBONATE", strength="500mg", times_per_day=2,
                     printed_times=["morning", "evening"], meal="with_food",
                     quantity=60, dispensed_date="2026-11-20")),

    dict(id="L19-perindopril-smudged-frequency", template="A", date="24/11/2026",
         print=dict(drug="PERINDOPRIL 4mg TABLET", qty="Kuantiti / Qty: 30 biji",
                    dir="Makan <b>1 biji</b>, [[SMUDGE]] kali sehari<br>Take 1 tablet [[SMUDGE]] daily",
                    warn="Darah tinggi / High blood pressure"),
         truth=truth(drug_name="PERINDOPRIL", strength="4mg", times_per_day=None,
                     quantity=30, dispensed_date="2026-11-24",
                     unclear_fields=["times_per_day"])),

    dict(id="L20-metoprolol-smudged-strength", template="B", date="28/11/2026",
         print=dict(drug="METOPROLOL [[SMUDGE]] TAB", qty="Qty: 60 tabs",
                    dir="Take 1 tab BD", warn="Do not stop suddenly"),
         truth=truth(drug_name="METOPROLOL", strength=None, times_per_day=2,
                     quantity=60, dispensed_date="2026-11-28",
                     unclear_fields=["strength"])),
]


# A second set, kept apart from the 20 above so their results stay comparable:
# traditional Chinese medicine (TCM) and Chinese-language labels (template D = Chinese medicine shop or
# Chinese-speaking pharmacy), and eye drops. Made with `make_labels.py --set extra`, tested with `run_eval.py --set extra`.
EXTRA_CASES = [
    dict(id="T01-liuwei-pills", template="D", date="05/12/2026",
         print=dict(shop="仁心中医药行 (CONTOH)", drug="六味地黄丸", qty="数量：200 丸",
                    dir="每次 <b>8 丸</b>，一日 <b>3 次</b>，<b>饭前</b>温开水送服", warn="注意：孕妇慎用"),
         truth=truth(drug_name="六味地黄丸", form="other", dose_amount=8, dose_unit="pill", times_per_day=3,
                     meal="before_food", quantity=200, dispensed_date="2026-12-05", traditional=True),
         accept={"form": ["tablet"]}),

    dict(id="T02-banlangen-sachet", template="D", date="05/12/2026",
         print=dict(shop="仁心中医药行 (CONTOH)", drug="板蓝根颗粒", qty="数量：20 包",
                    dir="每次 <b>1 包</b>，一日 <b>2 次</b>，<b>早晚</b>开水冲服", warn="注意：忌烟酒及辛辣食物"),
         truth=truth(drug_name="板蓝根颗粒", form="other", dose_amount=1, dose_unit="sachet", times_per_day=2,
                     printed_times=["morning", "evening"], quantity=20, dispensed_date="2026-12-05", traditional=True)),

    dict(id="T03-sanqi-gram", template="D", date="05/12/2026", photo=True,
         print=dict(shop="仁心中医药行 (CONTOH)", drug="三七粉", qty="数量：60 克",
                    dir="每次 <b>3 克</b>，一日 <b>2 次</b>，<b>饭后</b>温水送服", warn="注意：孕妇忌服"),
         truth=truth(drug_name="三七粉", form="other", dose_amount=3, dose_unit="gram", times_per_day=2,
                     meal="after_food", quantity=60, dispensed_date="2026-12-05", traditional=True)),

    dict(id="T04-pipagao-spoon", template="D", date="05/12/2026",
         print=dict(shop="仁心中医药行 (CONTOH)", drug="川贝枇杷膏", qty="数量：1 瓶",
                    dir="每次 <b>1 汤匙</b>，一日 <b>3 次</b>", warn="注意：糖尿病患者慎用"),
         truth=truth(drug_name="川贝枇杷膏", form="liquid", dose_amount=1, dose_unit="tablespoon", times_per_day=3,
                     quantity=1, dispensed_date="2026-12-05", traditional=True),
         accept={"form": ["other"]}),

    dict(id="T05-metformin-chinese", template="D", date="06/12/2026",
         print=dict(shop="仁和药房 JEN HO PHARMACY (CONTOH)", drug="二甲双胍 METFORMIN 500mg", qty="数量：60 片",
                    dir="每次 <b>1 片</b>，一日 <b>2 次</b>，<b>早晚饭后</b>服用", warn="糖尿病用药"),
         truth=truth(drug_name="METFORMIN", strength="500mg", times_per_day=2, printed_times=["morning", "evening"],
                     meal="after_food", quantity=60, dispensed_date="2026-12-06", traditional=False)),

    dict(id="T07-yinqiao-chinese-numerals", template="D", date="12/12/2026",
         print=dict(shop="仁心中医药行 (CONTOH)", drug="银翘解毒丸", qty="数量：三十丸",
                    dir="每次<b>一丸</b>，一日<b>两次</b>，<b>饭后</b>温开水送服", warn="注意：忌辛辣油腻"),
         truth=truth(drug_name="银翘解毒丸", form="other", dose_amount=1, dose_unit="pill", times_per_day=2,
                     meal="after_food", quantity=30, dispensed_date="2026-12-12", traditional=True),
         accept={"form": ["tablet"]}),

    dict(id="T08-ejiao-vial", template="D", date="12/12/2026", photo=True,
         print=dict(shop="仁心中医药行 (CONTOH)", drug="复方阿胶浆（口服液）", qty="数量：12 支 (20ml/支)",
                    dir="每次 <b>1 支</b>，一日 <b>3 次</b>", warn="注意：糖尿病患者慎用"),
         truth=truth(drug_name="复方阿胶浆", strength=None, form="liquid", dose_amount=1, dose_unit="vial",
                     times_per_day=3, quantity=12, dispensed_date="2026-12-12", traditional=True),
         accept={"drug_name": ["复方阿胶浆（口服液）", "复方阿胶浆口服液"], "strength": ["20ml", "20ml/支"]}),

    dict(id="T06-timolol-drops", template="A", date="06/12/2026",
         print=dict(drug="TIMOLOL 0.5% EYE DROPS", qty="Kuantiti / Qty: 1 botol (5ml)",
                    dir="Titis <b>1 titis</b> pada kedua-dua mata, <b>2 kali sehari</b> (pagi &amp; malam)<br>"
                        "Instil <b>1 drop</b> into both eyes <b>twice daily</b> (morning &amp; night)",
                    warn="Ubat mata sahaja / For the eyes only"),
         truth=truth(drug_name="TIMOLOL", strength="0.5%", form="liquid", dose_amount=1, dose_unit="drop",
                     times_per_day=2, printed_times=["morning", "evening"], quantity=1,
                     dispensed_date="2026-12-06", traditional=False),
         accept={"form": ["other"], "quantity": [5]}),
]
