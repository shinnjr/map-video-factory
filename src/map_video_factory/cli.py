"""CLI entrypoint for map-video-factory."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .episode_engine import VideoLedger, build_episodes_from_catalog


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Programmatic 9:16 MapLibre episode planner & linter")
    parser.add_argument("--targets", required=True, help="Path to targets JSON catalog")
    parser.add_argument("--formats", default="", help="Optional comma-separated format filter")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--ledger", default="", help="Optional SQLite ledger path for zero-repeat filtering")
    parser.add_argument("--dry-run", action="store_true", help="Emit compliant episode specs as JSON")
    args = parser.parse_args(argv)

    catalog = json.loads(Path(args.targets).read_text(encoding="utf-8"))
    formats = [x.strip() for x in args.formats.split(",") if x.strip()] or None
    ledger = VideoLedger(Path(args.ledger)) if args.ledger else None
    try:
        eps = build_episodes_from_catalog(catalog, formats=formats, ledger=ledger, limit=max(1, args.count))
        print(json.dumps([ep.to_dict() for ep in eps], indent=2, ensure_ascii=False))
        return 0
    finally:
        if ledger is not None:
            ledger.close()


if __name__ == "__main__":
    raise SystemExit(main())
