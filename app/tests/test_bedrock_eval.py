"""The model comparison (eval/bedrock_eval.py): tool choice for other models, tokens of BOTH calls counted, and the
real-label test on local Bedrock next to the unchanged live-app run."""

import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "backend"))
import bedrock_eval  # noqa: E402
import real_labels  # noqa: E402
from jam_ubat.reader import read_label  # noqa: E402

READING = {"evidence": {"name_text": "METFORMIN 500mg", "strength_text": "500mg", "dose_text": "Makan 1 biji",
                        "frequency_text": "2 kali sehari", "meal_text": "SELEPAS MAKAN", "times_text": ""},
           "drug_name": "METFORMIN", "strength": "500mg", "form": "tablet", "dose_amount": 1, "dose_unit": "tablet",
           "times_per_day": 2, "printed_times": [], "meal": "after_food", "as_needed": False, "unclear_fields": []}
PAGE = "METFORMIN 500mg TABLET\nMakan 1 biji, 2 kali sehari SELEPAS MAKAN"


class Bedrock:
    """Stands in for boto3's bedrock-runtime: the reading (with a tool) and the transcription (no tool), with usage."""

    def __init__(self, reading=READING, call_tool=True):
        self.reading, self.call_tool, self.requests = reading, call_tool, []

    def converse(self, **request):
        self.requests.append(request)
        if request["system"][0]["text"].startswith("Count the medicines"):
            return {"output": {"message": {"content": [{"text": "1"}]}}, "usage": {"inputTokens": 800, "outputTokens": 2}}
        if "toolConfig" not in request:
            return {"output": {"message": {"content": [{"text": PAGE}]}},
                    "usage": {"inputTokens": 1500, "outputTokens": 120}}
        content = ([{"toolUse": {"name": "record_label", "input": self.reading}}] if self.call_tool
                   else [{"text": "Here is the label."}])
        return {"output": {"message": {"content": content}}, "usage": {"inputTokens": 3200, "outputTokens": 450}}


class Denied(Exception):
    response = {"Error": {"Code": "AccessDeniedException", "Message": "not enabled"}}


class ToolChoice(unittest.TestCase):
    def tool_config(self, choice):
        fake = Bedrock()
        read_label(b"jpg", "jpeg", model_id="m", client=bedrock_eval.MeteredClient(fake, choice))
        reading = next(r for r in fake.requests if "toolConfig" in r)
        transcription = next(r for r in fake.requests if "toolConfig" not in r)
        self.assertNotIn("toolConfig", transcription)
        return reading["toolConfig"]

    def test_default_is_exactly_what_the_app_sends(self):
        self.assertEqual(self.tool_config("tool")["toolChoice"], {"tool": {"name": "record_label"}})

    def test_any_and_auto_for_models_that_refuse_a_forced_tool(self):
        self.assertEqual(self.tool_config("any")["toolChoice"], {"any": {}})
        config = self.tool_config("auto")
        self.assertNotIn("toolChoice", config)
        self.assertEqual(config["tools"][0]["toolSpec"]["name"], "record_label")

    def test_unknown_choice_is_refused(self):
        with self.assertRaises(ValueError):
            bedrock_eval.MeteredClient(Bedrock(), "required")


class Tokens(unittest.TestCase):
    def test_every_call_is_counted(self):
        client = bedrock_eval.MeteredClient(Bedrock())
        mark = client.mark()
        result = read_label(b"jpg", "jpeg", model_id="m", client=client)
        usage = client.usage_since(mark)
        self.assertEqual(usage["calls"], 3)
        self.assertEqual((usage["inputTokens"], usage["outputTokens"]), (5500, 572))
        self.assertEqual(usage["read"], {"calls": 1, "inputTokens": 3200, "outputTokens": 450})
        self.assertEqual(usage["check"], {"calls": 1, "inputTokens": 1500, "outputTokens": 120})
        self.assertEqual(usage["count"], {"calls": 1, "inputTokens": 800, "outputTokens": 2})
        # The same totals as the reader's own count, which the live app logs.
        self.assertEqual(result["usage"]["inputTokens"], usage["inputTokens"])
        self.assertEqual(result["usage"]["outputTokens"], usage["outputTokens"])

    def test_a_reading_without_the_tool_still_costs_tokens(self):
        client = bedrock_eval.MeteredClient(Bedrock(call_tool=False), "auto")
        with self.assertRaises(RuntimeError):
            read_label(b"jpg", "jpeg", model_id="m", client=client)
        self.assertEqual(client.usage_since(0)["read"]["inputTokens"], 3200)

    def test_summary_per_label(self):
        one = bedrock_eval.add_up([{"kind": "read", "inputTokens": 3000, "outputTokens": 400},
                                   {"kind": "check", "inputTokens": 1000, "outputTokens": 100}])
        summary = bedrock_eval.usage_summary({"A": one, "B": one})
        self.assertEqual((summary["labels"], summary["calls"], summary["inputTokens"]), (2, 4, 8000))
        self.assertEqual(summary["per_label"], {"calls": 2.0, "inputTokens": 4000.0, "outputTokens": 500.0})
        self.assertEqual(summary["check"]["outputTokens"], 200)

    def test_access_denied_stops_the_run(self):
        self.assertTrue(bedrock_eval.is_fatal(Denied()))
        self.assertFalse(bedrock_eval.is_fatal(RuntimeError("Model did not call record_label")))


