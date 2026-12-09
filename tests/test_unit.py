import json
import unittest
from pathlib import Path

from adforge.backends.base import GenerationError
from adforge.backends.demo import DemoBackend
from adforge.backends.fal import FalBackend
from adforge.brief import BriefError, load_brief, parse_brief
from adforge.captions import build_cues, chunk_caption, to_ass
from adforge.pipeline import cache_key, plan, plan_summary
from adforge.scriptwriter import extract_json, write_brief

ROOT = Path(__file__).resolve().parents[1]


def minimal(**over):
    data = {
        "name": "Test ad",
        "product": "Thing",
        "hooks": [{"id": "h1", "prompt": "a hook", "duration": 2, "caption": "Stop *scrolling* now"}],
        "body": [{"id": "b1", "prompt": "a body", "duration": 3, "caption": "Buy it"}],
    }
    data.update(over)
    return data


class BriefTests(unittest.TestCase):
    def test_example_briefs_load(self):
        for path in (ROOT / "briefs").glob("*.yaml"):
            brief = load_brief(path)
            self.assertGreaterEqual(len(brief.hooks), 1, path)
            self.assertGreaterEqual(len(brief.variants()), 1, path)

    def test_missing_field(self):
        with self.assertRaises(BriefError):
            parse_brief({"name": "x"})

    def test_duplicate_ids(self):
        data = minimal(body=[{"id": "h1", "prompt": "p", "duration": 2}])
        with self.assertRaisesRegex(BriefError, "duplicate"):
            parse_brief(data)

    def test_bad_aspect(self):
        with self.assertRaises(BriefError):
            parse_brief(minimal(output={"aspects": ["21:9"]}))

    def test_duration_bounds(self):
        data = minimal(body=[{"id": "b1", "prompt": "p", "duration": 30}])
        with self.assertRaises(BriefError):
            parse_brief(data)

    def test_variants_share_body(self):
        data = minimal(hooks=[
            {"id": "h1", "prompt": "a", "duration": 2},
            {"id": "h2", "prompt": "b", "duration": 2},
        ])
        variants = parse_brief(data).variants()
        self.assertEqual([v[0].id for v in variants], ["h1", "h2"])
        self.assertEqual(variants[0][1][1:], variants[1][1][1:])


class CaptionTests(unittest.TestCase):
    def test_chunks_are_short(self):
        for chunk in chunk_caption("This is a much longer caption that must be split up nicely"):
            self.assertLessEqual(len(chunk.split()), 3)

    def test_accent_balanced_across_chunks(self):
        chunks = chunk_caption("we love *really very good* dogs")
        for c in chunks:
            self.assertEqual(c.count("*") % 2, 0, chunks)

    def test_cues_cover_timeline(self):
        brief = parse_brief(minimal())
        cues = build_cues(brief.hooks + brief.body)
        self.assertAlmostEqual(cues[0].start, 0.0)
        self.assertAlmostEqual(cues[-1].end, 5.0, places=2)
        for a, b in zip(cues, cues[1:]):
            self.assertLessEqual(a.end, b.start + 1e-6)

    def test_ass_output(self):
        brief = parse_brief(minimal())
        ass = to_ass(build_cues(brief.hooks), "9:16", "Sans", "#FF0000")
        self.assertIn("PlayResY: 1920", ass)
        self.assertIn("&H000000FF", ass)  # red in ASS BGR order
        self.assertIn("SCROLLING", ass)


class PlanTests(unittest.TestCase):
    def test_generation_duration_rounds_up(self):
        b = DemoBackend()
        self.assertEqual(b.generation_duration(2.5), 5.0)
        self.assertEqual(b.generation_duration(7), 10.0)

    def test_cache_key_changes_with_prompt(self):
        b = DemoBackend()
        self.assertNotEqual(cache_key(b, "a", 5, ""), cache_key(b, "b", 5, ""))

    def test_cost_estimate(self):
        brief = parse_brief(minimal())
        backend = FalBackend(api_key="x", price_per_second=0.1)
        summary = plan_summary(plan(brief, backend, Path("/nonexistent")), backend)
        self.assertEqual(summary["seconds_to_generate"], 10.0)
        self.assertAlmostEqual(summary["estimated_cost_usd"], 1.0)


class FalTests(unittest.TestCase):
    def test_queue_flow(self):
        calls = []
        states = iter(["IN_QUEUE", "IN_PROGRESS", "COMPLETED"])

        def transport(method, url, body, headers):
            calls.append((method, url, body))
            if method == "POST":
                return {"request_id": "r1", "status_url": "S", "response_url": "R"}
            if url == "S":
                return {"status": next(states)}
            if url == "R":
                return {"video": {"url": "https://cdn/x.mp4"}}
            if method == "DOWNLOAD":
                Path(headers["path"]).write_bytes(b"video")
                return {}
            raise AssertionError(url)

        backend = FalBackend(model="m/x", api_key="k", poll_interval=0, transport=transport)
        out = Path(self.id().replace(".", "_") + ".mp4")
        try:
            backend.generate("a cat", 5, out, aspect="9:16", negative_prompt="text")
            self.assertEqual(out.read_bytes(), b"video")
        finally:
            out.unlink(missing_ok=True)
        method, url, body = calls[0]
        self.assertEqual(url, "https://queue.fal.run/m/x")
        self.assertEqual(body["duration"], "5")
        self.assertEqual(body["aspect_ratio"], "9:16")
        self.assertEqual(body["negative_prompt"], "text")

    def test_failure_status(self):
        def transport(method, url, body, headers):
            if method == "POST":
                return {"status_url": "S", "response_url": "R"}
            return {"status": "ERROR"}

        backend = FalBackend(api_key="k", poll_interval=0, transport=transport)
        with self.assertRaises(GenerationError):
            backend.generate("x", 5, Path("unused.mp4"))

    def test_requires_key(self):
        backend = FalBackend(api_key="")
        backend.api_key = ""
        with self.assertRaises(GenerationError):
            backend.generate("x", 5, Path("unused.mp4"))


class ScriptwriterTests(unittest.TestCase):
    def test_extract_json_with_fences(self):
        self.assertEqual(extract_json('```json\n{"a": 1}\n```'), {"a": 1})

    def test_write_brief_validates(self):
        payload = json.dumps(minimal())

        def transport(url, body, headers):
            self.assertIn("Product notes", body["messages"][0]["content"])
            return {"content": [{"type": "text", "text": payload}]}

        data = write_brief("a great product", transport=transport)
        self.assertEqual(data["name"], "Test ad")

    def test_write_brief_rejects_bad_schema(self):
        def transport(url, body, headers):
            return {"content": [{"type": "text", "text": '{"name": "x"}'}]}

        with self.assertRaises(BriefError):
            write_brief("notes", transport=transport)


if __name__ == "__main__":
    unittest.main()
