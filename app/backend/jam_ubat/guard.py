"""The light Bedrock Guardrail on the label reading, its double-check transcription and the translation of printed
notes (infra/template.yaml ReadGuardrail: content filters only, LOW strength, no denied topics, no PII masking).

Ask Jam Ubat has its own guardrail (ChatGuardrail: dose-change topic + IC masking) and does not use this module.

What it can check (AWS docs, "Use a guardrail with the Converse API"): text in the messages and the model's text
answer. It does NOT evaluate the system prompt (no guardContent here) or the arguments of a tool call the model makes
(toolUse.input), and with text-only filters it does not look at the photos. So in practice it checks the
transcription's text (everything readable on the photo) and the printed notes sent for translation.
"""

import os

INTERVENED = "guardrail_intervened"   # Converse stopReason when the guardrail blocks a call


class Blocked(Exception):
    """The guardrail stopped a call. `usage` keeps that call's tokens, so the cost is still counted."""

    def __init__(self, where, usage=None, guardrail=None):
        super().__init__(f"guardrail blocked the {where}")
        self.where = where
        self.usage = usage or {}
        self.guardrail = guardrail or {"units": 0, "ms": 0}


def from_env():
    """{"guardrailIdentifier", "guardrailVersion"} from READ_GUARDRAIL_ID / _VERSION, or None when the ID is empty
    (stack parameter LabelGuardrail=off): switching it off is only a parameter change."""
    guardrail_id = (os.environ.get("READ_GUARDRAIL_ID") or "").strip()
    if not guardrail_id:
        return None
    return {"guardrailIdentifier": guardrail_id, "guardrailVersion": os.environ.get("READ_GUARDRAIL_VERSION") or "DRAFT"}


def config(guardrail):
    """The Converse guardrailConfig. The trace is on so each answer reports the text units used (the cost)."""
    return {"guardrailIdentifier": guardrail["guardrailIdentifier"],
            "guardrailVersion": guardrail["guardrailVersion"], "trace": "enabled"}


def metrics(response):
    """{"units": text units billed, "ms": guardrail processing time} for one Converse answer, from its trace.
    0 when there is no trace (no guardrail, or the field is missing)."""
    trace = ((response or {}).get("trace") or {}).get("guardrail") or {}
    assessments = list((trace.get("inputAssessment") or {}).values())
    for items in (trace.get("outputAssessments") or {}).values():
        assessments.extend(items or [])
    units = ms = 0
    for assessment in assessments:
        invocation = (assessment or {}).get("invocationMetrics") or {}
        usage = invocation.get("usage") or {}
        units += sum(int(value or 0) for key, value in usage.items() if key.endswith("Units") and "Free" not in key)
        ms += int(invocation.get("guardrailProcessingLatency") or 0)
    return {"units": units, "ms": ms}


def add(*parts):
    """Adds up metrics() of several calls."""
    return {"units": sum(p.get("units", 0) for p in parts), "ms": sum(p.get("ms", 0) for p in parts)}
