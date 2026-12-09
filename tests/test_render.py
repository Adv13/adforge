"""End-to-end render with the offline demo backend (needs FFmpeg)."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from adforge.backends.demo import DemoBackend
from adforge.brief import parse_brief
from adforge.pipeline import render


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg not installed")
class RenderTests(unittest.TestCase):
    def test_two_hooks_two_aspects(self):
        brief = parse_brief({
            "name": "E2E",
            "product": "Thing",
            "hooks": [
                {"id": "h1", "prompt": "first hook", "duration": 1.5, "caption": "Hey *you*"},
                {"id": "h2", "prompt": "second hook", "duration": 1.5, "caption": "Wait for it"},
            ],
            "body": [{"id": "b1", "prompt": "body", "duration": 2, "caption": "Buy *now*"}],
            "output": {"aspects": ["9:16", "1:1"]},
        })
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            cache = Path(tmp) / "cache"
            manifest = render(brief, DemoBackend(scale=0.25), out, cache_dir=cache, log=lambda *_: None)
            self.assertTrue(manifest["all_qc_passed"], json.dumps(manifest["qc"], indent=1))
            self.assertEqual(len(manifest["deliverables"]), 4)
            for d in manifest["deliverables"]:
                self.assertTrue((out / d["video"]).exists())
                self.assertTrue((out / d["contact_sheet"]).exists())
            self.assertFalse((out / "_work").exists())

            # second run hits the cache: nothing to generate
            again = render(brief, DemoBackend(scale=0.25), out, cache_dir=cache, log=lambda *_: None)
            self.assertEqual(again["plan"]["shots_to_generate"], 0)


if __name__ == "__main__":
    unittest.main()
