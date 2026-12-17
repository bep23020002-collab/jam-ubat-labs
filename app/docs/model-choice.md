# Lab 2: which model (16 Dec 2026)

- **A = Claude Haiku 4.5** (`global.anthropic.claude-haiku-4-5-20251001-v1:0`), the model the live app uses for both
  reading labels and Ask Jam Ubat (one `ModelId` in `infra/template.yaml`).
- **B = Amazon Nova 2 Lite** (`global.amazon.nova-2-lite-v1:0`).

**Same test for both:** the same label-reading prompt (`READ_LABEL_SYSTEM`), tool schema and code checks, the same
labels and the same region (ap-southeast-5), run on 12 Dec 2026 with
`eval/run_eval.py --reader bedrock --model-id <id> [--set extra]`. Reading the photo is the model's main job in Jam Ubat,
so that is what we compared. We used the results we already had, with no new AWS calls today (budget).

## 5 labels, one hard

| # | Input | Better answer (A or B) | Faster (A or B) | Tokens A / B |
|---|---|---|---|---|
| 1 | L01 Metformin 500mg, Malay + English, clear print | Same: both read all 13 fields right | B, by the run medians (2.6 s vs 2.9 s) | ≈ 5,560 in, 630 out / not logged |
| 2 | L02 Amlodipine 5mg | **A**: B returned no medicine name | B, by the run medians | ≈ 5,560 in, 630 out / not logged |
| 3 | L05 Furosemide 40mg, dose smudged **(hard)** | **A**: A marked the dose unreadable, so the medicine goes to "ask the pharmacist". B **made up a dose of 1 tablet** and an "after food" that is not printed | B, by the run medians | ≈ 5,560 in, 630 out / not logged |
| 4 | L07 Gliclazide, tilted phone photo | **A**: B swapped the day and month of the date (2026-01-12 instead of 2026-12-01) | B, by the run medians | ≈ 5,560 in, 630 out / not logged |
| 5 | T01 六味地黄丸 (Liuwei Dihuang pills), Chinese traditional medicine label | **A**: B put the bottle count (200粒) in strength, lost the dose of 8 pills, said after food instead of before, and swapped the date | B, by the run medians (2.4 s vs 2.9 s) | ≈ 5,560 in, 616 out / not logged |

- **Faster:** the runs saved only the median time per label, not each label's time. So "Faster" is the median of the
  whole run: main set 2.9 s (A) vs 2.6 s (B), extra set 2.9 s vs 2.4 s.
- **Tokens:** the 12 Dec runs did not log tokens (commits `07ec4b7` and `4fb59b2` added it). A was run again on
  16 Dec on the same labels (the extra set now has 8), with today's prompt (the testers' fixes of 12 Dec evening),
  and logged them: per label, reading + transcription double-check together, **5,560 input and 630 output tokens**
  on the main set (L01, L02, L05, L07) and **5,560 / 616** on the extra set (T01). These are the run's averages per label (the run stores totals, not each label).
  B (Nova 2 Lite) was not run again, so its tokens stay "not logged". (Today's Amazon Nova Lite, a different model,
  used 5,095 / 346 per label: `docs/model-comparison.md`.)

## Whole sets (12 Dec 2026)

| | A: Claude Haiku 4.5 | B: Amazon Nova 2 Lite |
|---|---|---|
| Main set, 20 labels: fields right | 260/260 (100%) | 249/260 (96%) |
| Main set: labels fully right | 20/20 | 11/20 |
| Extra set, 6 labels then (Chinese, TCM, eye drops): fields right | 84/84 (100%) | 65/84 (77%) |
| Made-up values | 0 | 1 (the L05 dose) |
| Critical errors | 0 | 7 |
| Median seconds per label (main / extra) | 2.9 / 2.9 | 2.6 / 2.4 |

The extra set had 6 labels (84 fields) on 12 Dec; it has 8 labels (112 fields) now. On the 8-label set A read 111/112 on
16 Dec (below); B was not run again.

Result folders (local only, `eval/results/` is not in git): A `20261212-144241-bedrock` and `20261212-144359-bedrock-extra`;
B `20261212-155209-bedrock` and `20261212-155301-bedrock-extra`. The same numbers are in `docs/model-comparison.md`.

**A second check on real labels (13 Dec), A vs Claude Sonnet 4.6.** We used 10 real labels from 4 pharmacies and
clinics, with the full pipeline in ap-southeast-5 (`docs/model-comparison.md`). Sonnet read 129/130 fields and Haiku
125/130. Neither made up a value. Haiku was faster (median 3.9 s vs 5.7 s), and Sonnet costs about 3 times as much per
label. Haiku's misses were values left out (course length, one food instruction, one date), not guesses, and the family
fills those in. The per-label results stay with the private photos and are not shared here.

## More models (16 Dec)

We tried every vision model the competition sandbox lets us call, with the same prompt, labels and code checks, one run
each, and now counted the tokens of both calls per label (full table: `docs/model-comparison.md`).

| Model | Made-up values | Critical errors | Fields right (main / extra) | Median s per label | Cost per family per refill |
|---|---|---|---|---|---|
| **A = Claude Haiku 4.5** (re-run today) | **0** | **0** | 260/260 · 111/112 | 2.9 | **US$0.043**; **US$0.048** with the count call* |
| Amazon Nova Pro | 1 (L05 dose) | 27 | 249/260 · 65/112 | 2.1 | US$0.032 |
| Amazon Nova Lite | 2 (L05 dose, L19 how often) | 34 | 238/260 · 52/112 | 1.6 | US$0.002 |
| Claude Sonnet 4.6 (13 Dec, real labels only) | 0 | 1 (left unclear, not guessed) | real 129/130 | 5.7 | ≈ US$0.13 |

- Both Nova models are cheaper and faster, but each made up a dose on the smudged furosemide label, so they are out.
- Claude Haiku 5.5 (10x cheaper per token), Sonnet 5 and 5.5, all OpenAI GPT models, Grok and GLM are listed but
  AccessDenied for the sandbox account; Opus and Fable cost more than Sonnet 4.6, so we did not call them. Kimi K3
  costs the same as Sonnet 4.6 and needs an eval change, so it was not run.
- Tokens per label (reading + transcription): Haiku 4.5 5,560 in / 626 out; Nova Pro 5,095 / 369; Nova Lite 5,095 / 346.
- *After the several-labels fix (live since 17 Dec 09:28), each label takes three calls: the reading, the
  transcription double-check and a short count of the medicines in the photo (about 789 in / 5 out tokens, US$0.0008
  per label, `docs/several-labels-ab.md`), about +9% on the cost: Haiku 4.5 then costs about US$0.0095 per label,
  US$0.048 per family per refill. Measured live on 17 Dec: 6,980 model tokens per label over the 3 calls. The reading
  itself is unchanged, so the accuracy numbers stand.

## Decision

Model: Claude Haiku 4.5. Why: on the same 26 test labels it made up no values, while Amazon Nova 2 Lite made up a dose on the smudged furosemide label, the one error this app must never make.
