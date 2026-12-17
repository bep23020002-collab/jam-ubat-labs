# One-page plan (Day 2, 17 Dec 2026): several labels in one photo

The course's one-page plan (Ideas page, 09:45), the start of `requirements.md` in this spec.

- **Problem:** when a family puts several medicine labels in one photo, the Round 1 app reads only one and silently
  drops the rest. Our test on 16 Dec (made-up sample labels): 5 labels in one photo gave 1 medicine on the clock and
  4 missing, with no warning, so the family thinks every medicine is on the clock. Round 1 judges had asked us to test
  with more real labels.
- **User:** the family member who sets up the clock for an older parent, for example a daughter in her fifties with
  her mother's 5 medicines, who lays all the bags on the table and takes one photo.
- **What will change:** the app counts the medicines in each photo. If there is more than one, none is silently
  dropped: the medicine stays off the clock with a clear message in their language, "take one photo of each label".
  One medicine, even with its box, still goes straight on the clock. Medicines silently missing: 4 → 0.
- **How we will show it:** on the live app, choose one photo with 5 sample labels → the card says "This photo shows
  several labels … take one photo of each label" and nothing goes on the clock from it; then "Try 5 sample labels"
  (one photo each) → all go on the clock, the smudged dose is held for the pharmacist.
- **Done when:** live, `eval/multi/five.jpg` and `two.jpg` are held with the message (English and Chinese); single
  labels still go on the clock (28/28 made-up labels count 1; label + box counts 1); `eval/live_check.py`,
  `eval/guardrail_check.py`, `eval/chat_guardrail_check.py` pass; and our three typical uses still work (labels →
  clock, "I've taken it" → the family's WhatsApp, Ask with a dose question refused). Result: deployed 17 Dec 09:28,
  all passed (tag `last-working-2026-12-17`; `docs/evidence/several-labels-live-2026-12-17.txt`).
