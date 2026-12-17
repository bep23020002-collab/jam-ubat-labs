"""WhatsApp: ONE approved template to ONE recipient set at deploy, by one of two senders (stack parameter
WhatsAppSender):
  meta (default) - Meta's WhatsApp Cloud API (graph.facebook.com), e.g. Meta's free test number; the access token is
                   read at run time from an SSM SecureString whose NAME is a stack parameter (never in code or logs).
  aws            - AWS End User Messaging Social, SendWhatsAppMessage (a number linked in the AWS console).

The template on Meta (category Utility, one language), e.g. jamubat_taken in English:
    Jam Ubat update: the {{1}} medicine was marked as taken at {{2}}. No reply is needed.
{{1}} is the time of day in the template's language, {{2}} the time (HH:MM). No medicine or patient names.

Plan B while the template waits for Meta's review (WhatsAppFallbackTemplate=text): the same words as a free-form text
message (text_message). Meta delivers free-form text only within 24 hours after the recipient last wrote to our
business number, so before a demo the family phone sends "hi" to it; outside that window Meta answers 400 and the
send stays "not sent" (family.py removes the sent mark; a 4xx is not retried).
"""

import json
import time
import urllib.error
import urllib.request

# The app's own words for the four times of day (frontend/i18n.js), lower case, by template language.
SLOT_WORDS = {
    "en": {"morning": "morning", "noon": "noon", "evening": "evening", "bedtime": "bedtime"},
    "ms": {"morning": "pagi", "noon": "tengah hari", "evening": "malam", "bedtime": "sebelum tidur"},
    "zh": {"morning": "早上", "noon": "中午", "evening": "晚上", "bedtime": "睡前"},
}
# Plan B text: word for word the approved template (English), translated for ms and zh; no medicine or patient names.
TEXT_BODY = {
    "en": "Jam Ubat update: the {slot} medicine was marked as taken at {time}. No reply is needed.",
    "ms": "Kemas kini Jam Ubat: ubat {slot} telah ditanda sebagai sudah dimakan pada {time}. Tidak perlu membalas.",
    "zh": "Jam Ubat 更新：{slot}的药已记录为吃过了，时间 {time}。不需要回复。",
}
TEXT_MODE = "text"   # WhatsAppFallbackTemplate=text
SEND_TIMEOUTS = {"connect_timeout": 3, "read_timeout": 10, "retries": {"mode": "standard", "total_max_attempts": 2}}
META_TIMEOUT = 5          # seconds per try
META_TRIES = 2            # one retry, only for no answer, 429 or 5xx
TOKEN_SECONDS = 300       # the token is read again after 5 minutes (a renewed token needs no redeploy)


class SendError(Exception):
    """A send that failed. It carries only the HTTP status (0 = no answer): never the token, the number or Meta's text."""

    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.status = status


def template_message(recipient, template, language, slot, time, variables=True):
    """Meta's message payload for one template message. language is Meta's code: en, en_US, ms, zh_CN ...
    variables=False: a template without variables, e.g. Meta's hello_world while our own is not approved yet."""
    message = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "template",
        "template": {"name": template, "language": {"code": language}},
    }
    if not variables:
        return message
    words = SLOT_WORDS.get(language.split("_")[0].lower(), SLOT_WORDS["en"])
    message["template"]["components"] = [{"type": "body", "parameters": [{"type": "text", "text": words[slot]},
                                                                          {"type": "text", "text": time}]}]
    return message


def text_message(recipient, language, slot, time):
    """Meta's payload for one free-form text message (plan B). language as for the template: en, ms, zh_CN ..."""
    code = language.split("_")[0].lower()
    words = SLOT_WORDS.get(code, SLOT_WORDS["en"])
    body = TEXT_BODY.get(code, TEXT_BODY["en"]).format(slot=words[slot], time=time)
    return {"messaging_product": "whatsapp", "recipient_type": "individual", "to": recipient,
            "type": "text", "text": {"body": body}}


def make_client(region=None):
    import boto3  # imported here so the rest of the project runs without boto3
    from botocore.config import Config
    return boto3.client("socialmessaging", region_name=region, config=Config(**SEND_TIMEOUTS))


def send(client, phone_number_arn, payload, meta_api_version):
    """-> the message id End User Messaging Social gives back. "Sent" means accepted, not delivered."""
    response = client.send_whatsapp_message(originationPhoneNumberId=phone_number_arn, metaApiVersion=meta_api_version,
                                            message=json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    return response.get("messageId")


# ---------- Meta's WhatsApp Cloud API ----------
def _post(url, data, headers, timeout):
    """-> (HTTP status, body bytes); status 0 when there was no answer."""
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, b""


def send_meta(phone_number_id, token, payload, version, post=_post, sleep=time.sleep):
    """POST https://graph.facebook.com/<version>/<phone number id>/messages -> the message id ("sent" = accepted)."""
    url = f"https://graph.facebook.com/{version}/{phone_number_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for attempt in range(META_TRIES):
        status, body = post(url, data, headers, META_TIMEOUT)
        if 200 <= status < 300:
            try:
                return (json.loads(body).get("messages") or [{}])[0].get("id")
            except ValueError:
                return None
        if attempt + 1 == META_TRIES or not (status == 0 or status == 429 or status >= 500):
            raise SendError(status)
        sleep(0.5)


class SsmToken:
    """The Meta access token from an SSM SecureString, read at run time and kept for TOKEN_SECONDS."""

    def __init__(self, name, client=None, clock=time.monotonic):
        self.name = name
        self.client = client
        self.clock = clock
        self.value = None
        self.read_at = 0.0

    def __call__(self):
        if self.value is None or self.clock() - self.read_at > TOKEN_SECONDS:
            if self.client is None:
                import boto3  # imported here so the rest of the project runs without boto3
                self.client = boto3.client("ssm")
            self.value = self.client.get_parameter(Name=self.name, WithDecryption=True)["Parameter"]["Value"].strip()
            self.read_at = self.clock()
        return self.value

    def forget(self):
        """After a 401 (an expired token): read the parameter again next time."""
        self.value = None
