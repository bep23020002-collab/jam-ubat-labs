# Day 2 improvement: grandma taps "I've taken it", the family gets a WhatsApp

One-page plan for Day 2 (17 Dec 2026, 09:45), to paste into Kiro's spec mode. Built in the two sprints (about 3.5 h),
locked at 16:30. More detail and risks: `docs/finals/day2-spec.md` (Option E) and `docs/finals/finale-plan-16dec.md`
section B.

## Problem

Today the family learns that a dose was taken only if grandma opens WhatsApp and presses Send herself (a wa.me link).
Older users often don't, so a son or daughter far away does not know whether the morning medicine was taken, or taken
twice. A pharmacist told us her grandmother once took a whole day's tablets in the morning.

## User

- **Grandma** (whoever takes the medicine): one tap on "I've taken it", nothing new to learn.
- **One family member**, often in another town: gets a WhatsApp message without opening the app.

## What will change

- Family page: the ONE recipient the server allows is shown by its label (set at deploy; demo: a team phone), tick
  consent (recipient and grandma), tap **Link**. The clock link sent to grandma's phone carries a random 128-bit link id.
- Grandma's phone: "I've taken it" also calls `POST /family-link/{id}/taken` with only the time of day and the time.
- Same SAM stack, behind the switch `WhatsAppAlert` (off by default): a DynamoDB table (on demand, encrypted, TTL
  30 days), `FamilyFunction`, routes `GET /family-link`, `POST /family-link`, `DELETE /family-link/{id}`,
  `POST /family-link/{id}/taken`, behind the existing API key and usage plan.
- The Lambda sends ONE message through **Meta's WhatsApp Cloud API**: the approved **Utility template**, or (plan B,
  live since 16 Dec ~19:00, `WhatsAppFallbackTemplate=text`) the same words as free-form text, which Meta delivers only
  within 24 hours after the family phone last wrote to our number. From Meta's free test
  number (the token is read at run time from SSM Parameter Store, never in the repository or the chat); AWS End
  User Messaging Social stays as a second sender (`WhatsAppSender=aws`). About **RM 0.06 per message** (Meta's
  Malaysia utility rate, RM 0.056; check Meta's rate card before the pitch): 3 doses a day ≈ 90 messages ≈ RM 5 per
  family per month.
- The message has no medicine or patient names: "Jam Ubat update: the morning medicine was marked as taken at 08:05. No reply is needed."

Acceptance criteria (EARS):

1. WHEN grandma taps "I've taken it" on a phone opened from a linked clock, THE API SHALL send the linked family member
   one WhatsApp message (the template, or its words as text in plan B) with the time of day and the time, and no names.
2. THE API SHALL send at most once per link + Malaysian date + time of day (atomic conditional write); a second press,
   a retry or an undo SHALL send nothing.
3. THE `/taken` call SHALL never accept a phone number; the recipient comes only from the server's allow-list.
4. THE app SHALL show "Family told on WhatsApp" only after Meta accepts the message, and "Family not told yet" on
   failure, and keep the manual WhatsApp link as a fallback.
5. IF the link has expired (30 days) or was removed, THEN THE API SHALL refuse it at once.

## How we will show it (live demo)

1. Family phone: "Try with 5 sample labels" → check → Family → WhatsApp → pick "Team phone 2" → tick consent →
   **Link** → send the clock to grandma's phone.
2. Grandma's phone (opened from that link): Today → tap **"✓ I've taken it"** on the morning medicine.
3. Hold up team phone 2: the WhatsApp arrives within 10 seconds; nobody pressed Send. Grandma's phone shows
   "Family told on WhatsApp".
4. Tap again: "already taken, don't take it again", and no second WhatsApp arrives.
5. If the venue network fails: the 15-second backup clip recorded in sprint 2.

## Done when

- The demo above works 3 times in a row on the locked app over a phone hotspot: WhatsApp within 10 s, a second press
  sends nothing.
- **The three typical uses still work** on the deployed app:
  1. The family photographs the labels (or "Try with 5 sample labels"), checks what was read, and gets today's clock
     in grandma's language; a smudged dose goes to "ask the pharmacist", not onto the clock.
  2. Grandma opens today's clock, sees what to take now, and taps "I've taken it"; a second tap says "already taken".
  3. The family asks "Ask Jam Ubat" about a medicine and gets an answer from the labels; a dose-change question is
     refused (Bedrock Guardrail).
- `.venv/bin/python -m unittest discover -s tests` is all green, with new tests for link, notify, duplicate, expiry,
  removed link, a phone number in `/taken` refused, and the message text; `sam validate --lint` passes.
- The best-practice checklist still has all 12 Must items met; the cost per message is on the Before/After card.

Not today: a second recipient, more languages, "only when a dose is missed" alerts, delivery receipts, the hardware
button sending WhatsApp (the `/taken` call already accepts the button's body; its hook stays off).

Design: `design.md`. Tasks: `tasks.md`.
