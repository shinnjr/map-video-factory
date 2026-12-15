"""Generate review.html QA board, manifest.json, and posting_queue.csv for rendered video batches."""

from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any


def write_review_artifacts(results: list[dict[str, Any]], out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps({"count": len(results), "episodes": results}, indent=2), encoding="utf-8")

    csv_path = out_dir / "posting_queue.csv"
    fieldnames = ["episode_id", "fmt", "region_slug", "title", "mp4_path", "thumb_path", "duration_sec", "post_caption", "pinned_comment", "hashtags", "deep_link"]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for item in results:
            ep = item.get("episode") or {}
            probe = item.get("probe") or {}
            writer.writerow(
                {
                    "episode_id": ep.get("episode_id", ""),
                    "fmt": ep.get("fmt", ""),
                    "region_slug": ep.get("region_slug", ""),
                    "title": ep.get("title", ""),
                    "mp4_path": item.get("mp4_path", ""),
                    "thumb_path": item.get("thumb_path", ""),
                    "duration_sec": probe.get("duration_sec", item.get("duration_sec", 0)),
                    "post_caption": ep.get("post_caption", ""),
                    "pinned_comment": ep.get("pinned_comment", ""),
                    "hashtags": " ".join(ep.get("hashtags") or []),
                    "deep_link": ep.get("deep_link", ""),
                }
            )

    cards_html = []
    for item in results:
        ep = item.get("episode") or {}
        probe = item.get("probe") or {}
        mp4_name = html.escape(Path(str(item.get("mp4_path", ""))).name)
        thumb_name = html.escape(Path(str(item.get("thumb_path", ""))).name)
        cards_html.append(
            f"""
            <article class="card">
              <div class="meta">
                <span class="pill">{html.escape(str(ep.get("fmt", "")))}</span>
                <span class="pill">{html.escape(str(probe.get("duration_sec", 0)))}s</span>
                <span class="pill">{html.escape(str(probe.get("width", 1080)))}x{html.escape(str(probe.get("height", 1920)))}</span>
              </div>
              <h2>{html.escape(str(ep.get("title", "")))}</h2>
              <p class="sub">{html.escape(str(ep.get("subtitle", "")))}</p>
              <video controls preload="metadata" poster="{thumb_name}" src="{mp4_name}"></video>
              <p class="cap"><strong>Caption:</strong> {html.escape(str(ep.get("post_caption", "")))}</p>
              <p class="cap"><strong>Pinned comment:</strong> {html.escape(str(ep.get("pinned_comment", "")))}</p>
            </article>
            """
        )

    review_html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Map Video Factory Review Board</title>
  <style>
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #f8fafc; padding: 24px; }}
    header {{ max-width: 1200px; margin: 0 auto 24px; display: flex; justify-content: space-between; align-items: baseline; }}
    .grid {{ max-width: 1200px; margin: 0 auto; display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 20px; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 14px; padding: 16px; display: flex; flex-direction: column; gap: 10px; }}
    .meta {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    .pill {{ font-size: 12px; font-weight: 700; padding: 3px 9px; border-radius: 999px; background: #0f172a; color: #38bdf8; border: 1px solid #334155; }}
    h2 {{ margin: 0; font-size: 18px; }}
    .sub {{ margin: 0; color: #94a3b8; font-size: 13px; }}
    video {{ width: 100%; aspect-ratio: 9 / 16; background: #020617; border-radius: 10px; }}
    .cap {{ margin: 0; font-size: 13px; line-height: 1.45; color: #cbd5e1; }}
  </style>
</head>
<body>
  <header>
    <h1>Review Board ({len(results)} episodes)</h1>
    <a href="posting_queue.csv" style="color:#38bdf8">Download posting_queue.csv</a>
  </header>
  <section class="grid">{"".join(cards_html)}</section>
</body>
</html>
"""
    review_path = out_dir / "review.html"
    review_path.write_text(review_html, encoding="utf-8")
    return {
        "manifest_path": str(manifest_path),
        "posting_queue_csv": str(csv_path),
        "review_html": str(review_path),
    }
