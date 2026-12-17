"""Family link: when the patient taps "I've taken it", ONE family member gets ONE WhatsApp message.

Requirements and design: .kiro/specs/whatsapp-taken-alert/. Behind the stack parameter WhatsAppAlert (off by default).
Sent by Meta's WhatsApp Cloud API (default) or AWS End User Messaging Social: jam_ubat/whatsapp.py.

- A link is a random 128-bit id (the patient's phone and the button know it: they can only report "taken") and a
  token (kept on the family phone: it removes the link). The table keeps only their SHA-256 hashes.
- The recipient is set at deploy (WHATSAPP_RECIPIENT). Requests never carry a phone number, and none is stored or
  logged: the link stores "r1", the one slot of the server's allow-list.
- At most one message per link + Malaysian date + time of day (a conditional write), and at most
  WHATSAPP_DAILY_LIMIT messages a day in all.
"""

import hashlib
import hmac
import json
import logging
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from . import whatsapp

log = logging.getLogger(__name__)

MYT = timezone(timedelta(hours=8))
SLOTS = ("morning", "noon", "evening", "bedtime")
LINK_DAYS = 30
MARK_DAYS = 2
TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
LINK_ID = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
OFF = "Family WhatsApp alerts are not turned on."
ENDED = "This family link has ended or was removed."


class FamilyError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _digits(value):
    return sum(ch.isdigit() for ch in json.dumps(value, ensure_ascii=False))


def _conditional_failed(error):
    code = getattr(error, "response", {}).get("Error", {}).get("Code")
    return code == "ConditionalCheckFailedException"


def _event(name, **fields):
    """One log line: never the recipient's number, a link id or a token."""
    log.info(json.dumps({"event": name, **fields}))


def status(env=os.environ):
    """GET /family-link: is it on, and the recipient's label (never the number)."""
    if env.get("WHATSAPP_ALERT") != "on":
        return {"on": False}
    return {"on": True, "recipient": env.get("WHATSAPP_RECIPIENT_LABEL") or "Family", "days": LINK_DAYS}


class Family:
    def __init__(self, table, send, recipient_label, daily_limit, now=None):
        """table: a DynamoDB Table (boto3 resource) or a fake; send(slot, time) -> message id, raises on failure."""
        self.table = table
        self.send = send
        self.label = recipient_label
        self.daily_limit = daily_limit
        self.now = now or (lambda: datetime.now(timezone.utc))

    # ---------- POST /family-link ----------
    def create(self, body):
        if body.get("consent_recipient") is not True or body.get("consent_taker") is not True:
            raise FamilyError(400, "Both people must agree first: tick both boxes.")
        link_id, token = secrets.token_urlsafe(16), secrets.token_urlsafe(24)
        now = self.now()
        expires = now + timedelta(days=LINK_DAYS)
        self.table.put_item(Item={
            "pk": f"link#{_hash(link_id)}", "token_hash": _hash(token), "recipient": "r1",
            "created": int(now.timestamp()), "consent_recipient": now.isoformat(timespec="seconds"),
            "consent_taker": now.isoformat(timespec="seconds"), "expires": int(expires.timestamp()),
        }, ConditionExpression="attribute_not_exists(pk)")
        _event("family_link", action="created")
        return {"id": link_id, "token": token, "expires": expires.astimezone(MYT).date().isoformat(),
                "recipient": self.label}

    # ---------- DELETE /family-link/{id} ----------
    def remove(self, link_id, body):
        token = body.get("token")
        if not isinstance(token, str) or not token:
            raise FamilyError(400, "Send the link's token.")
        item = self._link(link_id)
        if not hmac.compare_digest(str(item.get("token_hash", "")), _hash(token)):
            raise FamilyError(403, "Only the phone that made this link can remove it.")
        self.table.delete_item(Key={"pk": f"link#{_hash(link_id)}"})
        _event("family_link", action="removed")
        return {"removed": True}

    # ---------- POST /family-link/{id}/taken ----------
    def taken(self, link_id, body):
        if set(body) - {"slot", "time"} or any(_digits(value) >= 7 for value in body.values()):
            raise FamilyError(400, "Send only the time of day and the time, never a phone number.")
        slot = body.get("slot")
        if slot not in SLOTS:
            raise FamilyError(400, f"slot must be one of: {', '.join(SLOTS)}.")
        now = self.now()
        local = now.astimezone(MYT)
        time = body.get("time") or local.strftime("%H:%M")
        if not isinstance(time, str) or not TIME.match(time):
            raise FamilyError(400, "time must be HH:MM.")
        self._link(link_id)

        stamp = int(now.timestamp())
        mark = f"sent#{_hash(link_id)}#{local.date().isoformat()}#{slot}"
        try:
            self.table.put_item(Item={"pk": mark, "time": time, "at": stamp,
                                      "expires": stamp + MARK_DAYS * 86400},
                                ConditionExpression="attribute_not_exists(pk)")
        except Exception as error:
            if not _conditional_failed(error):
                raise
            _event("family_taken", slot=slot, status="already")
            return {"status": "already"}

        try:
            self.table.update_item(
                Key={"pk": f"count#{local.date().isoformat()}"},
                UpdateExpression="SET expires = :expires ADD n :one",
                ConditionExpression="attribute_not_exists(n) OR n < :limit",
                ExpressionAttributeValues={":one": 1, ":limit": self.daily_limit,
                                           ":expires": stamp + MARK_DAYS * 86400})
        except Exception as error:
            self.table.delete_item(Key={"pk": mark})
            if not _conditional_failed(error):
                raise
            _event("family_taken", slot=slot, status="failed", reason="limit")
            return {"status": "failed", "reason": "limit"}

        try:
            self.send(slot, time)
        except Exception as error:   # the class name only: an error text could carry the number
            self.table.delete_item(Key={"pk": mark})   # so a retry (the phone's Try again, the button) can send
            http = getattr(error, "status", None)   # Meta's HTTP status (whatsapp.SendError), nothing else
            _event("family_taken", slot=slot, status="failed", reason="send", error=type(error).__name__,
                   **({"http": http} if isinstance(http, int) else {}))
            return {"status": "failed", "reason": "send"}
        _event("family_taken", slot=slot, status="sent")
        return {"status": "sent"}

    def _link(self, link_id):
        """The link item, or 410 at once when unknown, removed or past its 30 days (TTL deletes only later)."""
        if not isinstance(link_id, str) or not LINK_ID.match(link_id):
            raise FamilyError(410, ENDED)
        item = self.table.get_item(Key={"pk": f"link#{_hash(link_id)}"}).get("Item")
        if not item or int(item.get("expires", 0)) <= int(self.now().timestamp()):
            raise FamilyError(410, ENDED)
        return item