class RealLabelsLocal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        real = Path(tmp.name)
        (real / "photos").mkdir()
        (real / "truth").mkdir()
        (real / "photos" / "R001.jpg").write_bytes(b"jpg")
        truth = {**real_labels.EMPTY_TRUTH, "_id": "R001", "_image": "photos/R001.jpg", "_source": "Farmasi A",
                 "_pii": [], "_checked_by": None, "accept": {}, "drug_name": "METFORMIN", "strength": "500mg",
                 "form": "tablet", "dose_amount": 1, "dose_unit": "tablet", "times_per_day": 2, "meal": "after_food"}
        (real / "truth" / "R001.json").write_text(json.dumps(truth))
        for name, value in (("REAL", real), ("TRUTH", real / "truth"), ("RESULTS", real / "results")):
            patcher = mock.patch.object(real_labels, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.results = real / "results"

    def args(self, **changes):
        values = dict(include_unchecked=True, only=None, model_id=None, region="ap-southeast-5", profile="sandbox",
                      tool_choice="tool")
        values.update(changes)
        return argparse.Namespace(**values)

    def test_model_id_reads_on_local_bedrock_with_the_apps_pipeline(self):
        fake = Bedrock()
        with mock.patch.object(bedrock_eval, "make_client", return_value=bedrock_eval.MeteredClient(fake)) as make, \
                mock.patch.object(real_labels, "read_live") as live, mock.patch("builtins.print"):
            real_labels.cmd_run(self.args(model_id="global.anthropic.claude-haiku-4-5-20251001-v1:0"))
        live.assert_not_called()
        make.assert_called_once_with("sandbox", "ap-southeast-5", "tool")
        self.assertEqual({r["modelId"] for r in fake.requests}, {"global.anthropic.claude-haiku-4-5-20251001-v1:0"})
        self.assertEqual(fake.requests[0]["messages"][0]["content"][0]["image"]["format"], "jpeg")
        [out] = list(self.results.iterdir())
        self.assertTrue(out.name.endswith("-anthropic.claude-haiku-4-5-20251001-v1-0"), out.name)
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["reader"], "local Bedrock")
        self.assertEqual(summary["field_accuracy"], 1)
        self.assertEqual((summary["usage"]["calls"], summary["usage"]["inputTokens"]), (3, 5500))
        self.assertIn("local Bedrock, global.anthropic", (out / "report.md").read_text())

    def test_without_model_id_the_live_app_is_used_as_before(self):
        reply = {"label": {k: v for k, v in READING.items() if k != "evidence"}, "problems": [], "seconds": 3.0}
        with mock.patch.object(real_labels, "api_config", return_value=("https://api", "key")), \
                mock.patch.object(real_labels, "read_live", return_value=(reply, 3.0)) as live, \
                mock.patch.object(bedrock_eval, "make_client") as make, mock.patch.object(real_labels.time, "sleep"), \
                mock.patch("builtins.print"):
            real_labels.cmd_run(self.args())
        make.assert_not_called()
        live.assert_called_once_with("https://api", "key", b"jpg")
        [out] = list(self.results.iterdir())
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["reader"], "live API")
        self.assertNotIn("usage", summary)

    def test_access_denied_stops_after_the_first_label(self):
        class Refuses:
            def converse(self, **request):
                raise Denied()

        (real_labels.TRUTH / "R002.json").write_text((real_labels.TRUTH / "R001.json").read_text().replace("R001", "R002"))
        with mock.patch.object(bedrock_eval, "make_client", return_value=bedrock_eval.MeteredClient(Refuses())), \
                mock.patch("builtins.print"):
            real_labels.cmd_run(self.args(model_id="global.anthropic.claude-haiku-5-5"))
        [out] = list(self.results.iterdir())
        summary = json.loads((out / "summary.json").read_text())
        self.assertTrue(summary["stopped_early"])
        self.assertEqual(list(summary["schema_problems"]), ["R001"])


if __name__ == "__main__":
    unittest.main()
