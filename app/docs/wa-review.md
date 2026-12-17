# Well-Architected review: Team Innovibe (UTS), Jam Ubat
Run by Kiro with `.kiro/steering/wa-review.md` (`#wa-review`, 16 Dec 16:18). This is the team's review for Lab 3; a double-check run with Claude Code on the same prompt: `docs/wa-review-claude.md`.
Date: 16 Dec 2026 16:18 (MYT) · Commit: 295888b (live: tag `last-working-2026-12-16` = 0958984) · Account: 3583****6714 (sandbox, SSO role) · Region: ap-southeast-5
App: pharmacy-label photos → a daily medicine clock. Model: Claude Haiku 4.5 (global profile) on Amazon Bedrock.
Read only: files, `git log`, and describe/list/get calls. No app request, no model call, no tests run. The repository and the account match (stack `jam-ubat-bedrock-app`).

## Summary
- Must items: 12 of 12 Met · Passes: Yes
- Should items: 6 of 7 Met (T4 is Partial)
- Since the last review: 1 improved (T4: Missing → Partial), 0 got worse
- Live checks for 14.30: S1, S2, S3 (mentors try the app); T4 is run by the team

## Top 5 fixes
1. **T4: repeat the three typical uses after the final deploy** (Should, effort S)
   - Problem: the 16 Dec 16:10 recording is of the old version. The checklist asks for one after the final update.
   - Fix: in the 16.15–16.30 buffer, record labels → clock, "I've taken it", and Ask Jam Ubat, with the time.
2. **O1: clear the unconfirmed email** (Must, already Met; effort S)
   - Problem: `c***@gmail.com` is still `PendingConfirmation` on AlertTopic. It gets no alerts.
   - Fix: ask that person to click "Confirm subscription", or delete the subscription. The confirmed `y***@gmail.com` stays.
3. **C5: deploy the error-log change** (Should, already Met; effort S)
   - Problem: live code can still log a stack trace on an unexpected error. `main` logs the class name only (5adc6e8).
   - Fix: ship it with the final deploy, then run `eval/live_check.py`.
4. **S7: write the removal date** (Should, already Met; effort S)
   - Problem: README says the account is removed "after the event", with no date.
   - Fix: add the lease end date to README "Safety".
5. **S2: a neutral blocked message** (Must, already Met; effort S)
   - Problem: a guardrail block shows the dose-change sentence, also for a jailbreak.
   - Fix: show a short general line when the block is not about a dose.

Also needed to pass: none.

## Safe
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| S1 | Must | Met | CloudFront d1zyqmmsa9kfhx.cloudfront.net, `redirect-to-https` | - | same |
| S2 | Must | Met | Ask guardrail v2 and read guardrail v1 exist; both passed in code | Fix 5 | same |
| S3 | Must | Met | `handlers.py`: empty or over 500 characters → `BadRequest` | - | same |
| S4 | Must | Met | 228 commits scanned, 0 key patterns; config.js, secrets.h, .env ignored | - | same |
| S5 | Should | Met | Bedrock actions scoped to own model and guardrail; no Admin/FullAccess | - | same |
| S6 | Should | Met | `index.html:546` "AI reads the labels and can be wrong" | - | same |
| S7 | Should | Met | SSO role; 0 IAM users; README lines 100, 127 | Fix 4 | same |

S2 detail: Ask guardrail has PROMPT_ATTACK MEDIUM, 5 content filters and the DoseChangeAdvice topic. Read guardrail has 5 content filters (no prompt-attack filter, by design: it checks label text). Lambda environment shows both IDs and versions set.

## Stable
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| T1 | Must | Met | `reader.py` 3 s connect, 10 s read, 3 tries; 504 "took too long" message | - | same |
| T2 | Must | Met | Stage throttle 10/s burst 20; usage plans 2/s, 500 and 300 a day | - | same |
| T3 | Must | Met | Annotated tag `last-working-2026-12-16`; README "Roll back" lines 108-115 | - | same |
| T4 | Should | Partial | `docs/evidence/t4-three-typical-uses-2026-12-16.md` (GIF, 16:10), before final | Fix 1 | improved |

