# Several labels in one photo: before and after on Bedrock (16 Dec 2026, evening)

**Problem** (a live test, 16 Dec): five sample labels in ONE photo. The live app read METFORMIN, put it on the clock and
dropped the other four without a word, so a family could think all five were on the clock.

**Fix** `12a2b94`, `ed09d94`, `0cf6069`; **live since 17 Dec 2026 09:28 MYT** (deploy of `4d3ee04`, tag
`last-working-2026-12-17`; results below). A third, short Bedrock call counts the medicines in
the photo (`reader.count_labels`, `COUNT_SYSTEM` in `prompts.py`): first photo only (a second photo is the box of the
same medicine), the same guardrail as the other calls, run in parallel with the reading. More than one: the medicine
that was read is held (status check, note `several_labels`), never on the clock, no fill-in form, and the review card
says in the chosen language (6 languages): "This photo shows several labels, so only one was read and it is not on the
clock: take one photo of each label." A failed or non-number count counts one, as before the fix.

## Results (Claude Haiku 4.5, global inference profile, ap-southeast-5; synthetic labels only)

| Test | Before (old code) | After (final code) |
|---|---|---|
| `eval/multi/five.jpg` (all 5 sample labels) | METFORMIN on the clock, 4 dropped, no warning | counted 5, held with the reason |
| `eval/multi/two.jpg` (samples 2 and 3) | AMLODIPINE on the clock, 1 dropped, no warning | counted 2, held with the reason |
| Synthetic main set, 20 labels | 260/260 (12:05 run today) | reading unchanged (see below); count = 1 on 20/20 |
| Synthetic extra set, 8 labels | 111/112 (12:05 run today) | reading unchanged; count = 1 on 8/8 |

The reading's request is byte-identical to before: `READ_LABEL_SYSTEM`, `TRANSCRIBE_SYSTEM` and the `record_label` schema
were compared with `12a2b94^` (the code before the fix). So the reading's 260/260 and 111/112 stand; what is new is only
the count, which said 1 on all 28 one-label photos (none would be held by mistake).

**First try, dropped:** a `labels_in_photo` field on `record_label` plus prompt rule 15 (`12a2b94`). Main 259/260, extra
111/112, both multi-label photos held, all 28 single labels counted 1. But L15-prednisolone ("OM PC x 7 days") was read as
twice a day in 4 of 4 runs (old code: 3 of 3 right); the existing guard caught it (the copied text says 1), so it went to
"ask the pharmacist", not to the clock. With the count only in the tool's description and the prompt unchanged: 3 of 3
still wrong. So the count moved to its own call (`0cf6069`).

## Live, after the deploy (17 Dec 09:28, `4d3ee04`)

Checked ~09:40 through the deployed API (POST /read-label, then POST /plan), made-up sample labels only
(`docs/evidence/several-labels-live-2026-12-17.txt`, commit `7cb7223`):

| Photo | Counted | Status | On the clock |
|---|---|---|---|
| `eval/multi/five.jpg` | 5 | held ("several labels", shown with the reason) | no |
| `eval/multi/two.jpg` | 2 | held | no |
| `frontend/demo/label-1.jpg` (one label) | 1 | scheduled | yes |

- Medicines silently left off the clock in the five-label photo: **4 before, 0 after** (held with the reason, and the
  family is asked for one photo per label). The 28 one-label synthetic photos counted 1 (28/28, 16 Dec night).
