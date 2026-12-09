"""fal.ai backend (Kling, Veo, Seedance... behind one API key).

Uses fal's queue REST API directly with the standard library, so there is
no SDK dependency:

    POST https://queue.fal.run/<model>        -> request_id, status_url, response_url
    GET  <status_url>                         -> IN_QUEUE | IN_PROGRESS | COMPLETED
    GET  <response_url>                       -> {"video": {"url": ...}}

Set FAL_KEY in the environment. Model ids and input fields differ between
models; override them in the brief or on the command line (see README).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from .base import Backend, GenerationError

DEFAULT_MODEL = "fal-ai/kling-video/v2.5-turbo/pro/text-to-video"
QUEUE_URL = "https://queue.fal.run"


class FalBackend(Backend):
    name = "fal"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        poll_interval: float = 5.0,
        timeout: float = 900.0,
        price_per_second: float | None = None,
        allowed_durations: tuple[float, ...] = (5.0, 10.0),
        transport=None,
        **_: object,
    ) -> None:
        self.model = model or os.environ.get("ADFORGE_FAL_MODEL", DEFAULT_MODEL)
        self.api_key = api_key or os.environ.get("FAL_KEY", "")
        self.poll_interval = poll_interval
        self.timeout = timeout
        self.price_per_second = price_per_second
        self.allowed_durations = allowed_durations
        # transport(method, url, body_dict|None, headers) -> dict ; injectable for tests
        self._transport = transport or _http_json
        self._download = _download if transport is None else (lambda url, path: transport("DOWNLOAD", url, None, {"path": str(path)}))

    # -- request body -------------------------------------------------------
    def build_input(self, prompt: str, duration: float, aspect: str, negative_prompt: str) -> dict:
        body = {
            "prompt": prompt,
            "duration": str(int(duration)),  # Kling expects "5" or "10"
            "aspect_ratio": aspect,
        }
        if negative_prompt:
            body["negative_prompt"] = negative_prompt
        return body

    # -- main entry point ---------------------------------------------------
    def generate(self, prompt, duration, out_path, *, aspect="9:16", negative_prompt="", label=""):
        if not self.api_key:
            raise GenerationError("FAL_KEY is not set (get one at fal.ai/dashboard/keys)")
        headers = {"Authorization": f"Key {self.api_key}", "Content-Type": "application/json"}
        body = self.build_input(prompt, duration, aspect, negative_prompt)

        submitted = self._transport("POST", f"{QUEUE_URL}/{self.model}", body, headers)
        status_url = submitted.get("status_url")
        response_url = submitted.get("response_url")
        if not status_url or not response_url:
            raise GenerationError(f"unexpected submit response: {submitted}")

        deadline = time.monotonic() + self.timeout
        while True:
            status = self._transport("GET", status_url, None, headers)
            state = status.get("status")
            if state == "COMPLETED":
                break
            if state not in {"IN_QUEUE", "IN_PROGRESS"}:
                raise GenerationError(f"[{label}] generation failed: {status}")
            if time.monotonic() > deadline:
                raise GenerationError(f"[{label}] timed out after {self.timeout:.0f}s")
            time.sleep(self.poll_interval)

        result = self._transport("GET", response_url, None, headers)
        url = (result.get("video") or {}).get("url")
        if not url:
            raise GenerationError(f"[{label}] no video url in result: {result}")
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        self._download(url, out_path)
        return out_path


def _http_json(method: str, url: str, body: dict | None, headers: dict) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise GenerationError(f"fal {method} {url} -> HTTP {exc.code}: {detail}") from exc


def _download(url: str, path: Path) -> None:
    with urllib.request.urlopen(url, timeout=300) as resp, open(path, "wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
