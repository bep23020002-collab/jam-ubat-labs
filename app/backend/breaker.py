"""Automatic circuit breaker (BreakerFunction): when a usage alarm says the public key is being used far more than
normal (ReadLabelUsageAlarm > 200 label readings an hour, AskUsageAlarm > 300 questions an hour), slow ONLY the public
usage plan for an hour, email the team, and put it back by itself. Zero cost while idle (no WAF, nothing running).

  - Slow:    the public plan's throttle goes to SLOW_RATE / SLOW_BURST (0.2 requests/s, burst 1) and its description
             is marked "breaker: ...". The demo key has its own plan and is never touched (no permission either).
  - Restore: a one-time EventBridge Scheduler schedule calls this function again after SLOW_MINUTES (60) and then
             deletes itself (ActionAfterCompletion DELETE). If a usage alarm is still in ALARM then, it slows for
             another hour instead; {"action": "restore", "force": true} restores at once.
  - Twice:   the "breaker:" mark makes a second alarm a no-op, so one attack gives one slow-down and one schedule.

Events: SNS from BreakerTopic (the usage alarms' second action), the schedule's {"action": "restore"}, or a manual
{"action": "slow"} / {"action": "restore", "force": true} (REDEPLOY.md). Logs hold no personal data.
"""

import json
import logging
import os
from datetime import datetime, timedelta, timezone

log = logging.getLogger()
log.setLevel(logging.INFO)

MARK = "breaker:"                                         # the public plan's description while slowed
NORMAL_NOTE = "Public key in the page: normal limits."
MYT = timezone(timedelta(hours=8))

_clients = None


def env(name):
    return os.environ[name]


def clients():
    """{"apigateway", "scheduler", "sns", "cloudwatch"}: boto3 clients with short time limits (tests replace this)."""
    global _clients
    if _clients is None:
        import boto3
        from botocore.config import Config
        config = Config(connect_timeout=3, read_timeout=5, retries={"mode": "standard", "total_max_attempts": 3})
        _clients = {name: boto3.client(name, config=config) for name in ("apigateway", "scheduler", "sns", "cloudwatch")}
    return _clients


def usage_alarms():
    return [name for name in env("USAGE_ALARMS").split(",") if name]


def parse(event):
    """(action, why): action is "slow", "restore" or "ignore"."""
    records = (event or {}).get("Records") or []
    if records and "Sns" in records[0]:
        try:
            message = json.loads(records[0]["Sns"].get("Message") or "")
        except ValueError:
            return "ignore", "not an alarm message"
        if not isinstance(message, dict):
            return "ignore", "not an alarm message"
        name = message.get("AlarmName")
        if message.get("NewStateValue") == "ALARM" and name in usage_alarms():
            return "slow", name
        return "ignore", f"{name}: {message.get('NewStateValue')}"
    action = (event or {}).get("action")
    if action in ("slow", "restore"):
        return action, "manual or scheduled"
    return "ignore", "unknown event"


def handler(event, context):
    action, why = parse(event)
    function_arn = getattr(context, "invoked_function_arn", "")
    if action == "slow":
        result = slow(why, function_arn)
    elif action == "restore":
        result = restore(function_arn, force=bool((event or {}).get("force")))
    else:
        result = {"done": "ignored", "why": why}
    log.info(json.dumps({"event": "breaker", **result}))
    return result


def _plan():
    return clients()["apigateway"].get_usage_plan(usagePlanId=env("PUBLIC_PLAN_ID"))


def _set_limits(rate, burst, note):
    clients()["apigateway"].update_usage_plan(usagePlanId=env("PUBLIC_PLAN_ID"), patchOperations=[
        {"op": "replace", "path": "/throttle/rateLimit", "value": str(rate)},
        {"op": "replace", "path": "/throttle/burstLimit", "value": str(burst)},
        {"op": "replace", "path": "/description", "value": note},
    ])


