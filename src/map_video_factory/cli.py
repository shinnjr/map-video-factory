"""CLI entrypoint for map-video-factory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .episode_engine import VideoLedger, build_episodes_from_catalog
from .render_video import render_episode_video
from .review_board import write_review_artifacts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Programmatic 9:16 MapLibre episode planner, linter, and video renderer")
    parser.add_argument("--targets", required=True, help="Path to targets JSON catalog")
    parser.add_argument("--formats", default="", help="Optional comma-separated format filter")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--ledger", default="", help="Optional SQLite ledger path for zero-repeat filtering")
    parser.add_argument("--dry-run", action="store_true", help="Emit compliant episode specs as JSON")
    parser.add_argument("--render", action="store_true", help="Render 9:16 MP4 videos, thumbnails, and review artifacts")
    parser.add_argument("--out-dir", default="./output", help="Output directory for rendered MP4s and review board")
    parser.add_argument("--stage-url", default="", help="Optional external MapLibre stage URL")
    parser.add_argument("--duration", type=float, default=0.0, help="Optional fixed render duration override in seconds")
    args = parser.parse_args(argv)

    catalog = json.loads(Path(args.targets).read_text(encoding="utf-8"))
    formats = [x.strip() for x in args.formats.split(",") if x.strip()] or None
    ledger = VideoLedger(Path(args.ledger)) if args.ledger else None
    try:
        eps = build_episodes_from_catalog(catalog, formats=formats, ledger=ledger, limit=max(1, args.count))
        if not args.render or args.dry_run:
            print(json.dumps([ep.to_dict() for ep in eps], indent=2, ensure_ascii=False))
            return 0

        out_dir = Path(args.out_dir)
        rendered = []
        for ep in eps:
            res = render_episode_video(
                ep,
                out_dir,
                stage_url=args.stage_url or None,
                duration_override=args.duration if args.duration > 0 else None,
            )
            if ledger is not None:
                ledger.record(ep, res["mp4_path"], res["thumb_path"])
            rendered.append(res)
        board = write_review_artifacts(rendered, out_dir)
        print(json.dumps({"rendered": len(rendered), "artifacts": board, "episodes": rendered}, indent=2, ensure_ascii=False))
        return 0
    finally:
        if ledger is not None:
            ledger.close()


if __name__ == "__main__":
    raise SystemExit(main())
