# Well-Architected review: Team Innovibe (UTS), Jam Ubat

Double-check, run with Claude Code using the course's review prompt (.kiro/steering/wa-review.md). The team's review, run in Kiro: `docs/wa-review.md`.

Date: 16 Dec 2026 15:55 (MYT) · Commit: HEAD of main after 331eb58 (live: tag `last-working-2026-12-16` = 0958984, deployed ~15:30) · Account: 3583…6714 (sandbox, SSO role) · Region: ap-southeast-5

App: pharmacy-label photos → a daily medicine clock. Model: Claude Haiku 4.5 (global profile) on Amazon Bedrock.
Read only: files and describe/list/get calls. Evidence files: `docs/evidence/` (16 Dec). Checks after the deploy:
live_check 19/19, guardrail_check 28/28, chat_guardrail_check PASS, circuit-breaker test OK.

## Summary
- Must items: 12 of 12 Met · Passes: Yes
- Should items: 6 of 7 Met
- Since the last review: 1 improved (C1: the budget email is verified), 0 got worse
- Live checks for 14.30: S1, S2, S3 (mentors try the app); T4 is run by the team

## Top 5 fixes
1. **T4: record three typical uses** (Should, effort S)
   - Problem: no recording yet after the final update.
   - Fix: in the 16.15–16.30 buffer, record labels → clock, "I've taken it", and Ask Jam Ubat, with the time.
2. **C5: deploy the error-log change** (Should, already Met; effort S)
   - Problem: live, an unexpected error still logs a stack trace; main logs the class name only (5adc6e8).
   - Fix: ship it with the 17 Dec deploy and run `eval/live_check.py` again.
3. **S7: write the removal date** (Should, already Met; effort S)
   - Problem: README says the sandbox credentials are removed "after the event", with no date.
   - Fix: add the lease end date to README "Safety".
4. **S2: a neutral blocked message** (Must, already Met; effort S)
   - Problem: every guardrail block shows the dose-change sentence, also for a jailbreak.
   - Fix: a shorter general line when the block is not about a dose.
5. **C1: tidy the email contacts** (Must, already Met; effort S)
   - Problem: an unused, unverified contact `contact-B` is still listed.
   - Fix: delete it in the console (User Notifications → Contacts); the verified one stays.

Also needed to pass: none.

## Safe
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| S1 | Must | Met | CloudFront `redirect-to-https`; `docs/evidence/s1-https-redirect-2026-12-16.txt` | - | same |
| S2 | Must | Met | Chat guardrail v2: PROMPT_ATTACK MEDIUM, content filters; s2-check PASS | Fix 4 | same |
| S3 | Must | Met | `handlers.py`: empty and over 500 characters → 400 | - | same |
| S4 | Must | Met | 219 commits scanned, 0 findings (`s4-secret-scan-2026-12-16.txt`) | - | same |
| S5 | Should | Met | 6 roles: own model, own guardrail, logs; breaker: public plan only | - | same |
| S6 | Should | Met | `index.html`: "AI reads the labels and can be wrong" | - | same |
| S7 | Should | Met | SSO role `AWSReservedSSO_myisb…`; 0 IAM users; README note | Fix 3 | same |

## Stable
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| T1 | Must | Met | `reader.py` BEDROCK_TIMEOUTS 3 s/10 s, 3 tries; `app.js` `api()` messages | - | same |
| T2 | Must | Met | Public 500/day, demo 300/day; breaker live, tested (`t2-usage-plans-…txt`) | - | same |
| T3 | Must | Met | Annotated tag `last-working-2026-12-16`; README "Roll back" uses it | - | same |
| T4 | Should | Missing | No recording after the final update yet | Fix 1 | same |

## Cost-controlled
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| C1 | Must | Met | 2 budgets USD 20, email alerts; contact `active` (`c1-budgets-cli-…txt`) | Fix 5 | improved |
| C2 | Must | Met | maxTokens: chat 500, reading and transcription 1500, translation 1200 | - | same |
| C3 | Must | Met | 0 WAF, EC2, NAT, RDS, ELB (`c3-billable-resources-…txt`) | - | same |
| C4 | Should | Met | `docs/model-comparison.md`: models compared, Haiku 4.5 kept, why | - | same |
| C5 | Should | Met | 6 log groups at 7 days; counts only (tested); class-only errors in main | Fix 2 | same |

