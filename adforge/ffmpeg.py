"""Thin wrappers around the ffmpeg / ffprobe binaries."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


class FFmpegError(RuntimeError):
    pass


def require() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise FFmpegError(f"{tool} not found on PATH; install FFmpeg first")


def run(args: list[str]) -> str:
    """Run ffmpeg with args; return stderr (ffmpeg logs there)."""
    cmd = ["ffmpeg", "-hide_banner", "-y", "-loglevel", "error", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(f"ffmpeg failed ({proc.returncode}):\n{' '.join(cmd)}\n{proc.stderr[-2000:]}")
    return proc.stderr


def run_logged(args: list[str]) -> str:
    """Like run() but keeps info-level logs (needed by analysis filters)."""
    cmd = ["ffmpeg", "-hide_banner", "-nostats", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(f"ffmpeg failed ({proc.returncode}):\n{proc.stderr[-2000:]}")
    return proc.stderr


def probe(path: str | Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(f"ffprobe failed on {path}: {proc.stderr}")
    return json.loads(proc.stdout)


def video_info(path: str | Path) -> dict:
    data = probe(path)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    if v is None:
        raise FFmpegError(f"no video stream in {path}")
    num, den = (int(x) for x in v.get("r_frame_rate", "0/1").split("/"))
    return {
        "width": int(v["width"]),
        "height": int(v["height"]),
        "fps": round(num / den, 3) if den else 0.0,
        "duration": float(data["format"].get("duration", 0.0)),
        "has_audio": a is not None,
        "size_bytes": int(data["format"].get("size", 0)),
        "codec": v.get("codec_name"),
    }


def find_font() -> str:
    """Best available bold sans font for captions, via fontconfig."""
    for family in ("Poppins:bold", "Montserrat:extrabold", "DejaVu Sans:bold"):
        try:
            out = subprocess.run(
                ["fc-match", "-f", "%{family[0]}|%{file}", family],
                capture_output=True, text=True, check=True,
            ).stdout
            name, file = out.split("|", 1)
            if file and Path(file).exists():
                return name
        except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
            continue
    return "Sans"