## Cost-controlled
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| C1 | Must | Met | Budget `jam-ubat-monthly-usd20`: USD 20, email at 50%, 80%, forecast 100% | - | same |
| C2 | Must | Met | maxTokens set: chat 500, reading 1500 (`chat.py:70`, `reader.py:78`) | - | same |
| C3 | Must | Met | 0 EC2, NAT, ELB, RDS, DynamoDB, WAF ACLs; CloudFront and Lambda only | - | same |
| C4 | Should | Met | `docs/model-choice.md` and `docs/model-comparison.md` | - | same |
| C5 | Should | Met | 6 log groups at 7 days; logs hold counts only | Fix 3 | same |

## Documented
| ID | Level | Status | Evidence | Fix | Since last |
|---|---|---|---|---|---|
| O1 | Must | Met | 6 alarms → AlertTopic; `y***@gmail.com` confirmed; one more pending | Fix 2 | same |
| O2 | Must | Met | README: purpose, Mermaid diagram (line 44), roll back; `REDEPLOY.md` | - | same |
| O3 | Should | Met | 228 small commits; `prompts.py`; 3 specs in `.kiro/specs/` | - | same |

## Unknown items: what to show us
- C3: provisioned throughput cannot be listed from here. The sandbox role may lack `bedrock:ListProvisionedModelThroughputs`, and I did not call it. Earlier evidence says none exists (`c3-billable-resources-2026-12-16.txt`).
- C1: I could not read whether the budget email contact is verified. Show the contact page, or keep `c1-budgets-cli-2026-12-16.txt` as proof.
- T1: show the live error message (`t1-offline-message-live-2026-12-16.png` exists).

## Questions for the team
- O1: who is `c***@gmail.com`, and should that address get alerts?
- C1: month to date is USD 10.59 of 20. Are the remaining paid test runs planned?
- T3: after the final deploy, will you move the tag `last-working-…` to the new version?

## History
| Date | Commit | Must Met | Should Met |
|---|---|---|---|
| 17 Dec 2026 11:05, Kiro review (docs/wa-review-kiro-17dec.md), read-only, after the Day 2 deploy and T4 | e368a22 (live 4d3ee04, tag last-working-2026-12-17) | 12/12 | 7/7 |
| 17 Dec 2026 09:28, deploy of 4d3ee04 (tag last-working-2026-12-17): Day 2 improvement live, several labels held (five.jpg 5, two.jpg 2 held; a single label on the clock); guardrail_check 28/28 (5.0 units per label), live_check 19/19, chat check PASS. Not a new review | 4d3ee04 (live) | 12/12 | 6/7 |
| 16 Dec 2026 ~19:00, deploy of 61fedfe (tag last-working-2026-12-16c): WhatsApp alert on (Meta, plan B text), Today add button, When needed option, Ask notice; live files match, live_check 19/19, chat_guardrail_check PASS. Not a new review | 61fedfe (live) | 12/12 | 6/7 |
| 16 Dec 2026 16:31, deploy of a53aec8 (tag last-working-2026-12-16b): C5 class-only error logs and the S2 neutral blocked message now live; live_check 18/19 (a Tamil check-word gap; asked again 2/2 pass). Not a new review | a53aec8 (live) | 12/12 | 6/7 |
| 16 Dec 2026 16:18, Kiro review (docs/wa-review-kiro.md) | 295888b (live 0958984) | 12/12 | 6/7 |
| 16 Dec 2026 15:55, sixth review (budget email verified, contact active) | main after 331eb58 (live 0958984) | 12/12 | 6/7 |
| 16 Dec 2026 15:45, fifth review (after the breaker deploy and test) | 331eb58 (live tag last-working-2026-12-16 = 0958984) | 11/12 | 6/7 |
| 16 Dec 2026 15:30, fourth review (WAF off, prompts in one file) | 0958984 (live 213fab7) | 12/12 | 6/7 |
| 16 Dec 2026 15:25, third review (after the AlertEmail fix) | f777fb5 (live 213fab7) | 11/12 | 5/7 |
| 16 Dec 2026 15:20, second review (after the 15:10 deploy) | 213fab7 | 10/12 | 5/7 |
| 16 Dec 2026 14:30, first review | 296fa91 (live cbdda5c) | 11/12 | 5/7 |
| 16 Dec 2026 09:51–11:35, fixes before it (checklist-fixes-16dec.md, 0ce0fc5, 2fdc6f4) | 0225988 … 2fdc6f4 | not scored | not scored |
| 16 Dec 2026 09:40, baseline code check (course checklist, not yet the review prompt) | e44b478 | 6/12 | 1/7 (S5 unknown) |
