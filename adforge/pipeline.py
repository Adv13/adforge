"""Orchestration: plan -> generate (cached, parallel) -> assemble -> QC."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from . import assemble, ffmpeg, qc
from .backends import Backend
from .brief import Brief, Shot

GEN_ASPECT = "9:16"  # generate tall once; other aspects are centre-cropped


@dataclass
class Job:
    shot: Shot
    prompt: str
    gen_seconds: float
    key: str
    cached: bool


def cache_key(backend: Backend, prompt: str, seconds: float, negative: str) -> str:
    raw = json.dumps([backend.name, backend.model, prompt, seconds, GEN_ASPECT, negative])
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


def plan(brief: Brief, backend: Backend, cache_dir: Path) -> list[Job]:
    jobs = []
    for shot in brief.all_shots():
        prompt = shot.full_prompt(brief.style)
        secs = backend.generation_duration(shot.duration)
        key = cache_key(backend, prompt, secs, brief.negative_prompt)
        jobs.append(Job(shot, prompt, secs, key, (cache_dir / f"{key}.mp4").exists()))
    return jobs


def plan_summary(jobs: list[Job], backend: Backend) -> dict:
    todo = [j for j in jobs if not j.cached]
    seconds = sum(j.gen_seconds for j in todo)
    return {
        "backend": backend.name,
        "model": backend.model,
        "shots_total": len(jobs),
        "shots_cached": len(jobs) - len(todo),
        "shots_to_generate": len(todo),
        "seconds_to_generate": seconds,
        "estimated_cost_usd": backend.estimate_cost(seconds),
    }


def generate_all(jobs: list[Job], backend: Backend, brief: Brief, cache_dir: Path,
                 workers: int = 4, log=print) -> dict[str, Path]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    clips: dict[str, Path] = {}

    def work(job: Job) -> Path:
        target = cache_dir / f"{job.key}.mp4"
        if target.exists():
            return target
        tmp = target.with_suffix(".part.mp4")
        backend.generate(job.prompt, job.gen_seconds, tmp, aspect=GEN_ASPECT,
                         negative_prompt=brief.negative_prompt, label=job.shot.id)
        tmp.replace(target)
        return target

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(work, j): j for j in jobs}
        for fut in as_completed(futures):
            job = futures[fut]
            clips[job.shot.id] = fut.result()
            log(f"  clip ready  {job.shot.id:<14} {'(cache)' if job.cached else ''}")
    return clips


def render(brief: Brief, backend: Backend, out_dir: Path, *, cache_dir: Path | None = None,
           only_hooks: list[str] | None = None, aspects: list[str] | None = None,
           workers: int = 4, keep_work: bool = False, log=print) -> dict:
    ffmpeg.require()
    started = time.monotonic()
    out_dir = Path(out_dir)
    cache_dir = Path(cache_dir or out_dir.parent / ".adforge-cache")
    work = out_dir / "_work"
    aspects = aspects or brief.aspects
    hooks = [h for h in brief.hooks if not only_hooks or h.id in only_hooks]
    if not hooks:
        raise ValueError(f"no hooks match {only_hooks}")

    needed = {h.id for h in hooks} | {s.id for s in brief.body}
    jobs = [j for j in plan(brief, backend, cache_dir) if j.shot.id in needed]
    summary = plan_summary(jobs, backend)
    log(f"plan: {summary['shots_to_generate']} to generate, {summary['shots_cached']} cached")

    clips = generate_all(jobs, backend, brief, cache_dir, workers, log)
    font = ffmpeg.find_font()
    deliverables, reports = [], []

    for aspect in aspects:
        tag = aspect.replace(":", "x")
        norm = {}
        for shot in [*hooks, *brief.body]:
            norm[shot.id] = assemble.normalize(
                clips[shot.id], work / tag / f"{shot.id}.mp4", shot.duration, aspect, brief.fps)
        for hook in hooks:
            shots = [hook, *brief.body]
            stem = f"{_slug(brief.name)}_{hook.id}_{tag}"
            timeline = assemble.concat([norm[s.id] for s in shots], work / tag / f"{stem}_timeline.mp4")
            final = assemble.finish(timeline, shots, brief, aspect, out_dir / f"{stem}.mp4", font)
            sheet = assemble.contact_sheet(final, shots, out_dir / f"{stem}_sheet.jpg", brief.fps)
            report = qc.check(final, aspect, sum(s.duration for s in shots), brief.fps)
            reports.append(report)
            deliverables.append({"hook": hook.id, "aspect": aspect, "video": final.name,
                                 "contact_sheet": sheet.name, "qc_passed": report["passed"]})
            log(f"  rendered   {final.name}  QC {'PASS' if report['passed'] else 'FAIL'}")

    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    for f in out_dir.glob("*.ass"):
        if not keep_work:
            f.unlink()

    manifest = {
        "brief": brief.name,
        "product": brief.product,
        "plan": summary,
        "deliverables": deliverables,
        "qc": reports,
        "all_qc_passed": all(r["passed"] for r in reports),
        "elapsed_seconds": round(time.monotonic() - started, 1),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "ad"
