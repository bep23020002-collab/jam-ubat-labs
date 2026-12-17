# Tasks: WhatsApp alert when "I've taken it" is tapped

Design: `design.md`. Requirements: `requirements.md`. Commit before each task; run the unit suite after each.
Tasks 1-6 were done early on branch `whatsapp-taken` (16 Dec); 7-9 are for 17 Dec.

- [x] 1. Back end: links, once-per-slot sending, the switch
  - `backend/jam_ubat/family.py`: create, remove, taken (conditional write, daily limit, 410 for expired/removed,
    no phone numbers in requests), status; `backend/jam_ubat/whatsapp.py`: the template message and the send call;
    `handlers.family` routes the four API calls.
  - _Requirements: 1, 2, 3, 5_
- [x] 2. Infrastructure (off by default)
  - `infra/template.yaml`: parameters `WhatsAppAlert` (off), phone number ARN, template, language, recipient (NoEcho),
    recipient label, daily limit; `FamilyLinkTable` (on demand, SSE, TTL) only when on; `FamilyFunction` with
    least-privilege statements only when on; four routes; CORS GET/DELETE; `/taken` method throttle; a rule that
    the ARN and the recipient are given when on.
  - _Requirements: 1, 2, 3, 5_
- [x] 3. Front end
  - Family page box (consent, Link, Remove), link id in the clock link, the call after "✓ I've taken it", status
    and Try again, words in 6 languages; the manual WhatsApp link stays.
  - _Requirements: 1, 4_
- [x] 4. Tests and checks
  - `tests/test_family_link.py` with `dev/fake_family.py`; full suite green; `sam validate --lint`; local preview
    with fake AI and fake WhatsApp.
  - _Requirements: 1-5_
- [x] 5. Docs: "Turn on the WhatsApp alert" in `REDEPLOY.md` (what Alvin gives, the deploy line, a 3-step test);
  a short note in `README.md`.
- [x] 6. Branch ready to merge into `main` (no conflict with the 16 Dec deploy).
- [x] 6b. (16 Dec) Second sender: Meta's WhatsApp Cloud API (`WhatsAppSender=meta`, default), token from SSM, fallback
  template `hello_world` until ours is approved; tests with fakes.
- [ ] 7. (Alvin) Meta app "Jam Ubat": Phone number ID of the test number; the recipient in the "To" list (verified,
  agreeing); the token stored in SSM (`REDEPLOY.md`); template `jamubat_taken` submitted (Utility, one language).
- [ ] 8. (17 Dec) Merge `whatsapp-taken` into `main`, deploy with `WhatsAppAlert=on` and the parameters, run the
  3-step test on two phones over a hotspot, record a 15-second backup clip.
- [ ] 9. (17 Dec) The three typical uses still work on the deployed app; Before/After card with the cost per message.
