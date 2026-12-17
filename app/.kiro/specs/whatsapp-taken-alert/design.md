# Design: grandma taps "I've taken it", the family gets a WhatsApp

Requirements: `requirements.md` (the one-page plan). Tasks: `tasks.md`. Built early on branch `whatsapp-taken`
(16 Dec) so that on 17 Dec it needs only the Meta details, a merge and a deploy. Everything is behind the stack
parameter `WhatsAppAlert`, **off by default**: with it off, the app looks and costs exactly as before.

## Overview

One family member links the clock once on the Family page. The clock link sent to the patient's phone carries a
random link id. When the patient taps "✓ I've taken it", the phone sends only the time of day and the time to
`POST /family-link/{id}/taken`. The API checks the link, records "sent" for that link + Malaysian date + time of day
with one conditional write, and sends ONE WhatsApp message (the approved **Utility template**, or plan B, live since the deploy of 16 Dec ~19:00 (`61fedfe`; first real message 19:38): `WhatsAppFallbackTemplate=text` sends the same words as a free-form text message, which Meta delivers only within 24 hours after the family phone last wrote to our business number (so the family phone sends "hi" before a demo; outside that window Meta answers 400 and the app shows "not sent")) to the ONE recipient set at deploy,
through **Meta's WhatsApp Cloud API** (`WhatsAppSender=meta`, the default, with Meta's free test number; 16 Dec ~13:40:
no number could be linked to AWS End User Messaging Social; asked on 16 Dec whether calling Meta's API from the
Lambda is fine for the competition, the trainer said it "shouldn't be a problem") or **AWS End User Messaging Social**
(`WhatsAppSender=aws`, `SendWhatsAppMessage`, ap-southeast-5). The message has no medicine or patient names: "Jam Ubat update: the morning medicine was marked as taken at 08:05. No reply is needed."

```mermaid
sequenceDiagram
  participant F as Family phone
  participant P as Patient's phone (or the button)
  participant A as API Gateway (API key, throttled)
  participant L as FamilyFunction (Lambda)
  participant D as DynamoDB FamilyLinkTable (TTL)
  participant W as WhatsApp Cloud API (or End User Messaging Social)
  F->>A: POST /family-link {consent}
  A->>L: create link
  L->>D: put link (hashed id, hashed token, expires +30 days)
  L-->>F: {id, token, expires, recipient label}
  F->>P: clock link on WhatsApp (carries the id only)
  P->>A: POST /family-link/{id}/taken {"slot":"morning","time":"08:05"}
  A->>L: taken
  L->>D: get link (exists, not expired)
  L->>D: put sent#… IF NOT EXISTS (once per link/day/slot)
  L->>D: add 1 to today's count IF below the daily limit
  L->>W: SendWhatsAppMessage (template, recipient from the server)
  L-->>P: {"status":"sent"} → "Family told on WhatsApp"
```

## Components and interfaces

### API (same REST API, same API key and usage plan)

| Route | Body | Answer |
|---|---|---|
| `GET /family-link` | – | `{"on": false}` or `{"on": true, "recipient": "Team phone 2", "days": 30}` (a label, never a number) |
| `POST /family-link` | `{"consent_recipient": true, "consent_taker": true}` | `{"id", "token", "expires": "YYYY-MM-DD", "recipient"}`; 400 without both consents |
| `DELETE /family-link/{id}` | `{"token"}` | `{"removed": true}`; 403 wrong token; 410 unknown |
| `POST /family-link/{id}/taken` | `{"slot": "morning", "time": "08:05"}` (time optional) | `{"status": "sent" \| "already" \| "failed"}`; 400 bad slot/time or any phone number; 410 expired/removed |

- With `WhatsAppAlert=off` every route except `GET` answers 404 "Family WhatsApp alerts are not turned on." and
  touches nothing (no table exists, no permission to send).
