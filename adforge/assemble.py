"""Edit generated clips into finished ads with FFmpeg."""

from __future__ import annotations

from pathlib import Path

from . import ffmpeg
from .brief import ASPECTS, Brief, Shot
from .captions import build_cues, to_ass


def normalize(src: Path, dst: Path, duration: float, aspect: str, fps: int) -> Path:
    """Cover-scale + centre-crop to the target frame, trim, fix fps; drop audio."""
    w, h = ASPECTS[aspect]
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},setsar=1,fps={fps},format=yuv420p"
    )
    dst.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg.run([
        "-i", str(src), "-t", f"{duration:.3f}", "-vf", vf, "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
        "-video_track_timescale", "90000", str(dst),
    ])
    return dst


def concat(parts: list[Path], dst: Path) -> Path:
    """Join normalised parts losslessly (they share codec settings)."""
    listing = dst.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    ffmpeg.run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(dst)])
    listing.unlink(missing_ok=True)
    return dst


def finish(
    timeline: Path,
    shots: list[Shot],
    brief: Brief,
    aspect: str,
    dst: Path,
    font: str,
) -> Path:
    """Burn captions, add music (or a silent track), export a delivery file."""
    total = sum(s.duration for s in shots)
    ass_path = dst.with_suffix(".ass")
    ass_path.write_text(to_ass(build_cues(shots), aspect, font, brief.accent_color), encoding="utf-8")

    args = ["-i", str(timeline)]
    if brief.music:
        fade_out = max(total - 1.0, 0)
        args += ["-stream_loop", "-1", "-i", brief.music]
        audio = (
            f"[1:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,volume=0.8,"
            f"afade=t=in:d=0.3,afade=t=out:st={fade_out:.3f}:d=1.0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[a]"
        )
    else:
        # Some ad platforms reject video-only files: ship a silent stereo track.
        args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        audio = "[1:a]anull[a]"

    ass_escaped = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
    graph = f"[0:v]ass='{ass_escaped}'[v];{audio}"
    args += [
        "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-t", f"{total:.3f}", "-movflags", "+faststart", str(dst),
    ]
    ffmpeg.run(args)
    return dst


def contact_sheet(video: Path, shots: list[Shot], dst: Path, fps: int = 30) -> Path:
    """One frame from the middle of every shot, tiled: a 1-second review aid."""
    t, times = 0.0, []
    for s in shots:
        times.append(t + s.duration / 2)
        t += s.duration
    select = "+".join(f"eq(n\\,{int(x * fps)})" for x in times)
    cols = min(len(times), 6)
    rows = -(-len(times) // cols)
    ffmpeg.run([
        "-i", str(video), "-vf",
        f"select='{select}',scale=270:-2,tile={cols}x{rows}:padding=6:color=white",
        "-frames:v", "1", "-q:v", "3", str(dst),
    ])
    return dst
