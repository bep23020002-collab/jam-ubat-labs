# Design Document

## Overview

The code is already on main. This design covers how the team ships and proves it on Day 2, with no code change. Key decisions:

- Deploy the existing SAM stack with the documented commands. No `sam build` (Lambda already has boto3).
- Prove the behavior on the live stack with the files already in the repo (`eval/multi/five.jpg`, `two.jpg`), plus one new synthetic box photo for the Two_Photo_Flow.
- Spend Bedrock money only on the checks the spec lists (Requirement 7.5).
- Stop and decide on roll-back to `last-working-2026-12-16c` if any check fails (Requirements 3.4, 7.4).

## Architecture

```mermaid
flowchart LR
  P[First photo] --> R[Reading + transcription]
  P --> C[Count_Call]
  R --> M{Count > 1?}
  C --> M
  M -->|no / failed count| K[Clock as before]
  M -->|yes| H[Held: note several_labels, no Clock, no form]
  H --> V[Review_Card message in 6 languages]
```

Existing behavior (`reader.count_labels`, `COUNT_SYSTEM` in `prompts.py`, note `several_labels` in `schedule.py`). The Count_Call runs in parallel in a thread pool, uses the same Guardrail, and sees only `images[0]` (Requirement 2.7). A failed or non-number count returns 1 (Requirement 2.6).

## Components and interfaces

| Step | Command or file | Requirements |
|---|---|---|
| Pre-deploy gate | `.venv/bin/python -m unittest discover -s tests`; `sam validate --lint --template infra/template.yaml` | 1.5 |
| Deploy | `sam deploy ... --stack-name jam-ubat-bedrock-app --region ap-southeast-5 --profile sandbox` with `REDEPLOY.md` overrides | 1.1 |
| Front end | write `frontend/config.js` from stack outputs (key via `aws apigateway get-api-key`, never printed); `aws s3 sync frontend/ ... --delete --cache-control no-cache`; CloudFront invalidation "/*"; `sw.js` CACHE is `jamubat-v28` | 1.2-1.4 |
| Live multi-label | `eval/multi_label_check.py`, then the live app with `five.jpg`, `two.jpg` in en and zh, and one single label | 2.1-2.7 |
| Live checks | `eval/live_check.py`, `eval/chat_guardrail_check.py`, `eval/guardrail_check.py` | 3.1-3.4 |
| Two-photo flow | new synthetic box photo + label photo through the API, then the app | 4.1-4.4 |
| Docs | `README.md`, `docs/model-choice.md`, the pitch, `docs/several-labels-ab.md` | 5.1-5.5 |
| Final check and tag | the three Typical_Uses by hand; `git tag last-working-2026-12-17` | 6.1-6.6 |

## Data models

No change. The label JSON (`schema.py`) and the plan notes already carry `several_labels`. The only new artifact is a synthetic box photo in `eval/multi/` (fake text, no patient name or IC number). The Two_Photo_Flow sends two images: the label first, the box second.

## Error handling

- Pre-deploy gate fails: no deploy (1.5).
- A live check fails: stop, then roll back to the Rollback_Tag with the README "Roll back" steps (3.4, 7.4).
- A single label is held live: roll back (7.4).
- Count_Call fails live: the app counts one, so behavior equals Round 1. Not a roll-back trigger by itself (2.6).
- Any Typical_Use fails: no Release_Tag (6.5).
- No `git push` without asking (6.6).

## Testing strategy

Property-based testing does not fit: this is deployment, live verification and documentation, and the model's behavior is not a pure function. Strategy:

- **Unit tests** (existing, 318 on 16 Dec) as the pre-deploy gate: Requirements 1.5, 2.6, 2.7, 7.1-7.3.
- **Live smoke checks** on the real stack: Requirements 2.1-2.5 and 3.1-3.3.
- **Integration example test** for the Two_Photo_Flow, run once, with the box photo kept in the repo so it can be rerun: Requirements 4.1-4.3.
- **Manual walkthrough** of the Typical_Uses on the live page, in en and zh: Requirements 6.1-6.3.
- **Doc review** by grep for "three calls", "9%" and the tag name: Requirements 5.1-5.5.
- **Cost control:** one run of `multi_label_check.py` (about 2 photos), the three live checks, one two-photo call. No full eval re-run, since the reading requests are unchanged (7.5).

Measure to report: omitted labels on `five.jpg` 4 → 0; singles counted 1 (28/28 synthetic, from `several-labels-ab.md`).
