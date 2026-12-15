# map-video-factory

Programmatic 9:16 vertical (`1080x1920`) MapLibre video factory for TikTok, Instagram Reels, and YouTube Shorts. Picks verified geographic locations from structured JSON packs, enforces zero-repeat episode selection in SQLite, lints scripts against defamation and PII rules, drives headless Playwright choreography over an animated stage server (or custom MapLibre URL), muxes H.264/AAC MP4s with EBU R128 loudnorm via `ffmpeg`, and emits `review.html` + `posting_queue.csv`.

## Features

- **Zero-Repeat SQLite Ledger**: Guarantees the same `(fmt, region_slug, feature_id)` is never rendered twice.
- **Compliance & PII Copy Linter**: Blocks accusatory legal terms, apartment/unit-level PII, invalid coordinates, and out-of-bounds narration lengths before rendering.
- **Playwright 9:16 Stage & Broadcast HUD**: Offline HTML5 Canvas stage server (or external MapLibre page), safe-zone overlays (top 150px, right 135px, bottom 350px clear), SVG metric sparklines, and kinetic WordBoundary captions.
- **ffmpeg H.264/AAC Muxing & QA Board**: Produces social-ready `1080x1920` `yuv420p` MP4s normalized to `-14 LUFS` with a subtle 110Hz studio audio bed, `ffprobe` codec verification, PNG thumbnails, `posting_queue.csv`, and `review.html`.

## Quick Start

```bash
git clone https://github.com/shinnjr/map-video-factory.git
cd map-video-factory
PYTHONPATH=src python3 -m map_video_factory.cli --targets examples/targets.example.json --dry-run
PYTHONPATH=src python3 -m map_video_factory.cli --targets examples/targets.example.json --render --count 1 --out-dir ./output
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

All Rights Reserved (Source-Available, View-Only). See [LICENSE](LICENSE).
