"""dev/anthropic_converse.py: the local-only bridge from the reader's converse() call to the Anthropic Messages API."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dev"))
sys.path.insert(0, str(ROOT / "backend"))
from anthropic_converse import AnthropicConverse  # noqa: E402


class FakeMessages:
    def __init__(self):
        self.request = None

    def create(self, **request):
        self.request = request
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="hi"),
                     SimpleNamespace(type="tool_use", id="tu_1", name="record_label", input={"drug_name": "X"})],
            stop_reason="tool_use", usage=SimpleNamespace(input_tokens=10, output_tokens=5))


class Bridge(unittest.TestCase):
    def setUp(self):
        self.messages = FakeMessages()
        self.bridge = AnthropicConverse(client=SimpleNamespace(messages=self.messages))

    def test_request_is_translated(self):
        self.bridge.converse(
            modelId="global.anthropic.claude-haiku-4-5-20251001-v1:0",
            system=[{"text": "rules"}],
            messages=[{"role": "user", "content": [
                {"image": {"format": "jpeg", "source": {"bytes": b"\xff\xd8abc"}}}, {"text": "read it"}]}],
            toolConfig={"tools": [{"toolSpec": {"name": "record_label", "description": "d",
                                                "inputSchema": {"json": {"type": "object"}}}}],
                        "toolChoice": {"tool": {"name": "record_label"}}},
            inferenceConfig={"maxTokens": 1500, "temperature": 0})
        r = self.messages.request
        self.assertEqual(r["model"], "claude-haiku-4-5")          # the same model as the deployed app
        self.assertEqual(r["system"], "rules")
        self.assertEqual(r["max_tokens"], 1500)
        self.assertEqual(r["extra_body"], {"temperature": 0})       # same as Bedrock: one reading per label
        image, text = r["messages"][0]["content"]
        self.assertEqual(image["source"]["media_type"], "image/jpeg")
        self.assertEqual(image["source"]["data"], "/9hhYmM=")
        self.assertEqual(text, {"type": "text", "text": "read it"})
        self.assertEqual(r["tools"][0]["input_schema"], {"type": "object"})
        self.assertEqual(r["tool_choice"], {"type": "tool", "name": "record_label"})

    def test_response_looks_like_bedrock(self):
        out = self.bridge.converse(modelId="x", messages=[{"role": "user", "content": [{"text": "q"}]}])
        content = out["output"]["message"]["content"]
        self.assertEqual(content[0], {"text": "hi"})
        self.assertEqual(content[1]["toolUse"]["name"], "record_label")
        self.assertEqual(content[1]["toolUse"]["input"], {"drug_name": "X"})
        self.assertEqual(out["usage"], {"inputTokens": 10, "outputTokens": 5})
        self.assertNotIn("tools", self.messages.request)


class LabelApi:
    """Answers like the Messages API would for the reader: the demo label's reading for record_label, empty text
    for the transcription call."""

    def __init__(self):
        self.requests = []

    def create(self, **request):
        import base64
        import hashlib
        from fake_bedrock import DEMO
        self.requests.append(request)
        if request.get("tool_choice", {}).get("name") == "record_label":
            image = base64.b64decode(request["messages"][0]["content"][0]["source"]["data"])
            reading = DEMO[hashlib.sha1(image).hexdigest()]
            content = [SimpleNamespace(type="tool_use", id="tu", name="record_label", input=reading)]
        else:
            content = [SimpleNamespace(type="text", text="")]
        return SimpleNamespace(content=content, stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1))


class ReaderThroughBridge(unittest.TestCase):
    def test_demo_label_is_read(self):
        from jam_ubat.reader import read_label
        api = LabelApi()
        photo = (ROOT / "frontend" / "demo" / "label-1.jpg").read_bytes()
        result = read_label(photo, "jpeg", model_id="global.anthropic.claude-haiku-4-5-20251001-v1:0",
                            client=AnthropicConverse(client=SimpleNamespace(messages=api)))
        self.assertTrue(result["label"]["drug_name"])
        reading = next(r for r in api.requests if r.get("tool_choice", {}).get("name") == "record_label")
        self.assertEqual(reading["model"], "claude-haiku-4-5")
        self.assertEqual(reading["messages"][0]["content"][0]["source"]["media_type"], "image/jpeg")


if __name__ == "__main__":
    unittest.main()
