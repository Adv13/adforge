"""Automated quality control on every delivered file.

A human still judges the creative. The machine checks everything a human
should not have to: specs, duration, stray black frames, audio presence.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import ffmpeg
from .brief import ASPECTS

BLACK_MIN_SECONDS = 0.25


def black_segments(path: Path) -> list[tuple[float, float]]:
    log = ffmpeg.run_logged([
        "-i", str(path), "-vf", f"blackdetect=d={BLACK_MIN_SECONDS}:pix_th=0.08",
        "-an", "-f", "null", "-",
    ])
    return [
        (float(a), float(b))
        for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)
    ]


def check(path: Path, aspect: str, expected_duration: float, fps: int) -> dict:
    info = ffmpeg.video_info(path)
    w, h = ASPECTS[aspect]
    blacks = black_segments(path)
    checks = {
        "resolution": (info["width"], info["height"]) == (w, h),
        "duration": abs(info["duration"] - expected_duration) <= 0.15,
        "fps": abs(info["fps"] - fps) < 0.01,
        "codec_h264": info["codec"] == "h264",
        "has_audio": info["has_audio"],
        "no_black_gaps": not blacks,
    }
    return {
        "file": str(path),
        "aspect": aspect,
        "passed": all(checks.values()),
        "checks": checks,
        "measured": {**info, "black_segments": blacks},
        "expected": {"width": w, "height": h, "duration": expected_duration, "fps": fps},
    }