- **Label + box (two-photo flow), 17 Dec ~09:38, live API, one run:** the AMLODIPINE sample label
  (`frontend/demo/label-2.jpg`) with a made-up box front (`eval/multi/box-amlodipine.jpg`: fake maker, "SAMPLE · NOT A
  REAL PRODUCT", no directions), sent as ONE medicine like the page's second photo. Counted 1, **not held**: AMLODIPINE
  5mg, 1 tablet once a day, morning, on the clock; nothing unclear, no problems. 3 calls, 8,093 in / 813 out tokens,
  5 guardrail units, 6.8 s, about US$0.013. So a label followed by its box is not held by mistake.
- Same deploy: `guardrail_check` 28/28 made-up labels not blocked, `live_check` 19/19, chat guardrail check PASS.
- Measured per label on the live app: **6,980 model tokens over the 3 calls** (reading, double-check, count), 3.1 s;
  guardrail **5.0 text units = US$0.00075** and 675 ms.

## Cost

- The count call: about 789 input and 5 output tokens per one-label photo, about US$0.0008, about +9% on a label's
  reading and transcription (about US$0.009).
- The 16 Dec night tests: about US$0.48 in 120 calls (the before/after multi-label runs, the first try's full main and extra
  runs, 9 extra reads of L15, the final multi-label run and the 28 counts).

## Known issues (17 Dec, real bags)

Found with real KPJ Sibu dispensing bags (photos kept only in the git-ignored `eval/real/`; no names here). None is
changed today: the rule was "deploy only if every gate passes", and one did not.

**(a) A blister strip of the same medicine can be counted as a second label.** A clear zip bag with ONE label
(PREDNISOLONE 5MG) and the medicine's own strip inside (the maker's name printed on the foil) was counted 2 and held:
live 2 of 2; on Bedrock with the live count prompt 2, 2. A NURTEC (rimegepant) label photographed close up over its strip:
live 3 of 3 held; Bedrock 2, 2. It fails safe: nothing goes on the clock wrongly, and the card asks for one photo of each
label (the label alone then passes). Prompt-only attempts on Bedrock, 17 Dec ~10:20 (`eval/results/20261217-10*`,
about US$0.20; each gate 3 runs):
- v1 "count different medicines; packaging is the same medicine": prednisolone still 2; five.jpg answered "5" followed
  by words, which the code takes as no number (counts 1), so five.jpg would no longer be held. Failed.
- v2 "count the pharmacy labels; packaging is not a label; the whole reply is one number": five 5/5/5, two 2/2/2,
  NURTEC bag 1/1/1, NURTEC close-up 1/1/1 (read as RIMEGEPANT, when needed, status as_needed), 28 singles 1, label + box
  1. Prednisolone still 2, 2, 2. Failed on that gate only.
- v3 "different medicine names; the same name on a label and its strip is one": prednisolone still 2, 2, 2.
- Asked to list what it counted (printing only the kinds), the model named a pharmacy label and a blister strip, both
  PREDNISOLONE: it sees the same medicine and still counts two.

Fix after the finale: the count call lists the medicine names it sees and the code merges the same name (a maker's
prefix on the foil ignored); then rerun these gates.

**(b) A warning shown that was not ticked.** A handwritten KPJ form label (drug name handwritten) was rightly held as
unreadable, but the app showed "may cause drowsiness" from the form's printed warning list although that box was NOT
ticked. Fix after the finale: copy a printed warning only when it is marked (ticked or circled) on a form label.

**(c) "1 a day" can be filled in for a label that says WHEN NECESSARY.** When a reading misses "when needed" and the
how-often is unclear, the fill-in list starts with "1 time a day". It already offers "When needed (no reminder)" and
"When needed, at most N a day" (live since 17 Dec 09:28), but a family could still pick "1 time a day". This may be how a
clock seen on 17 Dec ~09:57 had NURTEC daily at 08:00 (not reproduced: the readings since all say when needed). After the
finale: when the copied words say when needed (WHEN NECESSARY, jika perlu, PRN), put the when-needed choice first, or
show a hint.
**Fixed in the app on 17 Dec (~14:35):** when the copied dose, how-often or time words say when needed (WHEN NECESSARY,
when needed, PRN, jika/bila perlu, jika sakit, kung kailangan, 需要时, 必要时), the fill-in list offers only the when-needed
choices (no reminder), never a daily schedule. tests/test_when_needed_form.py runs the app's own word list in node.

## Not done

- A full re-run of the main and extra sets with the final code (about US$0.26): not needed for the reading, whose
  requests are unchanged; it can be run on request (`eval/run_eval.py`, both sets).

Run again: `.venv/bin/python eval/multi_label_check.py --model-id global.anthropic.claude-haiku-4-5-20251001-v1:0`
(add `--singles` for the 28 counts). Raw results: `eval/results/20261216-20*` (not in git).
