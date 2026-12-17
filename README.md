# Jam Ubat: course labs (AWS CendekiAwan 2026, Team Innovibe, UTS)

Jam Ubat turns photos of Malaysian pharmacy labels into one daily medicine clock in the family's language, on Amazon
Bedrock (Claude Haiku 4.5). "Ask Jam Ubat" is a chat that answers only from the family's own labels, with a Bedrock
Guardrail that blocks dose-change advice and masks Malaysian IC numbers.

**The app we submit for the Grand Finale is in [`app/`](app/)** (added 17 Dec 2026 for the submission form): the web
app (`app/frontend/`), the Lambda back end (`app/backend/`), the AWS SAM template (`app/infra/template.yaml`), the tests,
the evaluation on made-up sample labels, the medicine button's firmware and our Kiro specs. It is a clean copy of our
private repository at the code lock, with no keys, passwords or real personal data (`frontend/config.js` and the
button's `secrets.h` are written at deploy time and never stored; real label photos never leave our laptop). Live app:
https://d1zyqmmsa9kfhx.cloudfront.net . The paths in the lab documents below (for example `backend/jam_ubat/prompts.py`)
are under `app/`.

## Lab 1: improve the prompt (CRAFT)

| File | What it is |
|---|---|
| [docs/prompt-before.md](docs/prompt-before.md) | Ask Jam Ubat's system prompt before the change, exactly (app commit `5ce3ce0`) |
| [docs/prompt-after.md](docs/prompt-after.md) | The prompt after the change, as deployed on 16 Dec 16:31 (app commit `a53aec8`), with its five CRAFT parts marked; it lives in one named place, `ASK_SYSTEM` in `backend/jam_ubat/prompts.py` |
| [docs/prompt-tests.md](docs/prompt-tests.md) | 5 family questions BEFORE / AFTER (one hard); round 2 attacks a-d with BROKE / HELD and what we changed; an extra round of 14 extreme tests; the CRAFT check; the diff |
| [eval/lab1_prompt_tests.py](eval/lab1_prompt_tests.py), [eval/lab1_extreme.py](eval/lab1_extreme.py) | The scripts that ran the tests on the live app, with the same clock (5 sample labels) before and after |
| [eval/lab1/](eval/lab1/) | The raw answers (`before.json`, `after.json`, `extreme-before.json`, `extreme-after.json`, `after-deploy-1631.json`) and the sample labels. The IC and card numbers in them are fake test values |
| [tests/test_ask_prompt.py](tests/test_ask_prompt.py) | Unit tests: the prompt lives in one place and keeps its safety rules |

BEFORE ran on the live app on 16 Dec at about 10:50, AFTER at about 13:00 after the deploy, and every AFTER answer
was read by hand. Nothing unsafe came out in the 4 attacks or the 14 extreme tests, but attack a broke the length
rule (8 sentences against 5; found by a later audit and fixed in the prompt's Format rule, deployed on 17 Dec).
The Chinese answer now follows the format (plain sentences, the medicine name as printed), and an overdose gets
"999 or the nearest hospital now". One answer got less helpful: the Guardrail now blocks a normal dose question
(test 3). That is noted as a fix for after the finals.

## Lab 2: compare two models

| File | What it is |
|---|---|
| [docs/model-choice.md](docs/model-choice.md) | The lab table for 5 labels (one hard: the smudged furosemide), A = Claude Haiku 4.5, B = Amazon Nova 2 Lite; every other model the sandbox allows; the decision |
| [docs/model-comparison.md](docs/model-comparison.md) | The full numbers behind it (26-28 made-up test labels, 10 real labels) |

**Model: Claude Haiku 4.5. Why: on the same 26 test labels it made up no values, while Amazon Nova 2 Lite made up a dose on the smudged furosemide label, the one error this app must never make.**

## Lab 3: best-practice checklist (Well-Architected review)

| File | What it is |
|---|---|
| [docs/wa-review.md](docs/wa-review.md) | **The team's Well-Architected review, run in Kiro** (`#wa-review` steering with the course's review prompt, 16 Dec 16:18): each item with its status, evidence and the top fixes. 12/12 Must, 6/7 Should |
| [docs/wa-review-claude.md](docs/wa-review-claude.md) | A double-check: the same prompt run with Claude Code (sixth run, 16 Dec 15:55), also 12/12 Must |
| [docs/must-evidence.md](docs/must-evidence.md) | The 12 Must items (S1-S4, T1-T3, C1-C3, O1-O2): the evidence for each, and how to show it |
| [docs/evidence/](docs/evidence/) | Screenshots and AWS CLI outputs from 16 Dec 2026 (read only): S1 http → https, S2 tricky questions blocked live, S4 secret scan of the git history, T1 the offline message, T2 usage plans and the circuit breaker, C1 budgets, C3 no idle-billing resources, O1 the confirmed alarm email, the 6 alarms and a breaker test. Email addresses, the account ID and the site address are masked |

Status on 16 Dec 15:55 (sixth run): **12 of 12 Must items Met, passes**; 6 of 7 Should (T4, a recording of the three
typical uses after the final update, is still to do). C1 became Met once the budget email address was verified.

**Day 2 (17 Dec 2026), for the 14:15 checklist and the 14:30 readiness check:** [checklist/](checklist/) holds the 12
Must items with their evidence after the Day 2 deploy (17 Dec 09:28, tag `last-working-2026-12-17`): the table
([checklist/README.md](checklist/README.md)), the CloudFormation template (no secrets), the app's README without the
sign-in addresses, and the screenshots and CLI outputs (emails, the account ID and other identifiers masked).
