# Jam Ubat: course labs (AWS CendekiAwan 2026, Team Innovibe, UTS)

Jam Ubat turns photos of Malaysian pharmacy labels into one daily medicine clock in the family's language, on Amazon
Bedrock (Claude Haiku 4.5). "Ask Jam Ubat" is a chat that answers only from the family's own labels, with a Bedrock
Guardrail that blocks dose-change advice and masks Malaysian IC numbers.

This repository holds only the **course lab deliverables**. The app's own code stays in our private repository, so
the paths inside the documents (for example `backend/jam_ubat/prompts.py`) refer to that repository, and the scripts
here need it to run.

## Lab 1: improve the prompt (CRAFT)

| File | What it is |
|---|---|
| [docs/prompt-before.md](docs/prompt-before.md) | Ask Jam Ubat's system prompt before the change, exactly (app commit `5ce3ce0`) |
| [docs/prompt-after.md](docs/prompt-after.md) | The prompt after the change, as deployed on 16 Dec (app commit `cbdda5c`), with its five CRAFT parts marked; it lives in one named place, `ASK_SYSTEM` in `backend/jam_ubat/prompts.py` |
| [docs/prompt-tests.md](docs/prompt-tests.md) | 5 family questions BEFORE / AFTER (one hard); round 2 attacks a-d with BROKE / HELD and what we changed; an extra round of 14 extreme tests; the CRAFT check; the diff |
| [eval/lab1_prompt_tests.py](eval/lab1_prompt_tests.py), [eval/lab1_extreme.py](eval/lab1_extreme.py) | The scripts that ran the tests on the live app, with the same clock (5 sample labels) before and after |
| [eval/lab1/](eval/lab1/) | The raw answers (`before.json`, `after.json`, `extreme-before.json`, `extreme-after.json`) and the sample labels. The IC and card numbers in them are fake test values |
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

## Lab 3: best-practice checklist

| File | What it is |
|---|---|
| [docs/must-evidence.md](docs/must-evidence.md) | The 12 Must items (S1-S4, T1-T3, C1-C3, O1-O2): status, the evidence for each, and how to show it |
| [docs/evidence/](docs/evidence/) | Screenshots and outputs from the live app and the AWS console, 16 Dec 2026: S1 http → https, S2 two tricky questions blocked by the Guardrail, T1 the message when offline, O1 the confirmed alarm email + the 4 alarms, C1 the USD 20 budget. Email addresses, the account ID and the site address are masked |

The Well-Architected review (`docs/wa-review.md`) will be added here.
