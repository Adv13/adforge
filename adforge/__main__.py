"""Command line: python -m adforge {write,plan,render} ..."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .backends import get_backend
from .brief import BriefError, load_brief
from .pipeline import plan, plan_summary


def _backend(args):
    kwargs = {}
    if args.backend == "fal":
        if args.model:
            kwargs["model"] = args.model
        if args.price_per_second is not None:
            kwargs["price_per_second"] = args.price_per_second
    return get_backend(args.backend, **kwargs)


def cmd_write(args) -> int:
    from .scriptwriter import write_brief

    notes = Path(args.notes).read_text(encoding="utf-8") if Path(args.notes).exists() else args.notes
    data = write_brief(notes)
    out = Path(args.out)
    if out.suffix in {".yaml", ".yml"}:
        import yaml
        out.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    else:
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"brief written to {out} - review it before rendering")
    return 0


def cmd_plan(args) -> int:
    brief = load_brief(args.brief)
    backend = _backend(args)
    jobs = plan(brief, backend, Path(args.cache))
    for j in jobs:
        print(f"{j.shot.id:<16} {j.shot.duration:>4.1f}s  gen {j.gen_seconds:>4.1f}s  "
              f"{'cached' if j.cached else 'new   '}  {j.prompt[:70]}...")
    print(json.dumps(plan_summary(jobs, backend), indent=2))
    print(f"variants: {len(brief.hooks)} hooks x {len(brief.aspects)} aspects "
          f"= {len(brief.hooks) * len(brief.aspects)} files")
    return 0


def cmd_render(args) -> int:
    from .pipeline import render

    brief = load_brief(args.brief)
    manifest = render(
        brief, _backend(args), Path(args.out), cache_dir=Path(args.cache),
        only_hooks=args.hooks, aspects=args.aspects, workers=args.workers,
        keep_work=args.keep_work,
    )
    print(f"\n{len(manifest['deliverables'])} files in {args.out} "
          f"({manifest['elapsed_seconds']}s) - QC {'all passed' if manifest['all_qc_passed'] else 'FAILURES, see manifest.json'}")
    return 0 if manifest["all_qc_passed"] else 2


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="adforge", description="AI video ad pipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    w = sub.add_parser("write", help="draft a brief from product notes with Claude")
    w.add_argument("notes", help="product notes text or path to a text file")
    w.add_argument("-o", "--out", default="brief.yaml")
    w.set_defaults(func=cmd_write)

    for name, func, helptext in (("plan", cmd_plan, "show shots, cache hits and estimated cost"),
                                 ("render", cmd_render, "generate and edit every variant")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("brief")
        s.add_argument("--backend", default="demo", choices=["demo", "fal"])
        s.add_argument("--model", help="fal model id, e.g. fal-ai/kling-video/v2.5-turbo/pro/text-to-video")
        s.add_argument("--price-per-second", type=float, help="USD per generated second, for cost estimates")
        s.add_argument("--cache", default=".adforge-cache")
        s.set_defaults(func=func)
        if name == "render":
            s.add_argument("-o", "--out", default="output")
            s.add_argument("--hooks", nargs="*", help="only these hook ids")
            s.add_argument("--aspects", nargs="*", help="override output aspects, e.g. 9:16 4:5")
            s.add_argument("--workers", type=int, default=4)
            s.add_argument("--keep-work", action="store_true", help="keep intermediate files")

    args = p.parse_args(argv)
    try:
        return args.func(args)
    except (BriefError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