- The `/taken` body is the same as the button's (`hardware/firmware/jamubat_button`, hook off): the button can call
  it with the link id and the API key, and its retries are harmless (once per link/day/slot).
- `/taken` refuses any field other than `slot` and `time`, and any value with 7 or more digits: a phone number can
  never come in a request (requirement 3).
- The API key is not authorisation (it is in the web page). What protects a link: the random 128-bit id (only the
  patient's phone and the button know it), the server-side recipient, expiry, once per slot, and a daily send limit.

### FamilyFunction (`backend/handlers.py` → `family`, logic in `backend/jam_ubat/family.py`)

- One Lambda for the four routes, Python 3.13, standard library + boto3, 256 MB, 15 s.
- Environment: `WHATSAPP_ALERT`, `FAMILY_TABLE`, `WHATSAPP_PHONE_NUMBER_ARN`, `WHATSAPP_TEMPLATE`,
  `WHATSAPP_TEMPLATE_LANGUAGE`, `WHATSAPP_RECIPIENT` (from a NoEcho parameter), `WHATSAPP_RECIPIENT_LABEL`,
  `WHATSAPP_DAILY_LIMIT`, `META_API_VERSION`.
- Logs only the event, the status and the time of day. Never the recipient's number, the link id or the token.

### Sender (`backend/jam_ubat/whatsapp.py`)

- **meta (default):** `POST https://graph.facebook.com/<MetaApiVersion>/<WhatsAppMetaPhoneNumberId>/messages` with
  `Authorization: Bearer <token>` (standard library, 5 s per try, one retry only for no answer, 429 or 5xx). The
  token is read at run time from the SSM SecureString named in `WhatsAppTokenParameter` (Alvin stores it with the
  AWS CLI), kept 5 minutes, read again after a 401. Errors carry only the HTTP status, and only that is logged.
- **Fallback template** (`WhatsAppFallbackTemplate`, e.g. Meta's `hello_world`, `en_US`, no variables) until our
  own template is approved.
- **Plan B text** (`WhatsAppFallbackTemplate=text`, live since 16 Dec ~19:00): `text_message` sends the template's words
  as free-form text (`TEXT_BODY` in `whatsapp.py`: en, ms or zh by `WhatsAppTemplateLanguage`), no template review
  needed. Meta delivers it only within 24 hours after the recipient last wrote to our business number; outside that
  window Meta answers 400, `family.py` removes the sent mark and the app shows "not sent" (a 4xx is not retried).
- **aws:** `boto3.client("socialmessaging")`, connect 3 s / read 10 s, 2 tries.
- `send_whatsapp_message(originationPhoneNumberId=<phone number ARN>, metaApiVersion="v20.0", message=<JSON>)`.
  The message is Meta's template payload:
  `{"messaging_product": "whatsapp", "to": <recipient>, "type": "template", "template": {"name": "jamubat_taken",
  "language": {"code": "en"}, "components": [{"type": "body", "parameters": [{"type": "text", "text": "morning"},
  {"type": "text", "text": "08:05"}]}]}}`.
- Template on Meta (Utility, one language), `jamubat_taken`: *"Jam Ubat update: the {{1}} medicine was marked as taken at {{2}}. No reply is needed."*
  `{{1}}` is the time of day in the template's language (en, ms, zh words in the code), `{{2}}` the time.
- "sent" means Meta (or End User Messaging Social) accepted it. We never say "delivered" (no status events are wired).

### Front end

- **Family page** (inside "📲 Send to the patient and the family"): shown only when `GET /family-link` says on.
  Unlinked: what is sent and to whom (the recipient's label), two consent ticks (the recipient; the person taking the
  medicine), who processes the data (AWS, Meta), **Link**. Linked: "Linked to Team phone 2 until 15 Jan", **Remove**.
  The family phone keeps `{id, token}` (localStorage `jamubat.familyLink`).
- **Clock link** ("Send to the patient's phone"): the packed clock also carries the link id (not the token). Opening
  it saves the id on the patient's phone (`jamubat.familyTaker`).
- **"✓ I've taken it"** on a phone with that id: after the mark is saved, `POST …/taken`; the card then shows
  "✓ Family told on WhatsApp", "Family already told", or "Family not told yet" with **Try again**. The manual
  "📲 Tell the family" WhatsApp link stays. An undo sends nothing. 410 → "The family link has ended" and the id is
  forgotten. Words in all 6 languages of the patient's screens.

## Data model (one DynamoDB table, on demand, encrypted, TTL attribute `expires`)

| Item | Key `pk` | Other attributes | `expires` |
|---|---|---|---|
| Link | `link#<sha256(id)>` | `token_hash` (sha256), `recipient` (`"r1"`, a slot in the server allow-list, not a number), `created`, `consent_recipient`, `consent_taker` (times) | +30 days |
| Sent once | `sent#<sha256(id)>#<YYYY-MM-DD>#<slot>` | `time`, `at` | +2 days |
| Daily count | `count#<YYYY-MM-DD>` | `n` | +2 days |

- Ids and tokens are stored only as hashes: a copy of the table can't be used to send.
- No phone numbers, medicine names, patient names or photos in the table.
- TTL deletes later (usually within days), so an expired link is refused by the code at once (requirement 5).

## Error handling

| Case | Answer | The patient's phone |
|---|---|---|
| Switch off | 404 | nothing shown (the Family box is hidden) |
| Unknown, removed or expired link | 410 | "The family link has ended"; forgets the id |
| Second press, retry, button retry | 200 `already` | "Family already told" |
| Daily limit reached | 200 `failed` (`limit`) | "Family not told yet" + manual WhatsApp link |
| Send fails (Meta/AWS error, timeout) | 200 `failed`; the "sent" record is removed so a retry can send | "Family not told yet" + Try again |
| Network down | – | the mark is kept on the phone (it always was); "Family not told yet" |

The taken mark itself never depends on the API: it is saved on the phone first, as today.

## Security, privacy and cost

- **Least privilege:** with the switch on, FamilyFunction may only `GetItem/PutItem/UpdateItem/DeleteItem` on its
  table, and either `ssm:GetParameter` on the one token parameter (meta) or `social-messaging:SendWhatsAppMessage`
  on the one phone number ARN (aws). With it off: no table, no permission to send or to read the token.
- **The Meta token:** only in SSM (SecureString); never in the template, the repository, the chat or the logs.
- **Throttling:** the usage plan (2/s, 1000/day) plus a method throttle on `/taken` (1/s, burst 3) and the
  daily send limit (`WhatsAppDailyLimit`, default 40).
- **Link id in the path:** it travels in the request path, so it can appear in X-Ray traces and any API Gateway
  access log (AWS account access only; none of our logs print it). Removing the link ends it at once.
- **Consent (PDPA):** both ticks are required to link; the page says what is sent, who processes it and how to stop.
- **Cost:** Meta utility template in Malaysia about RM 0.056 per message (+ US$0.005 to AWS with `aws`)
  (`docs/finals/cost-1000-families.md`); DynamoDB and Lambda: fractions of a sen. Nothing bills while idle.

## Testing strategy

- `tests/test_family_link.py` with fakes (`dev/fake_family.py`): switch off; consent; link has no number and hashed
  secrets; one send per link/day/slot; button body; phone number refused; expired and removed links; wrong token;
  send failure then retry; daily limit; message text has no names; logs without number, id or token.
- `sam validate --lint` on the template; the full unit suite.
- Local preview (`dev/server.py`, fake AI and fake WhatsApp): link on the Family page, open the clock link,
  tap taken, see "Family told on WhatsApp", tap again, remove.
- On 17 Dec after the deploy: the 3-step test in `REDEPLOY.md` ("Turn on the WhatsApp alert").
