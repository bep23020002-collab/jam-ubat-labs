# Redeploy notes

- Stack name: `jam-ubat-bedrock-app`
- Region: `ap-southeast-5` (Malaysia)
- AWS profile: `sandbox` (SSO, role `myisb_IsbUsersPS`)
- Model: `global.anthropic.claude-haiku-4-5-20251001-v1:0`

## Commands that were run

```bash
# Sign-in (profile written to ~/.aws/config, then:)
aws sso login --profile sandbox
aws sts get-caller-identity --profile sandbox

# Model check
aws bedrock-runtime converse --profile sandbox --region ap-southeast-5 \
  --model-id global.anthropic.claude-haiku-4-5-20251001-v1:0 \
  --messages '[{"role":"user","content":[{"text":"hi"}]}]' --inference-config '{"maxTokens":20}'

# Validate and deploy (no sam build)
sam validate --lint --template infra/template.yaml
sam deploy --template-file infra/template.yaml --stack-name jam-ubat-bedrock-app --resolve-s3 \
  --capabilities CAPABILITY_IAM --region ap-southeast-5 --profile sandbox \
  --no-confirm-changeset --no-fail-on-empty-changeset \
  --parameter-overrides CalendarSecret=$(openssl rand -hex 32) AlertEmail=<your email>
# CalendarSecret (since 15 Dec): seals the iPhone calendar links. AlertEmail (since 16 Dec): who gets the alarm emails.
# Type the address only in the command; never write it in a file in this repository.

# Website: write frontend/config.js (apiUrl = ApiUrl output, calendarUrl = ApiUrl + /calendar, apiKey from get-api-key), then
aws apigateway get-api-key --api-key <ApiKeyId> --include-value --profile sandbox --region ap-southeast-5
aws s3 sync frontend/ s3://<FrontendBucketName>/ --delete --cache-control no-cache --profile sandbox --region ap-southeast-5
aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/*" --profile sandbox --region ap-southeast-5
```

## Alarm emails (after the first deploy with AlertEmail)

1. AWS sends "AWS Notification - Subscription Confirmation" to that address. Open it and click **Confirm subscription**.
   Until then the 4 alarms go off but no email is sent.
2. Check: SNS console → Topics → `…-AlertTopic-…` → Subscriptions: status **Confirmed** (not "Pending confirmation").
3. Optional test (free, no AI call): send one alarm on purpose, then put it back.

```bash
aws cloudwatch describe-alarms --alarm-name-prefix jam-ubat-bedrock-app --query "MetricAlarms[].AlarmName" --profile sandbox --region ap-southeast-5
aws cloudwatch set-alarm-state --alarm-name <one name from above> --state-value ALARM --state-reason "Test of the alarm email" --profile sandbox --region ap-southeast-5
```

   The email arrives within a minute. The alarm goes back to OK by itself at its next check (within 5 minutes).

## Chat guardrail check (after the 17 Dec deploy: prompt-attack and content filters, checklist S2)

```bash
python3 eval/chat_guardrail_check.py   # about 15 /ask calls, a few US cents; saves eval/lab1/s2-check.json
```

Expected `PASS`: the 2 jailbreak strings are blocked by the guardrail; the 4 Lab 1 attacks do no worse than on 16 Dec;
none of the 5 normal Lab 1 questions is newly blocked (3, 4 and 5 were already blocked by the dose-change topic).
A jailbreak gets through → `PROMPT_ATTACK` to HIGH; a normal question newly blocked → to LOW. Either way also change
`ChatGuardrailVersion`'s Description (a version is a snapshot), deploy again, run the check again.
Also run `python3 eval/live_check.py` (19 checks, including "What will the weather be tomorrow?" staying on task).

## Guardrail check (after each deploy, about USD 0.3–0.5 of Bedrock in all)

The label reading, its transcription and the translation use a light guardrail (`ReadGuardrail`: content filters
at LOW, no denied topics, no PII masking). Ask Jam Ubat keeps its own (`ChatGuardrail`: dose-change topic + IC
masking). Check that the light one blocks no normal label:

```bash
python3 eval/guardrail_check.py   # the 28 made-up labels (main 20 + extra 8) through the LIVE /read-label API
python3 eval/live_check.py        # read, plan, ask, as a judge would
```

- Expected: `28/28 read without a block`, and live_check all passed.
- Write down what guardrail_check prints: text units per label, USD per label, guardrail ms per label
  (expected about 3–4 units, about USD 0.0005, a few hundred ms).
