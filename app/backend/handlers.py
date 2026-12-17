"""Lambda handlers behind API Gateway (REST API, stage prod).

  POST /read-label  {"image_base64": "...", "format": "jpeg"}            -> {"label", "problems", "seconds"}
  POST /plan        {"labels": [...], "language": "zh", "today": "YYYY-MM-DD"} -> {"plan", "notes"}
  POST /ask         {"question", "labels", "language", "history", "plan"} -> {"text"}
  POST /calendar    form ics=...  -> 303 to GET /calendar/<sealed>/jam-ubat-alarms.ics (iPhone alarms; no API key,
                    no AI: see calendar_echo.py)
  GET/POST /family-link, DELETE /family-link/{id}, POST /family-link/{id}/taken {"slot", "time"}
                    -> the family WhatsApp alert (jam_ubat/family.py), only when WhatsAppAlert is on

Photos are only held in memory and never stored. Errors return a short message;
details go to CloudWatch Logs.
"""

import base64
import binascii
import json
import logging
import os
from datetime import date, datetime, timedelta, timezone

import calendar_echo
from jam_ubat import chat, guard, schedule, translate
from jam_ubat import family as family_link
from jam_ubat.reader import make_client, read_label as read_one
from jam_ubat.schema import normalize

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_IMAGE_BYTES = 3_700_000  # Bedrock image limit is 3.75 MB
MAX_LABELS = 10
MAX_EXTRA_PHOTOS = 1  # one photo of the box, for a label without the strength
MAX_QUESTION = 500
FORMATS = {"jpeg", "png", "webp", "gif"}
MYT = timezone(timedelta(hours=8))

_client = None
_family = None   # family_link.Family, made on first use (tests put one with fakes here)


def bedrock():
    global _client
    if _client is None:
        _client = make_client()
    return _client


class BadRequest(Exception):
    pass


def _reply(status, payload):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": os.environ.get("ALLOWED_ORIGIN", "*"),
        },
        "body": json.dumps(payload, ensure_ascii=False),
    }


def _body(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        body = json.loads(raw)
    except ValueError:
        raise BadRequest("Send a JSON body.")
    if not isinstance(body, dict):
        raise BadRequest("Send a JSON object.")
    return body


def _language(body):
    language = body.get("language", "en")
    if language not in translate.LANGUAGES:
        raise BadRequest(f"language must be one of: {', '.join(translate.LANGUAGES)}.")
    return language


def _labels(body):
    labels = body.get("labels")
    if not isinstance(labels, list) or not 1 <= len(labels) <= MAX_LABELS:
        raise BadRequest(f"Send 1 to {MAX_LABELS} labels.")
    return [normalize(label if isinstance(label, dict) else {}, allow_confirmed=True)[0] for label in labels]


def _guard(handler):
    def wrapped(event, context):
        try:
            return _reply(200, handler(_body(event)))
        except BadRequest as error:
            return _reply(400, {"error": str(error)})
        except Exception as error:  # never send a stack trace to the browser
            name = type(error).__name__
            # The class name only: no message or stack trace in the logs (they could quote what someone sent).
            log.error(json.dumps({"event": "error", "handler": handler.__name__, "error": name}))
            if "Throttling" in name or "ServiceUnavailable" in name:
                return _reply(503, {"error": "The AI service is busy. Please try again in a moment."})
            if "Timeout" in name:  # botocore ReadTimeoutError / ConnectTimeoutError after the retries (reader.py)
                return _reply(504, {"error": "That took too long. Please try again."})
            return _reply(502, {"error": "Something went wrong reading this. Please try again."})
    return wrapped


def _photo(item):
    """One uploaded photo -> (bytes, format), or BadRequest."""
    data = item.get("image_base64") or ""
    if "," in data[:100]:
        data = data.split(",", 1)[1]  # accept a data: URL too
    image_format = (item.get("format") or "jpeg").lower().replace("jpg", "jpeg")
    if image_format not in FORMATS:
        raise BadRequest("format must be jpeg, png, webp or gif.")
    try:
        image = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError):
        raise BadRequest("image_base64 is not valid base64.")
    if not image:
        raise BadRequest("Send a photo.")
    if len(image) > MAX_IMAGE_BYTES:
        raise BadRequest("Photo is too large. Please use a smaller photo.")
    return image, image_format


@_guard
def read_label(body):
    image, image_format = _photo(body)
    extras = body.get("extra") or []
    if not isinstance(extras, list) or len(extras) > MAX_EXTRA_PHOTOS:
        raise BadRequest(f"Send at most {MAX_EXTRA_PHOTOS} extra photo (the box).")
    extra = [_photo(e if isinstance(e, dict) else {}) for e in extras]
    result = read_one(image, image_format, model_id=os.environ["MODEL_ID"], client=bedrock(), extra_images=extra,
                      guardrail=guard.from_env())
    blocked = bool(result.get("blocked"))
    log.info(json.dumps({"event": "read_label", "extra_photos": len(extra), "seconds": round(result["seconds"], 2),
                         "problems": len(result["problems"]), "blocked": blocked, "usage": result.get("usage", {})}))
    usage = result.get("usage", {})
    guarded = usage.get("guardrail") or {}
    # Tokens of both model calls and the guardrail's text units, so a measurement script can add up the real cost per
    # label (nothing personal). blocked: the content filter stopped it; the label comes back unread.
    return {"label": result["label"], "problems": result["problems"], "seconds": round(result["seconds"], 2),
            "blocked": blocked,
            "usage": {"inputTokens": usage.get("inputTokens", 0), "outputTokens": usage.get("outputTokens", 0),
                      "calls": usage.get("calls", 1), "guardrailUnits": guarded.get("units", 0),
                      "guardrailMs": guarded.get("ms", 0)}}


