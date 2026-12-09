"""Brief writer: product notes in, production-ready brief out (via Claude).

The model acts as a direct-response creative strategist: it writes the
hooks, the shared body, per-shot generation prompts and caption copy, and
returns strict JSON that is validated by the same parser as hand-written
briefs. A human reviews the brief before anything is generated.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from .brief import BriefError, parse_brief

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"

SYSTEM = """You are a senior direct-response creative strategist and AI video director.
Write ONE short-form paid-social video ad as strict JSON, no prose, no code fences.

Schema:
{
  "name": str,                      # internal ad name
  "product": str,
  "style": str,                     # visual style appended to every shot prompt
  "negative_prompt": str,
  "hooks": [Shot, ...],             # 3 alternative opening shots, 2-3 s each
  "body":  [Shot, ...],             # 3-5 shots shared by every hook; last shot = CTA
  "output": {"aspects": ["9:16", "4:5"], "fps": 30, "accent_color": "#RRGGBB"}
}
Shot = {"id": snake_case str, "duration": float 1.5-4,
        "prompt": str (concrete, visual, one action, one subject, lighting, lens),
        "camera": str (one camera move),
        "caption": str (max 8 words, wrap 1-2 key words in *asterisks*)}

Rules:
- Each hook uses a different angle: pattern interrupt, problem/pain, curiosity or bold claim.
- Total length with any hook: 10-20 seconds.
- Prompts describe what the camera sees. Never ask the model to render text or logos.
- No medical, financial or before/after claims the product notes do not support.
"""


def write_brief(notes: str, *, model: str | None = None, api_key: str | None = None,
                transport=None) -> dict:
    api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key and transport is None:
        raise BriefError("ANTHROPIC_API_KEY is not set")
    body = {
        "model": model or os.environ.get("ADFORGE_CLAUDE_MODEL", DEFAULT_MODEL),
        "max_tokens": 4000,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": f"Product notes:\n{notes.strip()}"}],
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    response = (transport or _post)(API_URL, body, headers)
    text = "".join(b.get("text", "") for b in response.get("content", []) if b.get("type") == "text")
    data = extract_json(text)
    parse_brief(data)  # raises BriefError if the model broke the schema
    return data


def extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise BriefError("model returned no JSON object")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise BriefError(f"model returned invalid JSON: {exc}") from exc


def _post(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        raise BriefError(f"Claude API HTTP {exc.code}: {exc.read().decode(errors='replace')[:500]}") from exc
