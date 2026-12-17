---
inclusion: always
---

# Structure: where things are

## Back end (`backend/`, one code package for every Lambda)
- `handlers.py`: the Lambda handlers: `read_label`, `plan`, `ask`, `calendar`, `family` (empty and over-long input
  refused here). `breaker.py`: the circuit breaker. `calendar_echo.py`: short-lived iPhone alarm links.
- `jam_ubat/prompts.py`: every Bedrock prompt (label reading, transcription, translation, Ask Jam Ubat).
- `jam_ubat/reader.py`: reads one label (reading + a separate transcription as a double-check).
  `schema.py`: the one JSON shape for a label and its checks. `formulary.py` + `data/formulary.json`: the check
  against the MOH medicine list.
- `jam_ubat/schedule.py`: the medicine clock, fixed rules, no AI.
- `jam_ubat/chat.py`: Ask Jam Ubat and the message shown when the guardrail blocks. `translate.py`: the printed
  notes in the chosen language. `guard.py`: the light reading guardrail.
- `jam_ubat/family.py` + `whatsapp.py`: the family WhatsApp alert (off by default).

## Front end (`frontend/`, served as is)
- `index.html` (the page and its CSS), `app.js` (the app), `i18n.js` (every phrase, 6 languages with the same keys),
  `now.js`, `taken.js`, `ics.js`, `speech.js`, `tour.js`, `device.js`, `demokey.js`, `sw.js` (offline),
  `demo/` (the 5 sample labels). `config.js` is written at deploy and is not in git.

## Infrastructure, tests and tools
- `infra/template.yaml`: the whole AWS stack.
- `tests/`: unit tests. `eval/`: accuracy evals (`labels/`, `truth/`, `run_eval.py`, `score.py`), live checks
  (`live_check.py`, `guardrail_check.py`), Lab 1 tests (`lab1_*.py`, `lab1/`). `eval/real/` and `eval/results/` are
  not in git (real labels, private).
- `dev/`: the local preview (`server.py`) and its fakes. `cloud/`: a trial version outside AWS. `tools/`: helper
  scripts. `hardware/`: the medicine button (firmware and enclosure).

## Docs and specs
- `README.md` (what it is, architecture, safety, security scoping), `REDEPLOY.md` (deploy, switches, tests).
- `docs/`: course labs and evidence (`prompt-*.md` Lab 1, `model-choice.md` Lab 2, `wa-review.md` (run in Kiro; `wa-review-claude.md` is the Claude Code double-check) and
  `must-evidence.md` + `evidence/` Lab 3); `docs/finals/` is the team's finals material (not public).
- `.kiro/specs/<feature>/`: requirements.md, design.md, tasks.md. `.kiro/steering/`: these files;
  `wa-review.md` is the Well-Architected review prompt (manual).