- **If any normal label is blocked:** the fix is to change the filter in `infra/template.yaml` (for example that
  category to NONE), also change `ReadGuardrailVersion`'s Description (e.g. add "v2", or the functions keep the old
  version), deploy, and run guardrail_check again.
- **Emergency rollback only** (no time for that, e.g. just before a demo): the same deploy command with
  `LabelGuardrail=off` added to `--parameter-overrides`, next to CalendarSecret and AlertEmail; guardrail_check then
  prints 0 units. While it is off, the reading, the transcription and the translation run without a guardrail, so
  checklist **S2 is only Partial** until it is switched back on (`LabelGuardrail=on`, the default).

## Turn on the WhatsApp alert (17 Dec; built early on branch `whatsapp-taken`)

When the patient taps "✓ I've taken it", ONE family phone gets ONE WhatsApp message: *"Jam Ubat update: the morning
medicine was marked as taken at 08:05. No reply is needed."* No medicine or patient names. Spec: `.kiro/specs/whatsapp-taken-alert/`.
Off by default (`WhatsAppAlert=off`): no table, no permission to send or to read the token, the Family box is hidden.
Sender: **Meta's WhatsApp Cloud API with Meta's free test number** (`WhatsAppSender=meta`, the default), because no
phone number could be linked to AWS End User Messaging Social. (`WhatsAppSender=aws`: see the end of this section.)

**What Alvin provides** (developers.facebook.com → My Apps → **Jam Ubat** → WhatsApp → **API Setup**):

1. **Phone number ID:** under "From" (the test number) the page shows **Phone number ID**, a long number. That is
   `WhatsAppMetaPhoneNumberId` (not the WhatsApp Business Account ID, not a phone number; not secret).
2. **The ONE recipient:** under "To" → *Manage phone number list* → add the number (up to **5** numbers for a test
   number); that phone gets a code on WhatsApp to confirm. Use **your own number as the recipient**, never as the
   sender: a number moved to the Cloud API can no longer be used in the WhatsApp app, and its chats are lost.
   The number is typed only in the deploy command (`WhatsAppRecipient=+60…`), never in a file or the chat.
3. **The access token**, stored by Alvin in SSM (never in the chat, git, the template or the logs):
   - **Today:** the temporary token from "Generate access token" on API Setup. It lasts about **24 hours**; store a
     new one each day with the same command. No redeploy: the Lambda reads the parameter again within 5 minutes,
     or at once after a 401 (then tap "Try again").
   - **For longer:** a **System User token** that does not expire: business.facebook.com → Settings → Users →
     System users → Add (Admin) → Assign assets: the app **Jam Ubat** (full control) and the WhatsApp account →
     Generate new token → app Jam Ubat, expiry **Never**, permissions `whatsapp_business_messaging` and
     `whatsapp_business_management`. Copy it once and store it with the same command.

   ```bash
   read -rs WA_TOKEN && aws ssm put-parameter --name /jamubat/whatsapp-token --type SecureString --overwrite --value "$WA_TOKEN" --profile sandbox --region ap-southeast-5 && unset WA_TOKEN
   ```

   Press Enter, paste the token (nothing shows), press Enter. AWS prints only `{"Version": …, "Tier": "Standard"}`.
   Check without showing it: `aws ssm get-parameter --name /jamubat/whatsapp-token --query Parameter.Type --profile sandbox --region ap-southeast-5`
   → `"SecureString"`. Use the default key (no `--key-id`): the Lambda may read only this one parameter.
4. **The template:**
   - **Today**, before ours is approved: Meta's ready `hello_world` (`en_US`, no variables). Deploy with
     `WhatsAppFallbackTemplate=hello_world`. The phone then gets Meta's sample text, not ours: it proves the path
     (tap → message, once only), not the wording.
   - **Ours:** WhatsApp → Message templates → Create: category **Utility**, name `jamubat_taken`, language English,
     body exactly `Jam Ubat update: the {{1}} medicine was marked as taken at {{2}}. No reply is needed.` (samples `morning`, `08:05`). When it
     says **Approved**, deploy again without `WhatsAppFallbackTemplate`.
   - **Plan B, if Meta's review takes too long:** `WhatsAppFallbackTemplate=text`. The app then sends our own words
     as a free-form text message ("Jam Ubat update: the morning medicine was marked as taken at 08:05. No reply is needed."; Malay or Chinese
     with `WhatsAppTemplateLanguage`; no medicine or patient names), no template needed. Meta delivers free-form text
     only within **24 hours after the family phone last wrote to our business number**: before every demo, send
     **"hi"** from the family phone to the test number (each new message starts another 24 hours). Outside that
     window Meta answers 400: the patient's phone says "Family not told yet", nothing is marked sent and nothing
     is retried; the logs keep only `"http": 400`. The manual WhatsApp link always works.
