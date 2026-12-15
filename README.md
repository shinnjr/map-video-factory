# map-video-factory

Programmatic 9:16 vertical (`1080x1920`) MapLibre video factory for TikTok, Instagram Reels, and YouTube Shorts. Picks verified geographic locations from structured JSON packs, enforces zero-repeat episode selection in SQLite, lints scripts against defamation and PII rules, groups neural TTS word boundaries into 3-to-4-word kinetic captions inside platform safe zones, and drives Playwright + `ffmpeg`.

## Features

- **Zero-Repeat SQLite Ledger**: Guarantees the same `(fmt, region_slug, feature_id)` is never rendered twice.
- **Compliance & PII Copy Linter**: Blocks accusatory legal terms, apartment/unit-level PII, invalid coordinates, and out-of-bounds narration lengths before rendering.
- **Platform Safe-Zone Broadcast HUD**: Keeps overlays clear of the top 150px notch, right 135px action stack, and bottom 350px description overlay.
- **Kinetic Caption Phrasing**: Groups `edge-tts` WordBoundary timestamps (or macOS `say` fallback) into high-readability 3-to-4-word chunks and animated SVG metric sparklines.

## Quick Start

```bash
git clone https://github.com/shinnjr/map-video-factory.git
cd map-video-factory
PYTHONPATH=src python3 -m map_video_factory.cli --targets examples/targets.example.json --dry-run
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## License

All Rights Reserved (Source-Available, View-Only). See [LICENSE](LICENSE).
