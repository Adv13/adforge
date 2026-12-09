"""Animated burned-in captions as an ASS subtitle file.

Short-form ads are mostly watched muted, so captions carry the message.
Each shot caption is split into punchy chunks of up to three words that pop
in one after another. Words wrapped in *asterisks* in the brief are drawn in
the accent colour. Placement respects a safe zone so platform UI (buttons,
username, description) does not cover the text on 9:16 placements.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .brief import ASPECTS, Shot

MAX_WORDS = 3
MAX_CHARS = 18

# Fraction of frame height kept free at the bottom for platform UI.
SAFE_BOTTOM = {"9:16": 0.36, "4:5": 0.14, "1:1": 0.12}


@dataclass
class Cue:
    start: float
    end: float
    text: str  # may contain *accent* markers


def chunk_caption(text: str) -> list[str]:
    """Split a caption into chunks of <= MAX_WORDS words / ~MAX_CHARS chars."""
    words = text.split()
    chunks: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        plain = candidate.replace("*", "")
        if current and (len(current) >= MAX_WORDS or len(plain) > MAX_CHARS):
            chunks.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        chunks.append(" ".join(current))
    return _balance_accents(chunks)


def _balance_accents(chunks: list[str]) -> list[str]:
    """Keep *accent* spans valid when a multi-word accent is split across chunks."""
    out, open_accent = [], False
    for chunk in chunks:
        if open_accent:
            chunk = "*" + chunk
        if chunk.count("*") % 2 == 1:
            chunk += "*"
            open_accent = True
        else:
            open_accent = False
        out.append(chunk)
    return out


def build_cues(shots: list[Shot]) -> list[Cue]:
    """Lay caption chunks over the timeline, weighted by chunk length."""
    cues: list[Cue] = []
    t = 0.0
    for shot in shots:
        chunks = chunk_caption(shot.caption) if shot.caption.strip() else []
        if chunks:
            weights = [max(len(c.replace("*", "")), 4) for c in chunks]
            total = sum(weights)
            start = t
            for chunk, w in zip(chunks, weights):
                end = start + shot.duration * w / total
                cues.append(Cue(round(start, 3), round(end, 3), chunk))
                start = end
        t += shot.duration
    return cues


def _ass_time(seconds: float) -> str:
    cs = int(round(seconds * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_color(hex_rgb: str) -> str:
    h = hex_rgb.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise ValueError(f"bad colour {hex_rgb!r}, expected #RRGGBB")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}".upper()


def _render_text(text: str, accent: str) -> str:
    text = text.replace("{", "(").replace("}", ")").replace("\\", "/").upper()
    parts = text.split("*")
    out = []
    for i, part in enumerate(parts):
        out.append(f"{{\\c{accent}}}{part}{{\\c&H00FFFFFF}}" if i % 2 else part)
    return "".join(out)


def to_ass(cues: list[Cue], aspect: str, font: str, accent_color: str = "#FFD84D") -> str:
    w, h = ASPECTS[aspect]
    size = int(w * 0.085)
    margin_v = int(h * SAFE_BOTTOM[aspect])
    accent = _ass_color(accent_color)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Pop,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,1,0,1,{max(4, size // 11)},{max(2, size // 22)},2,{int(w * 0.08)},{int(w * 0.08)},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    pop = "{\\fscx72\\fscy72\\t(0,90,\\fscx106\\fscy106)\\t(90,150,\\fscx100\\fscy100)}"
    lines = [
        f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},Pop,,0,0,0,,{pop}{_render_text(c.text, accent)}"
        for c in cues
    ]
    return header + "\n".join(lines) + "\n"