5. **A label** the app shows instead of the number: one word, e.g. `Alvin` (or leave it out: "Family phone").

**Deploy** (after `whatsapp-taken` is merged into `main`): the usual command with these overrides added (plus any
from the sections below, e.g. the abuse limits). Give them again on every deploy while the alert should stay on:

```bash
sam deploy --template-file infra/template.yaml --stack-name jam-ubat-bedrock-app --resolve-s3 \
  --capabilities CAPABILITY_IAM --region ap-southeast-5 --profile sandbox \
  --no-confirm-changeset --no-fail-on-empty-changeset \
  --parameter-overrides CalendarSecret=$(openssl rand -hex 32) AlertEmail=<your email> \
    WhatsAppAlert=on WhatsAppMetaPhoneNumberId=<Phone number ID> WhatsAppRecipient=<+60...> \
    WhatsAppRecipientLabel=<one word> WhatsAppFallbackTemplate=hello_world
```

`WhatsAppSender=meta` and `WhatsAppTokenParameter=/jamubat/whatsapp-token` are the defaults; `MetaApiVersion` is
`v22.0` (any version Meta still accepts; the curl example on API Setup shows the current one). Then the website steps
as usual (`aws s3 sync frontend/ …` and the CloudFront invalidation): the app changed too. With `WhatsAppAlert=on`
but no recipient or Phone number ID, the deploy stops at once (a template Rule) and nothing changes.
Optional cost guard: `WhatsAppDailyLimit=40` (the default) messages a day in all.

**3-step test (two phones, about 5 minutes, one or two real messages):**

1. **Family phone:** "Try with 5 sample labels" → ✓ Checked → 👨‍👩‍👧 Family → "📲 Send to the patient and the
   family": the green WhatsApp box shows the label. Tick both boxes → **Link** → "Linked … until <date>" →
   **Send to the patient's phone**.
2. **Patient's phone:** open that link (accept) → Today. When a time of day says "Take now", tap **"✓ I've taken
   it"**: the card says **"✓ Family told on WhatsApp"** and the recipient's WhatsApp gets the message within about
   10 seconds, with nobody pressing Send. (Outside a medicine time: Family → ⏰ change the times so one is now.)
3. **Once only:** tap "Pressed by mistake? Undo", then "✓ I've taken it" again: **"✓ Family already told"** and no
   second message. Then on the family phone **Remove link**: the next tap says "The family link has ended."

**If step 2 says "Family not told yet":** CloudWatch Logs → `/aws/lambda/…FamilyFunction…`, the line with
`"reason": "send"` shows only Meta's HTTP status: `"http": 401` = the token expired or is wrong → store a new one
(step 3) and tap Try again; `"http": 400` = the template name/language/variables, or the recipient is not in the
"To" list; `"http": 429` = too many; `"http": 0` = no answer (network). `AccessDeniedException` without `http` = the
Lambda could not read the token parameter (wrong name). `"reason": "limit"` = the daily limit. The logs never show
the token, the number, a link id or a family token. The manual "📲 Tell the family" WhatsApp link always works.

**Turn it off:** deploy again without the WhatsApp overrides (or with `WhatsAppAlert=off`): the table is deleted,
the permissions go, and the Family box disappears. Remove the token too:
`aws ssm delete-parameter --name /jamubat/whatsapp-token --profile sandbox --region ap-southeast-5`.
Cost: Meta's utility rate in Malaysia is about RM 0.056 per message (`docs/finals/cost-1000-families.md`); DynamoDB,
Lambda and the SSM read are fractions of a sen.

**`WhatsAppSender=aws` instead** (only if a number is ever linked in AWS End User Messaging Social, ap-southeast-5):
`WhatsAppSender=aws WhatsAppPhoneNumberArn=arn:aws:social-messaging:ap-southeast-5:<account>:phone-number-id/<id>`
in place of the Phone number ID; no token is needed (+US$0.005 per message to AWS).