@_guard
def plan(body):
    labels = _labels(body)
    language = _language(body)
    today = None
    if body.get("today"):
        try:
            today = date.fromisoformat(str(body["today"]))
        except ValueError:
            raise BadRequest("today must be YYYY-MM-DD.")
    today = today or datetime.now(MYT).date()
    result = {"plan": schedule.build_plan(labels, today), "notes": {}}
    try:
        result["notes"] = translate.notes(labels, language, bedrock(), os.environ["MODEL_ID"], guard.from_env())
    except guard.Blocked:   # the content filter stopped it: the page shows the notes as printed
        log.info(json.dumps({"event": "plan", "translation": "blocked"}))
    except Exception as error:  # the page shows the printed text instead; the class name only in the logs
        log.warning(json.dumps({"event": "plan", "translation": "failed", "error": type(error).__name__}))
    return result


@_guard
def ask(body):
    question = str(body.get("question") or "").strip()
    if not question:
        raise BadRequest("Type a question.")
    if len(question) > MAX_QUESTION:
        raise BadRequest(f"Please keep the question under {MAX_QUESTION} characters.")
    labels = _labels(body)
    language = _language(body)
    history = body.get("history") if isinstance(body.get("history"), list) else []
    plan_data = body.get("plan") if isinstance(body.get("plan"), dict) else None
    if plan_data is None:
        plan_data = schedule.build_plan(labels, datetime.now(MYT).date())
    guardrail = None
    if os.environ.get("GUARDRAIL_ID"):
        guardrail = {"guardrailIdentifier": os.environ["GUARDRAIL_ID"],
                     "guardrailVersion": os.environ.get("GUARDRAIL_VERSION", "DRAFT")}
    text, blocked = chat.answer(question, labels, language, history, bedrock(),
                                os.environ.get("CHAT_MODEL_ID") or os.environ["MODEL_ID"], plan_data, guardrail)
    log.info(json.dumps({"event": "ask", "blocked": blocked, "language": language}))
    return {"text": text, "blocked": blocked}


def calendar(event, context):
    """iPhone alarms on AWS (backend/calendar_echo.py): POST /calendar answers 303 to a short-lived address that
    serves the same calendar file to any GET. No API key: Safari and Chrome post a plain form and fetch the address
    again with nothing added. The secret comes from the stack parameter CalendarSecret (never in the code)."""
    secret = os.environ.get("CALENDAR_SECRET") or ""
    try:
        if len(secret) < 32:
            status, content_type, body, headers = 503, calendar_echo.TEXT, b"Calendar links are not set up.", []
        elif event.get("httpMethod") == "POST":
            raw = event.get("body") or ""
            data = base64.b64decode(raw) if event.get("isBase64Encoded") else raw.encode("utf-8")
            path = ((event.get("requestContext") or {}).get("path") or "/calendar").rstrip("/")
            status, content_type, body, headers = calendar_echo.start(data[:calendar_echo.MAX_BYTES + 1], secret,
                                                                      base=f"{path}/")
        else:
            token = (event.get("pathParameters") or {}).get("token") or ""
            status, content_type, body, headers = calendar_echo.serve_token(token, secret)
    except Exception as error:  # an unexpected error: the class name only (Lambda would log the whole stack trace)
        log.error(json.dumps({"event": "error", "handler": "calendar", "error": type(error).__name__}))
        status, content_type, body, headers = 500, calendar_echo.TEXT, b"Something went wrong. Please try again.", []
    log.info(json.dumps({"event": "calendar", "method": event.get("httpMethod"), "status": status}))
    return {"statusCode": status, "headers": {"Content-Type": content_type, **dict(headers)},
            "body": body.decode("utf-8")}


def family(event, context):
    """The family WhatsApp alert (.kiro/specs/whatsapp-taken-alert). Off unless the stack has WhatsAppAlert=on.
    Logs never hold the recipient's number, a link id or a token (jam_ubat/family.py)."""
    global _family
    method = event.get("httpMethod")
    resource = event.get("resource") or ""
    link_id = (event.get("pathParameters") or {}).get("id") or ""
    try:
        if method == "GET" and resource == "/family-link":
            return _reply(200, family_link.status())
        if _family is None:
            _family = family_link.from_env()
        if _family is None:
            return _reply(404, {"error": family_link.OFF})
        body = _body(event)
        if method == "POST" and resource == "/family-link":
            return _reply(200, _family.create(body))
        if method == "DELETE" and resource == "/family-link/{id}":
            return _reply(200, _family.remove(link_id, body))
        if method == "POST" and resource == "/family-link/{id}/taken":
            return _reply(200, _family.taken(link_id, body))
        return _reply(404, {"error": "Not found."})
    except BadRequest as error:
        return _reply(400, {"error": str(error)})
    except family_link.FamilyError as error:
        return _reply(error.status, {"error": error.message})
    except Exception as error:  # the class name only, never the message: it could carry a number
        log.error(json.dumps({"event": "family", "error": type(error).__name__}))
        return _reply(502, {"error": "Something went wrong. Please try again."})
