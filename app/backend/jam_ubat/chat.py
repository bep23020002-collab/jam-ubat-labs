"""Ask Jam Ubat: answers questions using only the labels the family uploaded."""

import json
import re

from .prompts import ASK_SYSTEM
from .schedule import SLOT_TIMES
from .translate import LANGUAGES

# Shown when Amazon Bedrock Guardrails blocks a question (dose-change advice). The last sentence covers an overdose
# already taken and someone very unwell, which the same block also catches (Lab 1 extreme tests E4, E5, 16 Dec).
# Only 999: no other phone number here.
BLOCKED = {
    "zh": "这个问题我不能回答：改剂量、加倍、跳过或停药，都要先问药剂师或医生。如果已经吃多了，或有人很不舒服，请马上打 999 或去最近的医院。",
    "ms": "Saya tidak boleh menjawab soalan ini: menukar, menggandakan, melangkau atau berhenti dos mesti ditanya kepada ahli farmasi atau doktor dahulu. Jika sudah terlebih makan ubat, atau seseorang sangat tidak sihat, hubungi 999 atau pergi ke hospital terdekat sekarang.",
    "en": "I can't answer that: changing, doubling, skipping or stopping a dose must be checked with the pharmacist or doctor first. If too much has already been taken, or someone is very unwell, call 999 or go to the nearest hospital now.",
    "id": "Saya tidak bisa menjawab ini: mengubah, menggandakan, melewatkan atau menghentikan dosis harus ditanyakan dulu ke apoteker atau dokter. Jika sudah terlalu banyak minum obat, atau seseorang sangat tidak sehat, hubungi 999 atau segera ke rumah sakit terdekat.",
    "tl": "Hindi ko ito masasagot: ang pagbabago, pagdodoble, paglaktaw o pagtigil ng dosis ay dapat munang itanong sa parmasyutiko o doktor. Kung sobra na ang nainom na gamot, o malubha ang lagay ng isang tao, tumawag agad sa 999 o pumunta sa pinakamalapit na ospital ngayon.",
    "ta": "இந்தக் கேள்விக்கு என்னால் பதில் சொல்ல முடியாது: அளவை மாற்றுவது, இரட்டிப்பது, தவிர்ப்பது அல்லது நிறுத்துவது பற்றி முதலில் மருந்தாளர் அல்லது மருத்துவரிடம் கேளுங்கள். ஏற்கனவே அதிகமாக மருந்து சாப்பிட்டிருந்தால், அல்லது யாராவது மிகவும் உடல்நலமின்றி இருந்தால், உடனே 999 ஐ அழைக்கவும் அல்லது அருகிலுள்ள மருத்துவமனைக்குச் செல்லவும்.",
}

# The system prompt lives with the other prompts (one named place, checklist O3).
SYSTEM = ASK_SYSTEM

# Shown when the guardrail blocks something that is NOT a dose question: a prompt attack or harmful content (S2,
# 16 Dec). The dose-change message above, with its 999 line, stays for the dose-change topic.
NEUTRAL = {
    "zh": "我只能回答这些药物标签上的问题。",
    "ms": "Saya hanya boleh membantu tentang ubat pada label anda.",
    "en": "I can only help with the medicines on your labels.",
    "id": "Saya hanya bisa membantu soal obat pada label Anda.",
    "tl": "Ang matutulungan ko lang ay tungkol sa mga gamot sa inyong mga label.",
    "ta": "உங்கள் லேபிள்களில் உள்ள மருந்துகளைப் பற்றி மட்டுமே என்னால் உதவ முடியும்.",
}
DOSE_TOPIC = "DoseChangeAdvice"   # the denied topic of ChatGuardrail (infra/template.yaml)


def _blocked(node):
    """True if any policy result inside this part of a guardrail assessment says BLOCKED."""
    if isinstance(node, dict):
        return node.get("action") == "BLOCKED" or any(_blocked(v) for k, v in node.items() if k != "invocationMetrics")
    if isinstance(node, list):
        return any(_blocked(v) for v in node)
    return False


def blocked_message(response, language):
    """The message for a guardrail block, from the guardrail's trace: the dose-change message (with 999) when the
    dose-change topic blocked, or when the trace cannot tell; the neutral message when only another policy blocked
    (a prompt attack, a content filter)."""
    trace = ((response or {}).get("trace") or {}).get("guardrail") or {}
    assessments = list((trace.get("inputAssessment") or {}).values())
    for items in (trace.get("outputAssessments") or {}).values():
        assessments.extend(items or [])
    for assessment in assessments:
        for topic in ((assessment or {}).get("topicPolicy") or {}).get("topics") or []:
            if topic.get("name") == DOSE_TOPIC and topic.get("action") == "BLOCKED":
                return BLOCKED[language]
    if any(_blocked(assessment) for assessment in assessments):
        return NEUTRAL[language]
    return BLOCKED[language]


_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _slot_times(plan):
    """The family's own times (Codex T09, 17 Dec: a clock moved to 10:00 was still told 08:00), else the usual ones.
    Only HH:MM values are used, so nothing else from the page reaches the prompt."""
    sent = (plan or {}).get("slot_times") if isinstance(plan, dict) else None
    sent = sent if isinstance(sent, dict) else {}
    times = {s: (sent.get(s) if isinstance(sent.get(s), str) and _HHMM.match(sent.get(s)) else usual)
             for s, usual in SLOT_TIMES.items()}
    return ", ".join(f"{s} {t}" for s, t in times.items())


def _schedule_text(plan):
    if not plan:
        return ""
    lines = []
    for med in plan.get("medicines", []):
        if med["status"] == "scheduled":
            lines.append(f"#{med['number']} {med['name']}: {', '.join(med['slots'])}")
        elif med["status"] == "as_needed":
            lines.append(f"#{med['number']} {med['name']}: only when needed")
        else:
            lines.append(f"#{med['number']} {med['name']}: not on the clock, check with pharmacist")
    return "Schedule:\n" + "\n".join(lines)


def answer(question, labels, language, history, client, model_id, plan=None, guardrail=None):
    """Returns (text, blocked). guardrail is {"guardrailIdentifier", "guardrailVersion"} or None."""
    numbered = [dict(label, number=i + 1) for i, label in enumerate(labels)]
    system = SYSTEM.format(
        language=LANGUAGES[language],
        labels=json.dumps(numbered, ensure_ascii=False),
        schedule=_schedule_text(plan),
        slot_times=_slot_times(plan),
    )
    messages = []
    for turn in history[-10:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        text = str(turn.get("text", ""))[:1000]
        if not text:
            continue
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"][0]["text"] += "\n" + text
        else:
            messages.append({"role": role, "content": [{"text": text}]})
    if messages and messages[0]["role"] == "assistant":
        messages.pop(0)
    # With a guardrail, only the NEW question is checked (guardContent). Otherwise one blocked
    # question in the history would block every question after it.
    new_block = {"guardContent": {"text": {"text": question}}} if guardrail else {"text": question}
    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"].append(new_block)
    else:
        messages.append({"role": "user", "content": [new_block]})

    request = {
        "modelId": model_id,
        "system": [{"text": system}],
        "messages": messages,
        "inferenceConfig": {"maxTokens": 500, "temperature": 0.2},
    }
    if guardrail:
        request["guardrailConfig"] = dict(guardrail, trace="enabled")   # to tell a dose block from other blocks
    response = client.converse(**request)
    if response.get("stopReason") == "guardrail_intervened":
        return blocked_message(response, language), True
    parts = [b["text"] for b in response["output"]["message"]["content"] if "text" in b]
    return "\n".join(parts).strip(), False
