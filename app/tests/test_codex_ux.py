"""Low-risk fixes from Codex's UX review from the users' side (docs/finals/codex-ux-16dec.md, section 2), 16 Dec night.

1. After the family link is made, "Next: send the clock to the patient's phone" with the send button under it.
2. No manual "Tell the family" button once WhatsApp has told the family (sent / already); kept otherwise.
3. How to import the alarms, before the download, per phone.
5. "Not recorded" instead of "not yet": no tap does not mean the medicine was not taken.
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
APP = (FRONTEND / "app.js").read_text(encoding="utf-8")
HTML = (FRONTEND / "index.html").read_text(encoding="utf-8")

HARNESS = r"""
global.window = {};
require(process.argv[1] + "/frontend/taken.js");
require(process.argv[1] + "/frontend/i18n.js");
const tell = {};
for (const s of ["sent", "already", "failed", "sending", "ended", null, undefined]) tell[String(s)] = window.JamTaken.tellByHand(s);
const words = {};
for (const [code, t] of Object.entries(window.I18N)) {
  words[code] = { notYet: t.family.notYet, notYetNote: t.family.notYetNote, icsSteps: t.icsSteps,
                  next: t.alert.next, accept: t.alert.accept, linked: t.alert.linked("X", "1/1") };
}
process.stdout.write(JSON.stringify({ tell, words }));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class CodexUx(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out = subprocess.run(["node", "-e", HARNESS, str(ROOT)], capture_output=True, text=True, check=True).stdout
        cls.data = json.loads(out)

    def test_1_send_is_the_next_step_after_linking(self):
        for code, w in self.data["words"].items():
            self.assertTrue(w["next"] and w["accept"], code)
            self.assertNotIn("below", w["linked"], code)   # no more "(button below)"
        self.assertTrue(self.data["words"]["en"]["next"].startswith("Next: send the clock to the patient's phone"))
        self.assertIn('el("p", { class: "next-title", text: a.next }), SEND_BTN,', APP)
        # The send button comes before the medicine button's link ID.
        linked = APP[APP.index('el("div", { class: "next-step" }'):]
        self.assertLess(linked.index("SEND_BTN"), linked.index("buttonLinkLine(link.id, a)"))
        self.assertIn("sendButtonHome();", APP)                # without a link it stays in its own row

    def test_2_tell_the_family_by_hand_only_when_whatsapp_has_not(self):
        tell = self.data["tell"]
        self.assertFalse(tell["sent"])
        self.assertFalse(tell["already"])
        for status in ("failed", "sending", "ended", "null", "undefined"):   # null/undefined: no family link
            self.assertTrue(tell[status], status)
        self.assertIn("window.JamTaken.tellByHand(localStorage.getItem(FAMILY_TAKER_KEY) ? familyStatus(slot) : null)", APP)

    def test_3_calendar_steps_before_the_download(self):
        for code, w in self.data["words"].items():
            self.assertEqual(len(w["icsSteps"]), 4, code)
        en = self.data["words"]["en"]["icsSteps"]
        self.assertIn("Add All", en[0])
        self.assertIn("Safari", en[1])
        self.assertIn("Android", en[2])
        self.assertTrue(en[3].startswith("Check one"))
        self.assertLess(HTML.index('id="icsSteps"'), HTML.index('id="icsBtn"'))

    def test_5_not_recorded_rather_than_not_yet(self):
        words = self.data["words"]
        self.assertEqual(words["en"]["notYet"], "not recorded")
        self.assertEqual(words["zh"]["notYet"], "还没记录")
        for code, w in words.items():
            self.assertNotIn(w["notYet"], ("not yet", "还没", "belum", "hindi pa", "இன்னும் இல்லை"), code)
            self.assertTrue(w["notYetNote"], code)


if __name__ == "__main__":
    unittest.main()
