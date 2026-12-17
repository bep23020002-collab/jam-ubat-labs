"""Abuse limits (16 Dec): the stage demo key on one phone (frontend/demokey.js), the public key's lower quota, usage
alarms and the WAF rate rule (infra/template.yaml). No AWS needed."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY = "Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4zAb7dEf0h"   # a made-up 40-character key

HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/demokey.js");
const store = {};
const storage = { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); },
                  removeItem: (k) => { delete store[k]; } };
const steps = JSON.parse(require("fs").readFileSync(0, "utf8"));
const out = steps.map((hash) => [window.JamDemoKey.take(hash, storage), window.JamDemoKey.key("PUBLIC", storage)]);
process.stdout.write(JSON.stringify(out));
"""


def run(hashes):
    result = subprocess.run(["node", "-e", HARNESS, str(ROOT)], input=json.dumps(hashes), capture_output=True,
                            text=True, check=True)
    return [tuple(x) for x in json.loads(result.stdout)]


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class DemoKey(unittest.TestCase):
    def test_save_use_and_clear(self):
        self.assertEqual(run(["", f"#demokey={KEY}", "", "#demokey=clear", ""]), [
            (None, "PUBLIC"),          # nothing set: the public key from config.js
            ("saved", KEY),            # opened once with #demokey=<key>
            (None, KEY),               # later visits keep it
            ("cleared", "PUBLIC"),     # #demokey=clear removes it
            (None, "PUBLIC")])

    def test_other_links_and_bad_values_change_nothing(self):
        self.assertEqual(run([f"#demokey={KEY}", "#clock=abc", "#demokey=short", "#demokey=bad key with spaces!",
                              "#demokey=%E0%A4%A", "#demokey="]), [
            ("saved", KEY),
            (None, KEY),               # the family's #clock= link is not touched
            ("invalid", KEY),
            ("invalid", KEY),
            ("invalid", KEY),          # broken %-encoding
            ("cleared", "PUBLIC")])    # empty value = clear


class PageWiring(unittest.TestCase):
    def test_loaded_before_app_and_cached(self):
        html = (ROOT / "frontend" / "index.html").read_text()
        self.assertLess(html.index('<script src="demokey.js">'), html.index('<script src="app.js">'))
        self.assertIn('"demokey.js"', (ROOT / "frontend" / "sw.js").read_text())

    def test_app_sends_it_and_cleans_the_address_bar(self):
        app = (ROOT / "frontend" / "app.js").read_text()
        self.assertIn("window.JamDemoKey.take(location.hash, localStorage)", app)
        self.assertIn('history.replaceState(null, "", location.pathname + location.search)', app)
        self.assertIn('"x-api-key": KEY', app)
        self.assertNotRegex(app + (ROOT / "frontend" / "demokey.js").read_text(), r"[A-Za-z0-9]{40}")   # no key in the code


class Template(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "infra" / "template.yaml").read_text()

    def block(self, name):
        return re.search(rf"\n  {name}:\n(.*?)(?=\n  [A-Za-z]+:\n|\n\n)", self.text, re.S).group(1)

    def test_quotas(self):
        self.assertRegex(self.text, r"Quota:[^\n]*\n\s+Limit: 500\n\s+Period: DAY")      # the public key
        demo = self.block("DemoUsagePlan")
        self.assertIn("Limit: 300", demo)
        self.assertIn("Stage: !Ref Api.Stage", demo)
        self.assertIn("KeyId: !Ref DemoApiKey", self.block("DemoUsagePlanKey"))

    def test_usage_alarms_email_the_family_topic(self):
        for name, function, threshold in (("ReadLabelUsageAlarm", "ReadLabelFunction", 200),
                                          ("AskUsageAlarm", "AskFunction", 300)):
            alarm = self.block(name)
            self.assertIn("MetricName: Invocations", alarm)
            self.assertIn(f"Value: !Ref {function}", alarm)
            self.assertIn("Period: 3600", alarm)
            self.assertIn(f"Threshold: {threshold}", alarm)
            self.assertIn("!Ref AlertTopic", alarm)          # and BreakerTopic when CircuitBreaker=on (test_breaker.py)

    def test_waf_is_one_generous_rule_and_switchable(self):
        acl = self.block("RateLimitAcl")
        self.assertIn("Condition: UseRateLimitWaf", acl)
        self.assertIn("Scope: REGIONAL", acl)
        self.assertEqual(acl.count("- Name:"), 1)
        self.assertIn("Limit: 500", acl)
        self.assertIn("EvaluationWindowSec: 300", acl)
        self.assertIn("AggregateKeyType: IP", acl)
        self.assertIn("Condition: UseRateLimitWaf", self.block("RateLimitAclAssociation"))
        self.assertIn('UseRateLimitWaf: !Equals [!Ref RateLimitWaf, "on"]', self.text)
        self.assertRegex(self.text, r'WAF_FILTERED:[^\n]*\n\s+StatusCode: "429"')   # the page says "too many", not "key"


if __name__ == "__main__":
    unittest.main()
