"""Home-screen install and offline opening: manifest, icons and the offline helper (frontend/sw.js)."""

import json
import re
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


class Install(unittest.TestCase):
    def test_manifest_has_what_phones_need(self):
        m = json.loads((FRONTEND / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["short_name"], "Jam Ubat")
        self.assertEqual(m["display"], "standalone")
        self.assertTrue(m["start_url"])
        sizes = {i["sizes"] for i in m["icons"]}
        self.assertTrue({"192x192", "512x512"} <= sizes)
        for icon in m["icons"]:
            self.assertTrue((FRONTEND / icon["src"]).exists(), icon["src"])

    def test_page_links_manifest_and_apple_icon(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('rel="manifest" href="manifest.json"', html)
        self.assertIn('rel="apple-touch-icon" href="apple-touch-icon.png"', html)
        self.assertTrue((FRONTEND / "apple-touch-icon.png").exists())

    def test_offline_helper_caches_only_files_that_exist(self):
        sw = (FRONTEND / "sw.js").read_text(encoding="utf-8")
        page = re.search(r"const PAGE = \[(.*?)\];", sw, re.S).group(1)
        for name in re.findall(r'"([^"]+)"', page):
            if name != "./":
                self.assertTrue((FRONTEND / name).exists(), name)
        # never touches the AI service, which is on another address
        self.assertIn("origin !== self.location.origin", sw)

    def test_every_script_on_the_page_is_cached_for_offline(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        sw = (FRONTEND / "sw.js").read_text(encoding="utf-8")
        for script in re.findall(r'<script src="([^"]+)"', html):
            self.assertIn(f'"{script}"', sw, script)


if __name__ == "__main__":
    unittest.main()