def from_env(env=os.environ, table=None, client=None, ssm=None, post=None):
    """The service as configured by the stack, or None when the switch is off.
    WHATSAPP_SENDER: meta (default; WhatsApp Cloud API, token from SSM) or aws (End User Messaging Social).
    client / ssm / post: fakes for tests (the AWS client, the SSM client, the HTTP POST)."""
    if env.get("WHATSAPP_ALERT") != "on":
        return None
    if table is None:
        import boto3  # imported here so the rest of the project runs without boto3
        table = boto3.resource("dynamodb").Table(env["FAMILY_TABLE"])
    recipient = env["WHATSAPP_RECIPIENT"]
    version = env.get("META_API_VERSION") or "v22.0"
    fallback = env.get("WHATSAPP_FALLBACK_TEMPLATE") or ""
    text_mode = fallback == whatsapp.TEXT_MODE   # plan B: free-form text (Meta's 24-hour window, see whatsapp.py)
    if fallback and not text_mode:   # until our template is approved: e.g. Meta's hello_world, no variables
        template, language, variables = fallback, env.get("WHATSAPP_FALLBACK_LANGUAGE") or "en_US", False
    else:
        template, language, variables = (env.get("WHATSAPP_TEMPLATE") or "jamubat_taken",
                                         env.get("WHATSAPP_TEMPLATE_LANGUAGE") or "en", True)

    def message(slot, time):
        if text_mode:
            return whatsapp.text_message(recipient, language, slot, time)
        return whatsapp.template_message(recipient, template, language, slot, time, variables)

    if (env.get("WHATSAPP_SENDER") or "meta") == "aws":
        if client is None:
            client = whatsapp.make_client()

        def send(slot, time):
            return whatsapp.send(client, env["WHATSAPP_PHONE_NUMBER_ARN"], message(slot, time), version)
    else:
        token = whatsapp.SsmToken(env["WHATSAPP_TOKEN_PARAMETER"], client=ssm)
        phone_number_id = env["META_PHONE_NUMBER_ID"]

        def send(slot, time):
            payload = message(slot, time)
            try:
                return whatsapp.send_meta(phone_number_id, token(), payload, version,
                                          **({"post": post} if post else {}))
            except whatsapp.SendError as error:
                if error.status == 401:   # expired or replaced token: read the parameter again next time
                    token.forget()
                raise

    return Family(table, send, env.get("WHATSAPP_RECIPIENT_LABEL") or "Family",
                  int(env.get("WHATSAPP_DAILY_LIMIT") or 40))
