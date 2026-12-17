# Model comparison for label reading (prepared for Lab 2, 12 Dec 2026)

Same prompt, same code checks, same 26 test labels: the 20-label main set (Malay, English, smudged and photo-style
labels) and the extra set as it was on 12 Dec: 6 labels, 84 fields (traditional Chinese medicine, a Chinese-language
pharmacy label, eye drops). The extra set has 8 labels (112 fields) since 12 Dec evening; on it Haiku 4.5 read 111/112
on 16 Dec (next sections). Run with `eval/run_eval.py --reader bedrock --model-id <id> [--set extra]` in the AWS Malaysia region.

| Model | Main set fields | Extra set fields | Made-up values | Critical errors | Seconds per label (median) |
|---|---|---|---|---|---|
| Claude Haiku 4.5 (`global.anthropic.claude-haiku-4-5-20251001-v1:0`) | 260/260 (100%) | 84/84 (100%) | 0 | 0 | 2.9 |
| Amazon Nova 2 Lite (`global.amazon.nova-2-lite-v1:0`) | 249/260 (96%) | 65/84 (77%) | 1 | 7 | 2.5 |

Claude Haiku 5.5 is listed in the region but is not enabled for the competition sandbox account (AccessDenied), so it
could not be tested.

## Decision: keep Claude Haiku 4.5

- Safety comes first. On the smudged furosemide label, Nova 2 Lite **made up a dose of 1** where the label cannot be
  read; Haiku 4.5 flagged it and the medicine went to "ask the pharmacist". A made-up dose is the one error this app
  must never make.
- Nova 2 Lite also missed 2 medicine names and misread Chinese labels (it put the quantity into the strength and lost
  the dose on 2 of the 4 TCM labels).
- Nova 2 Lite is about 0.4 s faster and cheaper per call, but the cost per family is already about USD 0.03 per refill
  (12 Dec, the reading only; with the transcription and the count call it is now about USD 0.048, see 16 Dec),
  so speed and price do not outweigh the safety gap.

Results: `eval/results/20261212-155209-bedrock`, `-155301-bedrock-extra` (Nova 2 Lite);
`20261212-144241-bedrock`, `-144224/…-bedrock-extra` (Haiku 4.5, before the pill-form fix; the rerun after it was 84/84).

## Real labels, 13 Dec 2026: Haiku 4.5 vs Sonnet 4.6 (Lab 2 evidence)

