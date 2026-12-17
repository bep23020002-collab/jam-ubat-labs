# Code lock: Grand Finale submission (17 Dec 2026, ~21:15 MYT)

The app below is the version we present and demo on 18 Dec. No change after this commit.

| | |
|---|---|
| Live app | https://d1zyqmmsa9kfhx.cloudfront.net (website cache `jamubat-v33`) |
| Private repo commit at the lock | `58f314f` (tag `last-working-2026-12-17f`); this `app/` folder is a clean copy of it |
| Model | Claude Haiku 4.5 on Amazon Bedrock: `global.anthropic.claude-haiku-4-5-20251001-v1:0` |
| Guardrail on Ask | ID `00mxdrm82rtm`, version `2`: denied topic DoseChangeAdvice, prompt-attack and content filters, Malaysian IC masking |
| Guardrail on label readings | ID `pkmwcr5gmymg`, version `1` (light filters) |
| Region | ap-southeast-5 (Malaysia) |
| Improvement since Round 1 | Several labels in one photo are counted and held off the clock (made-up test: 4 medicines silently missing before, 0 now); spec in `.kiro/specs/several-labels-held/` |
