"""Backend interface shared by every clip generator."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from pathlib import Path


class GenerationError(RuntimeError):
    pass


class Backend(ABC):
    #: identifier used in cache keys and reports
    name: str = "base"
    #: model identifier used in cache keys and reports
    model: str = ""
    #: clip lengths (seconds) the model can produce; shots are trimmed after
    allowed_durations: tuple[float, ...] = (5.0, 10.0)
    #: optional USD price per generated second, for cost reports
    price_per_second: float | None = None

    def generation_duration(self, shot_duration: float) -> float:
        """Smallest supported clip length that covers the shot."""
        for d in sorted(self.allowed_durations):
            if d >= shot_duration:
                return d
        return max(self.allowed_durations)

    def estimate_cost(self, seconds: float) -> float | None:
        if self.price_per_second is None:
            return None
        return round(seconds * self.price_per_second, 4)

    @abstractmethod
    def generate(
        self,
        prompt: str,
        duration: float,
        out_path: Path,
        *,
        aspect: str = "9:16",
        negative_prompt: str = "",
        label: str = "",
    ) -> Path:
        """Generate a clip of `duration` seconds at `out_path`; return the path."""


def ceil_seconds(x: float) -> int:
    return int(math.ceil(x))