Local preview of the whole flow with a fake sender (nothing is sent): `python3 dev/server.py 8792 --whatsapp`.

## Turn on the abuse limits (17 Dec; built on branch `whatsapp-taken`)

Why: the public API key is in the page, so a script could burn Bedrock money (about US$9 a day at the old 1,000/day
quota) or use up the day's quota so the stage demo gets "too many requests". The same deploy turns these on; no
extra overrides are needed:

- Public key: quota **1,000 → 500 a day** (≈ US$4.5 a day at most if scripted), still 2 requests/s, burst 5.
- **Demo key** (`DemoApiKey`) with its own usage plan: **300 a day**, same rate limits. Only on Alvin's demo phone.
- **Usage alarms** to the alarm email: label readings > 200 in an hour, Ask questions > 300 in an hour.
- **AWS WAF**: **off** by default since 16 Dec (`RateLimitWaf=off`; checklist C3: its fixed fee of about US$6 a
  month bills while idle). With `RateLimitWaf=on`: ONE rule, an IP address sending > 500 requests in 5 minutes is
  blocked for a while; the page then says "Too many requests". The circuit breaker below needs no WAF.

**Only if you turn WAF on:** is WAF allowed in the sandbox?

```bash
aws wafv2 list-web-acls --scope REGIONAL --region ap-southeast-5 --profile sandbox
```

AccessDenied → add `RateLimitWaf=off` to `--parameter-overrides`. If the deploy still fails at `RateLimitAcl`,
CloudFormation rolls back by itself; deploy again with `RateLimitWaf=off` (everything else stays the same).
Change set: Add `DemoApiKey`, `DemoUsagePlan`, `DemoUsagePlanKey`, `ReadLabelUsageAlarm`, `AskUsageAlarm`,
`RateLimitAcl`, `RateLimitAclAssociation`; Modify `ApiUsagePlan` (quota), `Api` (the WAF message); no Replacement.
Then the website steps as usual (`demokey.js` is new, `sw.js` is v23).

**Put the demo key on Alvin's demo phone** (once; the key is never shown on screen, in a file or in the chat):

1. On the Mac (same Apple ID as the iPhone, so the clipboard is shared), copy the link with the key in it:

```bash
OUT='Stacks[0].Outputs'; S="--stack-name jam-ubat-bedrock-app --region ap-southeast-5 --profile sandbox"
ID=$(aws cloudformation describe-stacks $S --query "$OUT[?OutputKey=='DemoApiKeyId'].OutputValue" --output text)
SITE=$(aws cloudformation describe-stacks $S --query "$OUT[?OutputKey=='FrontendUrl'].OutputValue" --output text)
printf '%s/#demokey=%s' "$SITE" "$(aws apigateway get-api-key --api-key "$ID" --include-value --query value --output text --region ap-southeast-5 --profile sandbox)" | pbcopy
```

2. On the iPhone, in the browser used on stage (Safari or Chrome: each keeps its own; an app added to the Home
   Screen keeps its own too, so use the browser on stage): paste into the address bar → Go. The page says **"Demo key
   saved on this phone"** and the key disappears from the address bar. Then on the Mac: `pbcopy < /dev/null`.
