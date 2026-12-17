---
inclusion: always
---

# Tech: how Jam Ubat is built and deployed

## Stack
- **AWS SAM**, everything in `infra/template.yaml`: API Gateway (REST, API key + usage plans), Lambda (Python 3.13,
  arm64), S3 + CloudFront for the website, CloudWatch alarms + SNS email, a circuit breaker, Bedrock Guardrails;
  DynamoDB only when the WhatsApp alert is switched on.
- **Amazon Bedrock**, Converse API, model `global.anthropic.claude-haiku-4-5-20251001-v1:0` (why: `docs/model-choice.md`).
  Structured answers come back as forced tool calls checked by code. All prompts live in `backend/jam_ubat/prompts.py`.
- **Guardrails**: `ChatGuardrail` on Ask Jam Ubat (dose-change topic, IC masking, prompt attacks);
  `ReadGuardrail` (light content filters) on the label reading, its transcription and the translation.
- **Back end**: standard library + boto3 only (no extra packages). **Front end**: plain HTML/JS, no build step, no
  CDN; `frontend/sw.js` keeps it working offline (raise its `CACHE` version when a front-end file changes).
  Never put model text into innerHTML; use textContent.

## AWS rules
- Use AWS profile "sandbox" and region ap-southeast-5 (Malaysia) on every aws and sam command.
- Never create IAM users or access keys. Never print, store or ask for secrets. Never git push without asking.
- Never delete anything outside this project's own CloudFormation stack.
- The AWS budget is tight: live checks and evals call Bedrock and cost money; run them only when needed.

## Deploy
- `sam validate --lint --template infra/template.yaml`, then
  `sam deploy --template-file infra/template.yaml --stack-name jam-ubat-bedrock-app --resolve-s3 --capabilities CAPABILITY_IAM --region ap-southeast-5 --profile sandbox --no-confirm-changeset --no-fail-on-empty-changeset`
  with the parameter overrides in `REDEPLOY.md`. Do NOT run sam build (Lambda already has boto3).
- After a deploy: write `frontend/config.js` from the stack outputs (apiUrl = ApiUrl, apiKey from
  `aws apigateway get-api-key --api-key <ApiKeyId> --include-value`, never printed in chat), then
  `aws s3 sync frontend/ s3://<FrontendBucketName>/ --delete --cache-control no-cache` and a CloudFront invalidation of "/*".
- Then `python3 eval/live_check.py` and `python3 eval/guardrail_check.py`. Roll back: README.md, "Roll back".

## Before any change is done
- `.venv/bin/python -m unittest discover -s tests` must stay green (the system python3 lacks botocore).
- `sam validate --lint` when the template changes.
- If a prompt changes, run `python3 eval/run_eval.py --reader bedrock --model-id <ModelId>` and compare with the last report.
- Front-end changes: check them in the local preview, `python3 dev/server.py` (fake Bedrock, no AWS).
