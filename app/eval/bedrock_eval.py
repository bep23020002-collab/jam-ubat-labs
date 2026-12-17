"""Shared helpers for testing a Bedrock model locally with the app's own reader (backend/jam_ubat/reader.py).

Used by run_eval.py (the 20 + 8 made-up labels) and real_labels.py `run --model-id` (the real labels).

- MeteredClient wraps the boto3 bedrock-runtime client. It counts the tokens of EVERY model call, so the cost per label
  includes both the reading and the separate transcription, even when a reading fails (the reader then raises and
  returns no usage of its own).
- tool_choice: reader.py forces the record_label tool ({"tool": ...}). Not every model accepts that in the Converse
  API, so the eval can send {"any": {}} or leave the choice to the model ("auto") instead. Only the eval request is
  changed: backend/ is what the live app runs and stays as it is.
"""

import threading

TOOL_CHOICES = ("tool", "any", "auto")
# These errors mean the model cannot be used at all (not enabled for the account, wrong id, expired sign-in):
# stop the run instead of trying every label.
FATAL_CODES = {"AccessDeniedException", "ResourceNotFoundException", "UnrecognizedClientException",
               "ExpiredTokenException", "UnauthorizedException"}


class MeteredClient:
    """Passes converse() to the real client, with the eval's tool choice, and keeps the usage of every call."""

    demo_reader = False  # read by reader.double_check: this is a real model, so readings without copied words fail closed

    def __init__(self, client, tool_choice="tool"):
        if tool_choice not in TOOL_CHOICES:
            raise ValueError(f"tool_choice must be one of {TOOL_CHOICES}")
        self.client, self.tool_choice = client, tool_choice
        self.calls = []  # one {"kind": "read" | "check" | "count", "inputTokens", "outputTokens"} per answered call
        self._lock = threading.Lock()  # the transcription runs in another thread

    def converse(self, **request):
        system = (request.get("system") or [{}])[0].get("text", "")
        kind = "read" if "toolConfig" in request else "count" if system.startswith("Count the medicines") else "check"
        if kind == "read" and self.tool_choice != "tool":
            config = {**request["toolConfig"]}
            if self.tool_choice == "any":
                config["toolChoice"] = {"any": {}}
            else:
                config.pop("toolChoice", None)  # "auto" is the default; some models refuse the key itself
            request = {**request, "toolConfig": config}
        response = self.client.converse(**request)
        usage = response.get("usage") or {}
        with self._lock:
            self.calls.append({"kind": kind, "inputTokens": int(usage.get("inputTokens") or 0),
                               "outputTokens": int(usage.get("outputTokens") or 0)})
        return response

    def __getattr__(self, name):
        return getattr(self.client, name)

    def mark(self):
        """Where the call list is now; usage_since(mark) gives the tokens of one label."""
        with self._lock:
            return len(self.calls)

    def usage_since(self, mark=0):
        with self._lock:
            return add_up(self.calls[mark:])


def add_up(calls):
    out = {"calls": len(calls), "inputTokens": 0, "outputTokens": 0,
           "read": {"calls": 0, "inputTokens": 0, "outputTokens": 0},
           "check": {"calls": 0, "inputTokens": 0, "outputTokens": 0},
           "count": {"calls": 0, "inputTokens": 0, "outputTokens": 0}}
    for call in calls:
        for part in (out, out[call["kind"]]):
            part["inputTokens"] += call["inputTokens"]
            part["outputTokens"] += call["outputTokens"]
        out[call["kind"]]["calls"] += 1
    return out


def usage_summary(per_label):
    """per_label: {label_id: usage from usage_since}. Totals over the run, plus the average per label read."""
    total = add_up([])
    for usage in per_label.values():
        for part in ("", "read", "check", "count"):
            dst, src = (total, usage) if not part else (total[part], usage.get(part) or {"calls": 0, "inputTokens": 0, "outputTokens": 0})
            for key in ("calls", "inputTokens", "outputTokens"):
                dst[key] += src[key]
    labels = len(per_label)
    total["labels"] = labels
    total["per_label"] = {key: round(total[key] / labels, 1) if labels else 0
                          for key in ("calls", "inputTokens", "outputTokens")}
    return total


def error_code(error):
    return getattr(error, "response", {}).get("Error", {}).get("Code", "") if hasattr(error, "response") else ""


def is_fatal(error):
    return error_code(error) in FATAL_CODES


def make_client(profile="sandbox", region="ap-southeast-5", tool_choice="tool", read_timeout=60):
    """A metered bedrock-runtime client for the eval. A longer read timeout than the app's 10 s, so a slow model is
    measured instead of cut off (the report's seconds show whether it would fit the app's limits)."""
    import boto3
    from botocore.config import Config

    config = Config(connect_timeout=5, read_timeout=read_timeout, retries={"mode": "standard", "total_max_attempts": 3})
    # profile "" = the credentials in the environment (e.g. from `aws configure export-credentials`).
    client = boto3.Session(profile_name=profile or None, region_name=region).client("bedrock-runtime", config=config)
    return MeteredClient(client, tool_choice)


def usage_line(usage):
    per = usage["per_label"]
    return (f"Tokens: {usage['inputTokens']:,} in / {usage['outputTokens']:,} out in {usage['calls']} calls "
            f"({per['inputTokens']:,.0f} in / {per['outputTokens']:,.0f} out per label, reading + transcription)")