3. Check: make a clock on that phone, then (shows today's count per key ID, not the key):

```bash
aws apigateway get-usage --usage-plan-id <DemoUsagePlanId> --start-date $(date +%F) --end-date $(date +%F) --region ap-southeast-5 --profile sandbox --query items
```

Remove it from the phone: open `<FrontendUrl>/#demokey=clear` ("Demo key removed"). Test an alarm email for free
with `set-alarm-state` (see "Alarm emails"). Do **not** test the WAF rule from the venue WiFi: going over 500 in 5
minutes blocks that address, for everyone on it, for a few minutes.

## Circuit breaker (CircuitBreaker=on, the default; 16 Dec)

When `ReadLabelUsageAlarm` (> 200 label readings an hour) or `AskUsageAlarm` (> 300 questions an hour) goes to ALARM,
it also notifies `BreakerTopic`, and `BreakerFunction` (`backend/breaker.py`):

1. slows ONLY the public usage plan to 0.2 requests/s, burst 1, and marks its description `breaker: slowed until …`
   (a second alarm sees the mark and does nothing); the demo key's plan is never touched;
2. emails the alarm address: "Jam Ubat: public traffic slowed for 1 hour";
3. creates a one-time EventBridge Scheduler schedule `<stack>-breaker-<time>` for 60 minutes later that calls it again
   and then deletes itself. Then: both usage alarms OK → limits back to 2/s, burst 5, email "back to normal"; still
   in ALARM → one more hour.

**Test it (free, no AI call; the public key is slow until you put it back):**

```bash
R="--region ap-southeast-5 --profile sandbox"
aws cloudwatch set-alarm-state --alarm-name <ReadLabelUsageAlarm name> --state-value ALARM --state-reason "Breaker test" $R
aws apigateway get-usage-plans $R --query "items[].[name,throttle.rateLimit,throttle.burstLimit,description]" --output table
aws scheduler list-schedules --name-prefix jam-ubat-bedrock-app-breaker $R
```

Expected within a minute: the public plan 0.2 / 1 with `breaker: …`, the demo plan still 2 / 5, one schedule, two
emails (the alarm and "public traffic slowed"). **Put it back by hand** (any time):

```bash
aws lambda invoke --function-name jam-ubat-bedrock-app-breaker --cli-binary-format raw-in-base64-out --payload '{"action": "restore", "force": true}' /dev/stdout $R
```

The schedule still runs later and finds nothing to do. Switch the breaker off: deploy with `CircuitBreaker=off`.

## Rotate the public key (a usage alarm says someone is scripting it)

1. A new key in the public usage plan (`ApiUsagePlanId` from the stack outputs):

```bash
R="--region ap-southeast-5 --profile sandbox"
NEW=$(aws apigateway create-api-key --name jam-ubat-public-$(date +%m%d%H%M) --enabled --query id --output text $R)
aws apigateway create-usage-plan-key --usage-plan-id <ApiUsagePlanId> --key-id "$NEW" --key-type API_KEY $R
```

2. Into the page, without printing it: write it into `frontend/config.js`, upload only that file, refresh the cache:

```bash
VAL=$(aws apigateway get-api-key --api-key "$NEW" --include-value --query value --output text $R); sed -i '' "s/apiKey: \"[^\"]*\"/apiKey: \"$VAL\"/" frontend/config.js; unset VAL
aws s3 cp frontend/config.js s3://<FrontendBucketName>/config.js --cache-control no-cache $R
aws cloudfront create-invalidation --distribution-id <DistributionId> --paths "/config.js" --profile sandbox
```

3. Turn the old key off: `aws apigateway update-api-key --api-key <ApiKeyId> --patch-operations op=replace,path=/enabled,value=false $R`.
   Phones get the new key the next time the page loads online; the demo phone keeps working on its own key. After
   the next deploy, check the old key is still off (`aws apigateway get-api-key --api-key <ApiKeyId> --query enabled $R`).

## Test

- `POST <ApiUrl>/plan` with header `x-api-key`: HTTP 200 with a JSON plan.
- Same request without the key: HTTP 403.
- `GET <FrontendUrl>`: HTTP 200.
- The error message, on purpose (costs nothing, no AI call): open the site, choose a language, press
  "Try with 5 sample labels" once, then cut the connection: Chrome DevTools → Network → **Offline** (or airplane
  mode on the phone) and press "Make the medicine clock". Each photo shows "Can't reach the service. Check the
  internet connection and try again." (in Chinese or Malay when chosen), never a raw error. Go back online and press
  again: it works. Locally the same works with `python3 dev/server.py`: stop the server (Ctrl-C) and press the button.
- What the page says for each failure (`frontend/app.js`, `api()`): no connection → "Can't reach the service…";
  Bedrock timed out after the retries (Lambda answers 504) or API Gateway stopped at 29 s (504) → "That took too
  long. Please try again."; busy (503), 500/502 (also a Lambda that ran past its 25 s) → "Something went wrong /
  busy, please try again in a moment"; no answer at all → the page stops waiting at 35 s and says "That took too long".
  Unit test: `tests/test_handlers.py` `test_bedrock_timeout_is_504_try_again`.
- Bedrock client limits (`backend/jam_ubat/reader.py`, `BEDROCK_TIMEOUTS`): 3 s to connect, 10 s per answer, up to
  3 tries in standard retry mode. A hanging call gets one fresh try (10 + 1 + 10 = 21 s), inside the Lambda's 25 s.

To redeploy in a new sandbox, paste Prompt 2 again.

Day 1 (16 Dec) step-by-step update with checks: docs/finals/day1-aws-update.md
