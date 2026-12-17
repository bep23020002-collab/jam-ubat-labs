# Requirements Document

## Introduction

Round 1 judges asked Jam Ubat to be tested on more real labels. Families photograph all the medicine bags in one photo. On 16 Dec, with the made-up sample labels, five labels in one photo gave one medicine on the Clock and four lost without a word.

The fix is on main (`12a2b94`, `ed09d94`, `0cf6069`, `bc2dfd5`) and is not deployed. A third, short Bedrock call counts the labels in the first photo. When it counts more than one, the medicine that was read is held and the Review Card tells the Family Member to photograph each label separately.

This spec covers the Day 2 work (17 Dec; build sprints 10:15-14:30, lock 16:30): deploy, live verification, the two-photo flow test, doc updates, and the final check and tag. It changes no code.

The measure: on the five-label photo, labels silently omitted go from 4 to 0 (held for retaking).

## Glossary

- **Jam_Ubat**: the deployed app (front end, API and Lambda back end) in stack `jam-ubat-bedrock-app`, region ap-southeast-5.
- **Family_Member**: the person who photographs the labels and sets up the Clock.
- **Clock**: the daily medicine plan built by fixed rules.
- **Review_Card**: the screen where the Family_Member checks what was read.
- **Count_Call**: the third Bedrock call that counts the medicine labels in the first photo, run in parallel with the reading, behind the same Bedrock Guardrail.
- **Held_Medicine**: a medicine that was read but is kept off the Clock because its photo shows several labels.
- **Several_Labels_Message**: "This photo shows several labels, so only one was read and it is not on the clock: take one photo of each label." Shown in the chosen language (6 languages).
- **Multi_Photos**: `eval/multi/five.jpg` (five labels) and `eval/multi/two.jpg` (two labels).
- **Two_Photo_Flow**: a label photo followed by a photo of the box of the same medicine.
- **Rollback_Tag**: git tag `last-working-2026-12-16c`.
- **Release_Tag**: git tag `last-working-2026-12-17`.
- **Typical_Uses**: (1) labels to Clock, (2) "I've taken it", (3) Ask Jam Ubat.

## Requirements

### Requirement 1: Deploy main

**User Story:** As a Family_Member, I want the several-labels fix live, so that labels are no longer dropped silently.

#### Acceptance Criteria

1. WHEN the deploy runs, THE Jam_Ubat SHALL be updated from main (backend and frontend) in stack `jam-ubat-bedrock-app`, region ap-southeast-5, profile sandbox, without `sam build`.
2. WHEN the deploy runs, THE Jam_Ubat SHALL serve the front end with service worker cache `jamubat-v28`.
3. THE deploy SHALL write `frontend/config.js` from the stack outputs without printing the API key.
4. WHEN the front end is synced, THE deploy SHALL invalidate CloudFront path "/*".
5. IF `sam validate --lint` or the unit tests fail before the deploy, THEN THE deploy SHALL NOT proceed.

### Requirement 2: Hold several labels live

**User Story:** As a Family_Member, I want a photo of several labels held with a clear reason, so that I know to retake one photo per label.

#### Acceptance Criteria

1. WHEN `five.jpg` is submitted to the live Jam_Ubat, THE Jam_Ubat SHALL hold the medicine that was read and keep it off the Clock.
2. WHEN `two.jpg` is submitted to the live Jam_Ubat, THE Jam_Ubat SHALL hold the medicine that was read and keep it off the Clock.
3. WHEN a medicine is held, THE Review_Card SHALL show the Several_Labels_Message in English.
4. WHEN a medicine is held and the language is Chinese, THE Review_Card SHALL show the Several_Labels_Message in Chinese.
5. WHEN a single-label photo is submitted, THE Jam_Ubat SHALL count one label and put the medicine on the Clock as before.
6. IF the Count_Call fails or returns a non-number, THEN THE Jam_Ubat SHALL count one label.
7. THE Jam_Ubat SHALL send the Count_Call only for the first photo of a medicine.

### Requirement 3: Live checks pass

**User Story:** As the team, I want the existing live checks to pass after the deploy, so that nothing else broke.

#### Acceptance Criteria

1. WHEN the deploy finishes, THE team SHALL run `eval/live_check.py` and it SHALL pass.
2. WHEN the deploy finishes, THE team SHALL run `eval/chat_guardrail_check.py` and it SHALL pass.
3. WHEN the deploy finishes, THE team SHALL run `eval/guardrail_check.py` and it SHALL pass.
4. IF a check fails, THEN THE team SHALL stop and decide on the roll-back to the Rollback_Tag before continuing.

### Requirement 4: Two-photo flow

**User Story:** As a Family_Member, I want a label plus its box to be read as one medicine, so that a normal two-photo upload is not held by mistake.

#### Acceptance Criteria

1. WHEN a synthetic box photo exists, THE team SHALL submit a label photo and that box photo as one Two_Photo_Flow on Bedrock.
2. WHEN the Two_Photo_Flow is submitted, THE Jam_Ubat SHALL count one label and SHALL NOT hold the medicine.
3. WHEN the Two_Photo_Flow is submitted, THE Jam_Ubat SHALL put the medicine on the Clock.
4. THE team SHALL keep the synthetic box photo free of any real patient name or IC number.

### Requirement 5: Docs and cost figures

**User Story:** As a judge or reader, I want the docs to show the true cost and call count, so that the figures match the app.

#### Acceptance Criteria

1. THE README SHALL state three Bedrock calls per label.
2. THE `docs/model-choice.md` file SHALL state three Bedrock calls per label.
3. THE README, `docs/model-choice.md` and the pitch SHALL state the cost per label as about 9% higher (about US$0.0008 more).
4. THE README "Roll back" section SHALL name the Rollback_Tag.
5. WHEN the checks pass, THE docs SHALL record the Round 1 weakness, the one measure (omitted labels 4 to 0) and the 28/28 single-label count.

### Requirement 6: Typical uses and tag

**User Story:** As the team, I want proof that the Typical_Uses still work, so that we lock a safe version.

#### Acceptance Criteria

1. WHEN the live checks pass, THE team SHALL run Typical_Use 1 (labels to Clock), and the Clock SHALL be built in the chosen language.
2. WHEN Typical_Use 2 runs, THE Jam_Ubat SHALL record the first tap on "I've taken it" and SHALL show "already taken" on the second tap.
3. WHEN Typical_Use 3 runs, THE Jam_Ubat SHALL answer a label question from the labels and SHALL refuse a dose-change question.
4. WHEN all three Typical_Uses work, THE team SHALL create the Release_Tag.
5. IF any Typical_Use fails, THEN THE team SHALL NOT create the Release_Tag.
6. THE team SHALL NOT run `git push` without asking.

### Requirement 7: Safety rules and roll-back

**User Story:** As a Family_Member, I want the safety rules kept, so that the fix never puts a guessed dose on the Clock.

#### Acceptance Criteria

1. THE Jam_Ubat SHALL keep every Held_Medicine off the Clock and SHALL show no fill-in form for it.
2. THE Jam_Ubat SHALL NOT change the reading prompt, the transcription prompt or the `record_label` tool.
3. THE Jam_Ubat SHALL keep the Clock built by fixed rules, not by AI.
4. IF a single label is held live, THEN THE team SHALL roll back to the Rollback_Tag using the README "Roll back" steps.
5. WHEN the team runs live checks that call Bedrock, THE team SHALL run only those listed in this spec, to keep the cost low.