## Documented
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| O1 | Must | Met | 6 alarms → `AlertTopic`, y…@gmail.com Confirmed (`o1-sns-and-breaker-…txt`); the old c***@gmail.com subscription is PendingConfirmation: it gets no alerts, can't be unsubscribed until confirmed, and SNS drops it by itself within 3 days | - | same |
| O2 | Must | Met | README: what it does, Mermaid diagram, deploy, roll back; `REDEPLOY.md` | - | same |
| O3 | Should | Met | Small clear commits; Kiro spec; all prompts in `prompts.py` | - | same |

## Unknown items: what to show us
- None. Provisioned throughput cannot be listed (sandbox: AccessDenied on `bedrock:ListProvisionedModelThroughputs`).

## Questions for the team
- C1: month to date is USD 10.59 and the forecast is above USD 20. Keep paid test runs to the ones planned?
- O1: every deploy command must pass Alvin's address as `AlertEmail`, or the subscription moves again.

## Baseline: first check, 16 Dec 09:40 (before the fixes)
A code check of commit e44b478 against the course checklist, not yet the full review prompt or the AWS account.
Result: **6 of 12 Must Met**, 1 of 7 Should (S5 not checked). Each fix since is a separate commit (History).

| ID | Level | Baseline | What was missing (fixed in) |
|---|---|---|---|
| S1 | Must | Met | - |
| S2 | Must | Partial | Guardrail on Ask only (0ce0fc5, bd89ff8) |
| S3 | Must | Met | - |
| S4 | Must | Met | - |
| S5 | Should | Unknown | Roles not checked at 09:40 |
| S6 | Should | Missing | No "AI can be wrong" notice (a2a4787) |
| S7 | Should | Partial | SSO used; no README note (e1df568) |
| T1 | Must | Missing | No Bedrock timeout or retry (0225988) |
| T2 | Must | Met | - |
| T3 | Must | Partial | Tag `finale-before` only; no README roll back (e1df568) |
| T4 | Should | Missing | Day 2 task |
| C1 | Must | Missing | No budget alert (budgets created 16 Dec afternoon) |
| C2 | Must | Met | - |
| C3 | Must | Met | - |
| C4 | Should | Met | - |
| C5 | Should | Partial | Logs kept 14 days (c9ccea0) |
| O1 | Must | Missing | Alarms sent no email (676eb28) |
| O2 | Must | Partial | No diagram picture or model reason in README (e1df568) |
| O3 | Should | Partial | No Kiro spec for Day 2 (1216d4a) |

## History
| Date | Commit | Must Met | Should Met |
|---|---|---|---|
| 16 Dec 2026 ~19:00, deploy of 61fedfe (tag last-working-2026-12-16c): WhatsApp alert on (Meta, plan B text), Today add button, When needed option, Ask notice; live files match, live_check 19/19, chat_guardrail_check PASS. Not a new review | 61fedfe (live) | 12/12 | 6/7 |
| 16 Dec 2026 16:31, deploy of a53aec8 (tag last-working-2026-12-16b): C5 class-only error logs and the S2 neutral blocked message now live; live_check 18/19 (a Tamil check-word gap; asked again 2/2 pass). Not a new review | a53aec8 (live) | 12/12 | 6/7 |
| 16 Dec 2026 15:55, sixth review (budget email verified, contact active) | main after 331eb58 (live 0958984) | 12/12 | 6/7 |
| 16 Dec 2026 15:45, fifth review (after the breaker deploy and test) | 331eb58 (live tag last-working-2026-12-16 = 0958984) | 11/12 | 6/7 |
| 16 Dec 2026 15:30, fourth review (WAF off, prompts in one file) | 0958984 (live 213fab7) | 12/12 | 6/7 |
| 16 Dec 2026 15:25, third review (after the AlertEmail fix) | f777fb5 (live 213fab7) | 11/12 | 5/7 |
| 16 Dec 2026 15:20, second review (after the 15:10 deploy) | 213fab7 | 10/12 | 5/7 |
| 16 Dec 2026 14:30, first review | 296fa91 (live cbdda5c) | 11/12 | 5/7 |
| 16 Dec 2026 09:51–11:35, fixes before it (checklist-fixes-16dec.md, 0ce0fc5, 2fdc6f4) | 0225988 … 2fdc6f4 | not scored | not scored |
| 16 Dec 2026 09:40, baseline code check (course checklist, not yet the review prompt) | e44b478 | 6/12 | 1/7 (S5 unknown) |