def _schedule_restore(until, function_arn):
    """A one-time schedule at `until` (UTC) that calls this function with {"action": "restore"}, then deletes itself.
    Returns None, or the error's class name (the email then says to restore by hand)."""
    try:
        clients()["scheduler"].create_schedule(
            Name=f"{env('SCHEDULE_PREFIX')}-{int(until.timestamp())}",
            GroupName="default",
            ScheduleExpression=f"at({until.strftime('%Y-%m-%dT%H:%M:%S')})",
            ScheduleExpressionTimezone="UTC",
            FlexibleTimeWindow={"Mode": "OFF"},
            Target={"Arn": function_arn, "RoleArn": env("SCHEDULER_ROLE_ARN"),
                    "Input": json.dumps({"action": "restore"})},
            ActionAfterCompletion="DELETE",
            Description="Jam Ubat circuit breaker: put the public key's limits back",
        )
        return None
    except Exception as error:  # the plan stays slowed (safe); a person restores it
        log.error(json.dumps({"event": "breaker", "problem": "schedule", "error": type(error).__name__}))
        return type(error).__name__


def _email(subject, lines):
    try:
        clients()["sns"].publish(TopicArn=env("ALERT_TOPIC_ARN"), Subject=subject[:100], Message="\n".join(lines))
    except Exception as error:
        log.error(json.dumps({"event": "breaker", "problem": "email", "error": type(error).__name__}))


def _hhmm(moment):
    return moment.astimezone(MYT).strftime("%H:%M")


HOW_TO_RESTORE = ("To put it back now: aws lambda invoke --function-name <stack>-breaker "
                  "--cli-binary-format raw-in-base64-out --payload '{\"action\": \"restore\", \"force\": true}' out.json "
                  "(REDEPLOY.md, \"Circuit breaker\").")


def slow(alarm, function_arn, now=None):
    now = now or datetime.now(timezone.utc)
    if (_plan().get("description") or "").startswith(MARK):
        return {"done": "already slowed", "alarm": alarm}
    until = now + timedelta(minutes=int(env("SLOW_MINUTES")))
    _set_limits(env("SLOW_RATE"), env("SLOW_BURST"),
                f"{MARK} slowed until {until.strftime('%Y-%m-%dT%H:%MZ')} by {alarm}")
    problem = _schedule_restore(until, function_arn)
    _email("Jam Ubat: public traffic slowed for 1 hour", [
        f"The usage alarm {alarm} went off: unusually many label readings or questions on the public key.",
        f"Public traffic (the key in the page) is slowed to {env('SLOW_RATE')} requests/s, burst {env('SLOW_BURST')}, "
        f"until about {_hhmm(until)} (Malaysia time). The demo key is not affected.",
        "It goes back to normal by itself; if the usage is still too high then, it stays slow for another hour."
        if not problem else f"The automatic restore could NOT be scheduled ({problem}): put it back by hand.",
        HOW_TO_RESTORE,
    ])
    return {"done": "slowed", "alarm": alarm, "until": until.isoformat(), "schedule_problem": problem}


def _alarms_firing():
    response = clients()["cloudwatch"].describe_alarms(AlarmNames=usage_alarms())
    return [a["AlarmName"] for a in response.get("MetricAlarms", []) if a.get("StateValue") == "ALARM"]


def restore(function_arn, force=False, now=None):
    now = now or datetime.now(timezone.utc)
    if not (_plan().get("description") or "").startswith(MARK):
        return {"done": "already normal"}
    firing = [] if force else _alarms_firing()
    if firing:
        until = now + timedelta(minutes=int(env("SLOW_MINUTES")))
        _set_limits(env("SLOW_RATE"), env("SLOW_BURST"),
                    f"{MARK} slowed until {until.strftime('%Y-%m-%dT%H:%MZ')} by {', '.join(firing)} (still high)")
        problem = _schedule_restore(until, function_arn)
        _email("Jam Ubat: usage still high, public traffic slowed 1 more hour", [
            f"Still in ALARM: {', '.join(firing)}. Public traffic stays slowed until about {_hhmm(until)}.",
            "The demo key is not affected." if not problem
            else f"The next automatic restore could NOT be scheduled ({problem}): put it back by hand.",
            HOW_TO_RESTORE,
        ])
        return {"done": "extended", "until": until.isoformat(), "firing": firing, "schedule_problem": problem}
    _set_limits(env("NORMAL_RATE"), env("NORMAL_BURST"), NORMAL_NOTE)
    _email("Jam Ubat: public traffic back to normal", [
        f"The public key's limits are back to {env('NORMAL_RATE')} requests/s, burst {env('NORMAL_BURST')}"
        + (" (put back by hand)." if force else " (the usage alarms are OK)."),
    ])
    return {"done": "restored", "forced": force}
