"""The circuit breaker (backend/breaker.py, BreakerFunction): a usage alarm slows ONLY the public key for an hour and a
one-time schedule puts it back. Fake AWS clients; no AWS needed."""

import json
import os
import re
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import breaker  # noqa: E402
import logging  # noqa: E402

logging.disable(logging.CRITICAL)   # the "schedule failed" test logs a traceback on purpose

ENV = {"PUBLIC_PLAN_ID": "pub123", "NORMAL_RATE": "2", "NORMAL_BURST": "5", "SLOW_RATE": "0.2", "SLOW_BURST": "1",
       "SLOW_MINUTES": "60", "USAGE_ALARMS": "app-ReadLabelUsageAlarm-X,app-AskUsageAlarm-Y",
       "ALERT_TOPIC_ARN": "arn:aws:sns:r:1:alerts", "SCHEDULE_PREFIX": "app-breaker",
       "SCHEDULER_ROLE_ARN": "arn:aws:iam::1:role/scheduler"}
CONTEXT = SimpleNamespace(invoked_function_arn="arn:aws:lambda:r:1:function:app-breaker")


class FakeAws:
    """One public plan (and a demo plan the breaker must never touch), schedules, emails, alarm states."""

    def __init__(self, firing=(), schedule_error=None):
        self.plans = {"pub123": {"throttle": {"rateLimit": 2.0, "burstLimit": 5}, "description": ""},
                      "demo456": {"throttle": {"rateLimit": 2.0, "burstLimit": 5}, "description": "demo"}}
        self.touched, self.schedules, self.emails = [], [], []
        self.firing, self.schedule_error = list(firing), schedule_error
        self.apigateway = SimpleNamespace(get_usage_plan=self.get_usage_plan, update_usage_plan=self.update_usage_plan)
        self.scheduler = SimpleNamespace(create_schedule=self.create_schedule)
        self.sns = SimpleNamespace(publish=lambda **kw: self.emails.append(kw))
        self.cloudwatch = SimpleNamespace(describe_alarms=self.describe_alarms)

    def get_usage_plan(self, usagePlanId):
        return dict(self.plans[usagePlanId])

    def update_usage_plan(self, usagePlanId, patchOperations):
        self.touched.append(usagePlanId)
        plan = self.plans[usagePlanId]
        for op in patchOperations:
            if op["path"] == "/throttle/rateLimit":
                plan["throttle"]["rateLimit"] = float(op["value"])
            elif op["path"] == "/throttle/burstLimit":
                plan["throttle"]["burstLimit"] = int(op["value"])
            elif op["path"] == "/description":
                plan["description"] = op["value"]

    def create_schedule(self, **kw):
        if self.schedule_error:
            raise self.schedule_error
        self.schedules.append(kw)

    def describe_alarms(self, AlarmNames):
        return {"MetricAlarms": [{"AlarmName": n, "StateValue": "ALARM" if n in self.firing else "OK"}
                                 for n in AlarmNames]}

    def as_clients(self):
        return {"apigateway": self.apigateway, "scheduler": self.scheduler, "sns": self.sns,
                "cloudwatch": self.cloudwatch}


def alarm(name="app-ReadLabelUsageAlarm-X", state="ALARM"):
    return {"Records": [{"Sns": {"Message": json.dumps({"AlarmName": name, "NewStateValue": state})}}]}


