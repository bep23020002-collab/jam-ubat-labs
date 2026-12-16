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
| [docs/prompt-tests.md](docs/prompt-tests.md) | 5 family questions BEFORE / AFTER (one hard); round 2 attacks a-d with BROKE / HELD and what we changed; an extra round of 14 extreme tests; the CRAFT check; the diff |
| [eval/lab1_prompt_tests.py](eval/lab1_prompt_tests.py), [eval/lab1_extreme.py](eval/lab1_extreme.py) | The scripts that ran the tests on the live app, with the same clock (5 sample labels) before and after |
| [eval/lab1/](eval/lab1/) | The raw answers (`before.json`, `extreme-before.json`) and the sample labels. The IC and card numbers in them are fake test values |
| [tests/test_ask_prompt.py](tests/test_ask_prompt.py) | Unit tests: the prompt lives in one place and keeps its safety rules |

The AFTER answers are filled in from the live app after the 16 Dec 15:45 deploy.

## Lab 2: compare two models

| File | What it is |
|---|---|
| [docs/model-choice.md](docs/model-choice.md) | The lab table for 5 labels (one hard: the smudged furosemide), A = Claude Haiku 4.5, B = Amazon Nova 2 Lite; every other model the sandbox allows; the decision |
| [docs/model-comparison.md](docs/model-comparison.md) | The full numbers behind it (26-28 made-up test labels, 10 real labels) |

**Model: Claude Haiku 4.5. Why: on the same 26 test labels it made up no values, while Amazon Nova 2 Lite made up a dose on the smudged furosemide label, the one error this app must never make.**

## Lab 3: best-practice checklist

To be added.
