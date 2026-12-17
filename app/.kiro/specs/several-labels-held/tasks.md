# Implementation Plan: several-labels-held

## Overview

Day 2 work, in order: gate, deploy, verify live, test the two-photo flow, update docs, final check and tag. No product code changes. Do not `git push` without asking.

**Changes after this spec (17 Dec, afternoon; not part of the one improvement):** Ask moved first on the Family page;
clear messages for an empty or too-long question; WhatsApp switched to Meta's approved template; fixes from Codex's
extreme review (different doses held, maximum and strength checked, Ask told the family's own times, box-photo freeze,
length limits, a broken saved clock ignored). Each with tests and live checks: `docs/finals/extreme-test-17dec.md`.
Live: tag `last-working-2026-12-17e` (`e745e4b`).

## Tasks

- [x] 1. Pre-deploy gate
  - [x] 1.1 Run `.venv/bin/python -m unittest discover -s tests` and confirm it is green
    - _Requirements: 1.5, 7.1, 7.2, 7.3_
  - [x] 1.2 Run `sam validate --lint --template infra/template.yaml` (profile sandbox, ap-southeast-5)
    - _Requirements: 1.5_
  - [x] 1.3 Confirm `frontend/sw.js` CACHE is `jamubat-v28` and the Rollback_Tag exists in git
    - _Requirements: 1.2, 7.4_

- [x] 2. Deploy main to `jam-ubat-bedrock-app`
  - [x] 2.1 Run `sam deploy` with the `REDEPLOY.md` overrides (no `sam build`)
    - _Requirements: 1.1_
  - [x] 2.2 Write `frontend/config.js` from the stack outputs without printing the API key
    - _Requirements: 1.3_
  - [x] 2.3 Sync `frontend/` to the bucket with `--delete --cache-control no-cache`, then invalidate CloudFront "/*"
    - _Requirements: 1.2, 1.4_

- [x] 3. Checkpoint: deploy finished
  - Stack update succeeded and the live page loads. Ask the user if a question comes up.

- [x] 4. Verify live
  - [x] 4.1 Run `eval/multi_label_check.py`; check `five.jpg` and `two.jpg` are held and kept off the Clock
    - Done 17 Dec ~09:40 through the live API instead (the script itself needs an SSO login that had expired): five 5, two 2, both held (`docs/evidence/several-labels-live-2026-12-17.txt`)
    - _Requirements: 2.1, 2.2, 2.7_
  - [x] 4.2 In the live app, check the Several_Labels_Message in English and Chinese for `five.jpg` and `two.jpg`
    - Done 17 Dec 09:54 on Alvin's iPhone (live app): the Chinese message on a held photo (「这张照片里有好几张标签，只读了其中一张，没有放进药钟：请每张标签各拍一张照片」). English: the same card; the string in all 6 languages is checked by the tests; seen again in the rehearsal with five.jpg.
    - _Requirements: 2.3, 2.4_
  - [x] 4.3 In the live app, check one single label still goes on the Clock
    - Done 17 Dec: sample label 1 counted 1, scheduled, on the Clock (live API)
    - _Requirements: 2.5, 7.1_
  - [x] 4.4 Run `eval/live_check.py`, `eval/chat_guardrail_check.py` and `eval/guardrail_check.py`
    - Done 17 Dec: 19/19, PASS, 28/28 not blocked (5.0 text units per label)
    - _Requirements: 3.1, 3.2, 3.3_
  - [x] 4.5 If any check fails or a single label is held, stop and decide on the roll-back (README "Roll back")
    - Nothing failed, no single label held: no roll-back
    - _Requirements: 3.4, 7.4_

- [x] 5. Checkpoint: live checks
  - All checks pass, or the roll-back decision is recorded. Ask the user if a question comes up.

- [x] 6. Test the label + medicine box two-photo flow
  - [x] 6.1 Make a synthetic box photo in `eval/multi/` with fake text only
    - Done 17 Dec: `eval/multi/box-amlodipine.jpg` (made-up maker, marked SAMPLE, no directions)
    - _Requirements: 4.1, 4.4_
  - [x] 6.2 Submit the label then the box as one flow on Bedrock; confirm count 1, not held, medicine on the Clock
    - Done 17 Dec ~09:38 on the live API (sample label 2 + the box): count 1, not held, AMLODIPINE on the clock (morning);
      `docs/several-labels-ab.md`
    - _Requirements: 4.2, 4.3_

- [x] 7. Update the docs
  - [x] 7.1 Update `README.md`: three Bedrock calls per label, cost about +9%, "Roll back" names `last-working-2026-12-16c`
    - Done 17 Dec: "What it does", both diagrams, the data table, guardrail 5.0 units per label (measured); Roll back:
      `last-working-2026-12-17` (current) and `last-working-2026-12-16c` (before the several-labels change)
    - _Requirements: 5.1, 5.3, 5.4_
  - [x] 7.2 Update `docs/model-choice.md`: three calls per label, cost about +9%
    - Done 17 Dec, with the live 6,980 model tokens per label
    - _Requirements: 5.2, 5.3_
  - [x] 7.3 Update the pitch cost figures (about US$0.0008 more per label)
    - _Requirements: 5.3_
  - [x] 7.4 Add the live results to `docs/several-labels-ab.md`: omitted 4 → 0, 28/28 singles, two-photo flow result
    - Done 17 Dec (live table, 4 → 0, 28/28, tokens and guardrail units); the two-photo flow waits for task 6
    - _Requirements: 5.5_

- [x] 8. Final check and tag
  - [x] 8.1 Run the three Typical_Uses on the live app: labels → Clock, "I've taken it" twice ("already taken"), Ask (answer and dose-change refusal)
    - _Requirements: 6.1, 6.2, 6.3_
  - [x] 8.2 Commit the docs and the box photo; if all three work, tag `last-working-2026-12-17`; do not push without asking
    - _Requirements: 6.4, 6.5, 6.6_

- [ ] 9. Real-bag false positive (blister strip): known issue, fix after the finale (see `docs/several-labels-ab.md`, "Known issues")
  - A same-medicine blister strip in the bag is counted as a second label (prednisolone held on live). Prompt-only
    attempts v1-v3 did not pass every gate (17 Dec); kept live, no deploy. Fix: the count call lists medicine names and
    the code merges the same name; rerun the gates (five, two, the real bags, 28 singles, label + box).

## Task Dependency Graph

```json
{
"waves": [
  { "id": 0, "tasks": ["1.1", "1.2", "1.3"] },
  { "id": 1, "tasks": ["2.1"] },
  { "id": 2, "tasks": ["2.2"] },
  { "id": 3, "tasks": ["2.3"] },
  { "id": 4, "tasks": ["3"] },
  { "id": 5, "tasks": ["4.1", "4.2", "4.3", "4.4", "6.1"] },
  { "id": 6, "tasks": ["4.5", "6.2"] },
  { "id": 7, "tasks": ["5"] },
  { "id": 8, "tasks": ["7.1", "7.2", "7.3", "7.4"] },
  { "id": 9, "tasks": ["8.1"] },
  { "id": 10, "tasks": ["8.2"] }
]
}
```
