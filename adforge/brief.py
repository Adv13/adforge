"""Brief loading and validation.

A brief describes one ad: a shared body (shots), several interchangeable
hooks (the first seconds, where most ads win or lose), and output settings.
Briefs can be YAML (needs PyYAML) or JSON.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

ASPECTS = {
    "9:16": (1080, 1920),  # Reels, TikTok, Shorts, Stories
    "4:5": (1080, 1350),   # Meta feed
    "1:1": (1080, 1080),   # square feed
}


class BriefError(ValueError):
    """Raised when a brief is missing fields or has invalid values."""


@dataclass
class Shot:
    id: str
    prompt: str
    duration: float
    caption: str = ""
    camera: str = ""

    def full_prompt(self, style: str) -> str:
        parts = [self.prompt.strip()]
        if self.camera:
            parts.append(f"Camera: {self.camera.strip()}.")
        if style:
            parts.append(style.strip())
        return " ".join(parts)


@dataclass
class Brief:
    name: str
    product: str
    style: str
    hooks: list[Shot]
    body: list[Shot]
    aspects: list[str] = field(default_factory=lambda: ["9:16"])
    fps: int = 30
    negative_prompt: str = ""
    music: str | None = None
    accent_color: str = "#FFD84D"
    source_path: Path | None = None

    def variants(self) -> list[tuple[Shot, list[Shot]]]:
        """Every hook paired with the shared body."""
        return [(hook, [hook, *self.body]) for hook in self.hooks]

    def all_shots(self) -> list[Shot]:
        return [*self.hooks, *self.body]


def _read(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError as exc:  # pragma: no cover - environment specific
            raise BriefError("YAML briefs need PyYAML: pip install pyyaml (or use JSON)") from exc
        return yaml.safe_load(text) or {}
    return json.loads(text)


def _shot(raw: dict, where: str) -> Shot:
    if not isinstance(raw, dict):
        raise BriefError(f"{where}: expected a mapping, got {type(raw).__name__}")
    missing = [k for k in ("id", "prompt", "duration") if k not in raw]
    if missing:
        raise BriefError(f"{where}: missing {', '.join(missing)}")
    duration = float(raw["duration"])
    if not 0.5 <= duration <= 10:
        raise BriefError(f"{where}: duration {duration}s must be between 0.5 and 10")
    return Shot(
        id=str(raw["id"]),
        prompt=str(raw["prompt"]),
        duration=duration,
        caption=str(raw.get("caption", "")),
        camera=str(raw.get("camera", "")),
    )


def parse_brief(data: dict, source_path: Path | None = None) -> Brief:
    for key in ("name", "product", "hooks", "body"):
        if key not in data:
            raise BriefError(f"brief: missing '{key}'")
    hooks = [_shot(h, f"hooks[{i}]") for i, h in enumerate(data["hooks"])]
    body = [_shot(s, f"body[{i}]") for i, s in enumerate(data["body"])]
    if not hooks:
        raise BriefError("brief: at least one hook is required")
    if not body:
        raise BriefError("brief: at least one body shot is required")
    ids = [s.id for s in hooks + body]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise BriefError(f"brief: duplicate shot ids {dupes}")

    out = data.get("output", {}) or {}
    aspects = list(out.get("aspects", ["9:16"]))
    bad = [a for a in aspects if a not in ASPECTS]
    if bad:
        raise BriefError(f"output.aspects: unsupported {bad}; use {sorted(ASPECTS)}")

    music = out.get("music")
    if music and source_path is not None and not Path(music).is_absolute():
        music = str((source_path.parent / music).resolve())

    return Brief(
        name=str(data["name"]),
        product=str(data["product"]),
        style=str(data.get("style", "")),
        hooks=hooks,
        body=body,
        aspects=aspects,
        fps=int(out.get("fps", 30)),
        negative_prompt=str(data.get("negative_prompt", "")),
        music=music,
        accent_color=str(out.get("accent_color", "#FFD84D")),
        source_path=source_path,
    )


def load_brief(path: str | Path) -> Brief:
    p = Path(path)
    if not p.exists():
        raise BriefError(f"brief not found: {p}")
    return parse_brief(_read(p), source_path=p)
