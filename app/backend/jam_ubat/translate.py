"""Translate the free text printed on labels (what it is for, warnings) into the clock language the family picked.

Everything else on the clock comes from fixed phrases in the web page, so only
this printed text needs the model. If the call fails, the original text is shown.
"""

import json

from . import guard
from .prompts import TRANSLATE_SYSTEM

LANGUAGES = {"zh": "Simplified Chinese", "ms": "Bahasa Melayu", "en": "English", "ta": "Tamil",
             "id": "Bahasa Indonesia", "tl": "Tagalog (Filipino)"}
TOOL = "record_translations"

SYSTEM = TRANSLATE_SYSTEM   # the prompt lives with the other prompts (one named place, checklist O3)

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "indication": {"type": ["string", "null"]},
                    "warnings": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["number", "indication", "warnings"],
            },
        },
    },
    "required": ["items"],
}


def notes(labels, language, client, model_id, guardrail=None):
    """Return {number: {"indication": str|None, "warnings": [str]}} in the chosen language.

    guardrail: optional {"guardrailIdentifier", "guardrailVersion"} (the light content filters). It checks the printed
    notes sent here; the translation comes back in a forced tool call, which guardrails do not evaluate. If it stops
    the call, guard.Blocked is raised and the page shows the notes as printed."""
    source = []
    for i, label in enumerate(labels):
        indication = label.get("indication")
        warnings = label.get("warnings") or []
        if indication or warnings:
            source.append({"number": i + 1, "indication": indication, "warnings": warnings})
    if not source:
        return {}

    request = {
        "modelId": model_id,
        "system": [{"text": SYSTEM.format(language=LANGUAGES[language], tool=TOOL)}],
        "messages": [{"role": "user", "content": [{"text": json.dumps(source, ensure_ascii=False)}]}],
        "toolConfig": {
            "tools": [{"toolSpec": {"name": TOOL, "description": "Record the translated notes.",
                                    "inputSchema": {"json": SCHEMA}}}],
            "toolChoice": {"tool": {"name": TOOL}},
        },
        "inferenceConfig": {"maxTokens": 1200, "temperature": 0},
    }
    if guardrail:
        request["guardrailConfig"] = guard.config(guardrail)
    response = client.converse(**request)
    if response.get("stopReason") == guard.INTERVENED:
        raise guard.Blocked("translation", response.get("usage") or {}, guard.metrics(response))
    wanted = {item["number"] for item in source}
    result = {}
    for block in response["output"]["message"]["content"]:
        if "toolUse" in block and block["toolUse"]["name"] == TOOL:
            for item in block["toolUse"]["input"].get("items", []):
                number = item.get("number")
                if number in wanted:
                    result[number] = {
                        "indication": item.get("indication"),
                        "warnings": [str(w) for w in item.get("warnings") or []][:5],
                    }
    return result
