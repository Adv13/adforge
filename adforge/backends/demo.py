"""Offline backend: renders placeholder clips locally with FFmpeg.

Lets the whole pipeline (assembly, captions, variants, QC) run in CI and
on any laptop without an API key or spending a cent. Each placeholder shows
the shot id and the exact prompt that would be sent to the real model.
"""

from __future__ import annotations

import hashlib
import tempfile
import textwrap
from pathlib import Path

from .. import ffmpeg
from ..brief import ASPECTS
from .base import Backend

PALETTES = [
    ("0x1b1033", "0xb0476b"),
    ("0x0f2027", "0x2c9c8f"),
    ("0x2b1a0f", "0xd08c3a"),
    ("0x101828", "0x5b6cff"),
    ("0x1d2b12", "0x8fbf3a"),
    ("0x2a0f1f", "0xe0607e"),
]


class DemoBackend(Backend):
    name = "demo"
    model = "ffmpeg-placeholder"
    allowed_durations = (5.0, 10.0)
    price_per_second = 0.0

    def __init__(self, scale: float = 1.0, **_: object) -> None:
        # scale < 1 renders smaller frames (used by the test-suite for speed)
        self.scale = scale

    def generate(self, prompt, duration, out_path, *, aspect="9:16", negative_prompt="", label=""):
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        w, h = ASPECTS[aspect]
        w, h = int(w * self.scale) // 2 * 2, int(h * self.scale) // 2 * 2
        digest = int(hashlib.sha256(prompt.encode()).hexdigest(), 16)
        c0, c1 = PALETTES[digest % len(PALETTES)]
        font = ffmpeg.find_font()
        size = max(10, int(34 * self.scale))

        wrapped = "\n".join(textwrap.wrap(prompt, width=38)[:9])
        with tempfile.TemporaryDirectory() as tmp:
            txt = Path(tmp) / "prompt.txt"
            txt.write_text(f"DEMO CLIP  {label}\n\n{wrapped}", encoding="utf-8")
            vf = (
                f"drawtext=font='{font}':textfile='{txt}':fontcolor=white@0.92:"
                f"fontsize={size}:line_spacing={size // 3}:x=(w-text_w)/2:y=h*0.06:"
                f"box=1:boxcolor=black@0.35:boxborderw={size // 2}"
            )
            ffmpeg.run([
                "-f", "lavfi",
                "-i", f"gradients=s={w}x{h}:d={duration}:r=30:c0={c0}:c1={c1}:speed=0.02",
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                str(out_path),
            ])
        return out_path