class Breaker(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, ENV)
        self.env.start()
        self.aws = FakeAws()
        breaker._clients = self.aws.as_clients()

    def tearDown(self):
        self.env.stop()
        breaker._clients = None

    def use(self, aws):
        self.aws = aws
        breaker._clients = aws.as_clients()

    def test_usage_alarm_slows_only_the_public_plan_and_schedules_the_restore(self):
        result = breaker.handler(alarm(), CONTEXT)
        self.assertEqual(result["done"], "slowed")
        self.assertEqual(self.aws.plans["pub123"]["throttle"], {"rateLimit": 0.2, "burstLimit": 1})
        self.assertTrue(self.aws.plans["pub123"]["description"].startswith("breaker:"))
        self.assertEqual(self.aws.touched, ["pub123"])                           # the demo plan never
        self.assertEqual(self.aws.plans["demo456"]["throttle"], {"rateLimit": 2.0, "burstLimit": 5})
        schedule = self.aws.schedules[0]
        self.assertEqual(schedule["ActionAfterCompletion"], "DELETE")            # deletes itself after it runs
        self.assertRegex(schedule["ScheduleExpression"], r"^at\(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\)$")
        self.assertTrue(schedule["Name"].startswith("app-breaker-"))
        self.assertEqual(schedule["Target"]["Arn"], CONTEXT.invoked_function_arn)
        self.assertEqual(json.loads(schedule["Target"]["Input"]), {"action": "restore"})
        email = self.aws.emails[0]
        self.assertIn("slowed for 1 hour", email["Subject"])
        self.assertIn("demo key is not affected", email["Message"])

    def test_restore_is_about_60_minutes_later(self):
        now = datetime(2026, 12, 17, 6, 0, tzinfo=timezone.utc)
        breaker.slow("app-AskUsageAlarm-Y", CONTEXT.invoked_function_arn, now=now)
        self.assertEqual(self.aws.schedules[0]["ScheduleExpression"], "at(2026-12-17T07:00:00)")
        self.assertIn("15:00", self.aws.emails[0]["Message"])                    # Malaysia time in the email

    def test_a_second_alarm_changes_nothing(self):
        breaker.handler(alarm(), CONTEXT)
        result = breaker.handler(alarm("app-AskUsageAlarm-Y"), CONTEXT)
        self.assertEqual(result["done"], "already slowed")
        self.assertEqual((len(self.aws.schedules), len(self.aws.emails), len(self.aws.touched)), (1, 1, 1))

    def test_other_messages_are_ignored(self):
        for event in (alarm(state="OK"), alarm("app-ReadLabelErrorsAlarm-Z"),
                      {"Records": [{"Sns": {"Message": "Jam Ubat: public traffic slowed"}}]}, {}):
            self.assertEqual(breaker.handler(event, CONTEXT)["done"], "ignored")
        self.assertEqual(self.aws.touched, [])

    def test_restore_when_the_alarms_are_ok(self):
        breaker.handler(alarm(), CONTEXT)
        result = breaker.handler({"action": "restore"}, CONTEXT)
        self.assertEqual(result["done"], "restored")
        self.assertEqual(self.aws.plans["pub123"]["throttle"], {"rateLimit": 2.0, "burstLimit": 5})
        self.assertFalse(self.aws.plans["pub123"]["description"].startswith("breaker:"))
        self.assertIn("back to normal", self.aws.emails[-1]["Subject"])
        self.assertEqual(breaker.handler({"action": "restore"}, CONTEXT)["done"], "already normal")   # the schedule again

    def test_still_high_means_one_more_hour(self):
        breaker.handler(alarm(), CONTEXT)
        self.aws.firing = ["app-ReadLabelUsageAlarm-X"]
        result = breaker.handler({"action": "restore"}, CONTEXT)
        self.assertEqual(result["done"], "extended")
        self.assertEqual(self.aws.plans["pub123"]["throttle"]["rateLimit"], 0.2)
        self.assertEqual(len(self.aws.schedules), 2)
        self.assertIn("still high", self.aws.emails[-1]["Subject"])
        result = breaker.handler({"action": "restore", "force": True}, CONTEXT)  # a person can always put it back
        self.assertEqual(result["done"], "restored")
        self.assertEqual(self.aws.plans["pub123"]["throttle"]["rateLimit"], 2.0)

    def test_if_the_schedule_fails_it_stays_slow_and_says_so(self):
        self.use(FakeAws(schedule_error=RuntimeError("AccessDenied")))
        result = breaker.handler(alarm(), CONTEXT)
        self.assertEqual(result["schedule_problem"], "RuntimeError")
        self.assertEqual(self.aws.plans["pub123"]["throttle"]["rateLimit"], 0.2)
        self.assertIn("could NOT be scheduled", self.aws.emails[0]["Message"])
        self.assertIn('"action": "restore", "force": true', self.aws.emails[0]["Message"])


class Template(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "infra" / "template.yaml").read_text()

    def block(self, name):
        return re.search(rf"\n  {name}:\n(.*?)(?=\n  [A-Za-z]+:\n|\n\n)", self.text, re.S).group(1)

    def test_switchable_and_wired_to_both_usage_alarms(self):
        self.assertIn('UseCircuitBreaker: !Equals [!Ref CircuitBreaker, "on"]', self.text)
        for name in ("ReadLabelUsageAlarm", "AskUsageAlarm"):
            self.assertIn("AlarmActions: !If [UseCircuitBreaker, [!Ref AlertTopic, !Ref BreakerTopic], [!Ref AlertTopic]]",
                          self.block(name))
        for name in ("BreakerTopic", "BreakerFunction", "BreakerSchedulerRole", "BreakerLogs"):
            self.assertIn("Condition: UseCircuitBreaker", self.block(name))
        self.assertIn("RetentionInDays: 7", self.block("BreakerLogs"))

    def test_least_privilege_and_never_the_demo_plan(self):
        function = self.block("BreakerFunction")
        self.assertIn('Resource: !Sub "arn:aws:apigateway:${AWS::Region}::/usageplans/${ApiUsagePlan}"', function)
        self.assertNotIn("DemoUsagePlan", function)
        self.assertNotIn("DemoApiKey", function)
        self.assertIn("schedule/default/${AWS::StackName}-breaker-*", function)
        self.assertIn("iam:PassedToService: scheduler.amazonaws.com", function)
        self.assertNotRegex(function, r"Action: \"?\*|Resource: \"?\*\"?\n")
        role = self.block("BreakerSchedulerRole")
        self.assertIn("Principal: {Service: scheduler.amazonaws.com}", role)
        self.assertIn('function:${AWS::StackName}-breaker"', role)

    def test_normal_limits_match_the_public_usage_plan(self):
        api = re.search(r"UsagePlan:\n\s+CreateUsagePlan: PER_API\n\s+Throttle:\n\s+RateLimit: (\d+)\n\s+BurstLimit: (\d+)",
                        self.text)
        function = self.block("BreakerFunction")
        self.assertIn(f'NORMAL_RATE: "{api.group(1)}"', function)
        self.assertIn(f'NORMAL_BURST: "{api.group(2)}"', function)

    def test_waf_is_off_by_default(self):
        self.assertRegex(self.text, r'RateLimitWaf:\n\s+Type: String\n\s+AllowedValues: \["on", "off"\]\n\s+Default: "off"')


if __name__ == "__main__":
    unittest.main()
