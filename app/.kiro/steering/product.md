---
inclusion: always
---

# Product: Jam Ubat

Jam Ubat turns photos of Malaysian pharmacy labels into one daily medicine clock in the language the family picks:
中文, Bahasa Melayu, English, தமிழ், Bahasa Indonesia or Tagalog. AWS CendekiAwan 2026, Team Innovibe (UTS).

## Users
- **The person who takes the medicine**, often older: large text, read aloud, one tap on "✓ I've taken it".
- **The family member who sets it up**: photographs the labels, checks what was read, sends the clock to the
  patient's phone, asks questions.

## The three typical uses (must keep working after every change)
1. The family photographs the labels (or "Try 5 sample labels"), checks what was read, and gets today's clock in the
   chosen language; a smudged dose goes to "ask the pharmacist", not onto the clock.
2. The patient opens Today, sees what to take now and taps "I've taken it"; a second tap says "already taken".
3. The family asks "Ask Jam Ubat" about a medicine and gets an answer from the labels; a dose-change question is
   refused (Bedrock Guardrail).

Also: refill dates, a weekly pill box, phone alarms (.ics), sharing on WhatsApp, the family WhatsApp alert (off
unless switched on at deploy), and the medicine button (`hardware/`).

## Safety rules (do not weaken)
- The label reader copies only what is printed. Unreadable fields are null and listed in unclear_fields; never guess a dose.
- When-needed (PRN) medicines are never put on the fixed clock.
- Medicines with an unreadable name, strength, dose or frequency go to "ask the pharmacist", not on the clock.
- Never output a patient's name or IC number. Photos are never stored.
- The chatbot never advises changing, doubling, skipping or stopping a dose.
- The clock is built by fixed rules, never by AI: the same labels always give the same plan.
- The page says that AI reads the labels and can be wrong.

## Privacy
The clock and the "taken" marks stay on the phone; logs hold counts only and are kept 7 days. Every piece of data,
where it goes and how long it is kept: README.md, "Security scoping (scope 3)".
