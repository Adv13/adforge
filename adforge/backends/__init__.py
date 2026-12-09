"""Clip generation backends."""

from __future__ import annotations

from .base import Backend, GenerationError
from .demo import DemoBackend
from .fal import FalBackend


def get_backend(name: str, **kwargs) -> Backend:
    name = name.lower()
    if name == "demo":
        return DemoBackend(**kwargs)
    if name == "fal":
        return FalBackend(**kwargs)
    raise ValueError(f"unknown backend '{name}' (choose: demo, fal)")


__all__ = ["Backend", "GenerationError", "DemoBackend", "FalBackend", "get_backend"]