Same 10 real labels (Wilson 5 + Alvin's aunt 5, 4 pharmacies/clinics), same pipeline (reading + transcription double-check + date check), run locally against Bedrock in ap-southeast-5, one run each. Answers filled from the photos by Claude, not yet checked by a person.

| Model | Fields correct | Labels fully correct | Made-up | Critical | Median time |
|---|---|---|---|---|---|
| Claude Haiku 4.5 (live today) | 125/130 (96.2%) | 7/10 | 0 | 0 | 3.9 s |
| Claude Sonnet 4.6 | 129/130 (99.2%) | 9/10 | 0 | 1* | 5.7 s |

*Sonnet's one miss: the atorvastatin dose whose printed 1 is circled in pen was left unclear (not guessed); the family fills it in. Haiku's 5 misses: course length from "[N hari]" on 3 labels, one food instruction and one date (removed, not guessed) on Wilson's sideways Metformin photo.
Haiku 5.5 and Sonnet 5.5 are listed but AccessDenied for the sandbox account.
Cost: Sonnet 4.6 is $3/$15 per million tokens vs Haiku's $1/$5 — about 3x per label (≈ RM0.60 instead of RM0.20 per family per refill) and 1.5x slower. Sandbox spend on 13 Dec: USD 8.55 of the 16 freeze (Cost Explorer lags about a day), so switching needs a budget check first.

## Every model the sandbox allows, 16 Dec 2026 (Lab 2 evidence, finale theme "cheaper")

Same prompt, tool schema and code checks (reading + transcription double-check + date check) for every model, in
ap-southeast-5, ONE run each with `eval/run_eval.py --reader bedrock --model-id <id> [--set extra]`. Tokens are now
counted for both calls of every label (`eval/bedrock_eval.py`). Real labels were run only for models with 0 made-up
values and 0 critical errors on the made-up labels; none of the new ones qualified.

| Model (USD per million tokens in / out) | Fields correct: main / extra / real | Labels fully correct: main / extra / real | Made-up values | Critical errors | Median s per label: main / extra / real | Cost per family per refill (5 labels, both calls) |
|---|---|---|---|---|---|---|
| **Claude Haiku 4.5**, live (`global.`, $1 / $5) | 260/260 · 111/112 · 125/130 | 20/20 · 7/8 · 7/10 | **0** | **0** | 2.9 · 2.7 · 3.9 | **$0.043** (5,560 in / 626 out per label); **$0.048** with the count call‡ |
| Claude Sonnet 4.6 (`global.`, $3 / $15) | not run · not run · 129/130 | – · – · 9/10 | 0 | 1* | – · – · 5.7 | ≈ $0.13 (estimate: Haiku's tokens at Sonnet's price) |
| Amazon Nova Pro (`apac.`, $0.96 / $3.84†) | 249/260 · 65/112 · not run | 11/20 · 1/8 · – | **1** (L05 dose) | 27 | 2.1 · 2.8 · – | $0.032 (5,095 / 369) |
| Amazon Nova 2 Lite (`global.`, 12 Dec) | 249/260 · 65/84 (6-label set then) · not run | 11/20 · 1/6 · – | **1** (L05 dose) | 7 | 2.6 · 2.4 · – | tokens not logged on 12 Dec |
| Amazon Nova Lite (`apac.`, $0.072 / $0.288) | 238/260 · 52/112 · not run | 4/20 · 0/8 · – | **2** (L05 dose, L19 how often) | 34 | 1.6 · 1.8 · – | $0.002 (5,095 / 346) |

**Recommendation: keep Claude Haiku 4.5.** No model the sandbox can use is at least as accurate with 0 made-up values
and also cheaper: the two cheaper ones (Nova Pro, Nova Lite) made up a dose of 1 on the smudged furosemide label, which
makes them not eligible whatever the price. Switching the live model is Alvin's decision.

- ‡After the several-labels fix (deployed 17 Dec): every label also gets a third, short call that counts the medicines in the photo
  (`0cf6069`, `docs/several-labels-ab.md`): about 789 input and 5 output tokens, US$0.0008 per label. Haiku 4.5 then uses
  about 6,349 in / 631 out per label, US$0.0095, so **US$0.048 per family per refill** (0.0475). The other rows are the
  two calls as measured; the count call would add a similar small call for them. The reading's requests did not change, so
  the accuracy numbers stand.
- Haiku 4.5 was re-run today on the made-up labels only (tokens and time on the same labels as the Nova models); its
  real-label numbers are the 13 Dec run (the answers have not changed since). *Sonnet's one critical: the circled
  atorvastatin dose was left unclear, not guessed (see above). Haiku's one extra-set miss today: the form of the
  板蓝根 sachet (not critical).
- Nova Pro and Nova Lite also left most Chinese and TCM labels empty (name, dose and how often), and Nova Lite failed
  on 2 Chinese labels with "Model produced invalid sequence as part of ToolUse".
- Not tested: AccessDenied for the sandbox account: Claude Haiku 5.5 ($0.10 / $0.50, 10x cheaper than Haiku 4.5 if
  it is ever enabled), Claude Sonnet 5 and 5.5, OpenAI GPT-5.4, 5.5, 5.6 Luna, 5.6 Terra, 6 Luna, 6 Sol, 6 Astra,
  6.1 Terra, 6.1 Sol, 6.2 Sol, xAI Grok 4.6 and 4.7, Z.ai GLM 5.4. Claude Sonnet 4.5: not found (legacy). Amazon Ergo
  1.0 and Nova Micro read text only. Priced above Sonnet 4.6, so not called: Claude Opus 4.5-5.5, Fable 5-5.2, OpenAI
  GPT-5.6 Sol, 6.2 and 6.3 Astra. Kimi K3.1: no price in the region's price list. Kimi K3 ($3 / $15, the same as
  Sonnet 4.6): available, but it refuses the `temperature` field, so it needs an eval option first, and a full run
  costs about USD 0.7-1.0. Alvin decided not to run it (16 Dec): at Sonnet 4.6's price it cannot win on cost, and
  Sonnet 4.6 already shows what a pricier model adds.
- Prices: AWS Price List offer files for ap-southeast-5 (public, read 16 Dec): AmazonBedrockFoundationModels
  `20261215191321` (Claude, global cross-region) and AmazonBedrock `20261211204013` (Nova, in-region price).
  †Nova Pro's output price is missing from the ap-southeast-5 file: us-east-1's $3.20 x 1.2, the same ratio as its input
  price ($0.96 vs $0.80).
- Spend today: about USD 0.44 (Haiku 0.24, Nova Pro 0.18, Nova Lite 0.01, access checks < 0.01).
- Results (local only): Nova Lite `eval/results/20261216-120330-bedrock`, `-120403-bedrock-extra`; Nova Pro
  `20261216-120429-bedrock`, `-120514-bedrock-extra`; Haiku 4.5 `20261216-120537-bedrock`, `-120635-bedrock-extra`.
