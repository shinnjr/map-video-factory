"""Safe-zone 9:16 HUD markup, SVG sparklines, and Playwright + ffmpeg render helpers."""

from __future__ import annotations

import html
from typing import Any

from .episode_engine import EpisodeSpec

SAFE_ZONE_SPEC = {
    "width": 1080,
    "height": 1920,
    "top_clear_px": 150,
    "right_clear_px": 135,
    "bottom_clear_px": 350,
}

STUDIO_CSS = """
html, body, #map-stage, #map-canvas {
  width: 1080px !important;
  height: 1920px !important;
  margin: 0 !important;
  padding: 0 !important;
  overflow: hidden !important;
}
#mv-studio-hud { position: fixed; inset: 0; z-index: 9999; pointer-events: none; font-family: Inter, sans-serif; }
.mv-card { position: absolute; top: 150px; left: 52px; right: 52px; background: rgba(255,255,255,0.96); border-radius: 28px; padding: 28px 32px; }
.mv-cap-stage { position: absolute; left: 48px; right: 135px; bottom: 390px; display: flex; flex-direction: column; gap: 14px; }
"""


def build_sparkline_svg(spark: list[dict[str, Any]]) -> str:
    if len(spark) < 2:
        return ""
    w, h, pad = 900, 96, 16
    max_v = max(1, *(int(p["val"]) for p in spark))
    pts = []
    for idx, p in enumerate(spark):
        x = pad + (idx / (len(spark) - 1)) * (w - pad * 2)
        y = h - pad - (int(p["val"]) / max_v) * (h - pad * 2)
        pts.append((round(x), round(y), p["yr"], int(p["val"])))
    path_d = " ".join(f"{'M' if i == 0 else 'L'}{x},{y}" for i, (x, y, _, _) in enumerate(pts))
    circles = "".join(
        f'<circle cx="{x}" cy="{y}" r="8" fill="#dc2626" stroke="#ffffff" stroke-width="3" />'
        for x, y, _, _ in pts
    )
    lbls = "".join(f"<span>{html.escape(str(yr))}: <strong>{val:,}</strong></span>" for _, _, yr, val in pts)
    return (
        f'<svg viewBox="0 0 {w} {h}" width="100%" height="92" style="display:block">'
        f'<path d="{path_d}" fill="none" stroke="#dc2626" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" />'
        f"{circles}</svg><div class='mv-spark-lbls'>{lbls}</div>"
    )


def hud_markup(ep: EpisodeSpec) -> str:
    esc = html.escape
    kpis_html = "".join(
        f'<div class="mv-kpi"><div class="mv-kpi-k">{esc(str(k["label"]))}</div>'
        f'<div class="mv-kpi-v {esc(str(k.get("tone", "neutral")))}">{esc(str(k["value"]))}</div></div>'
        for k in ep.kpis
    )
    spark_html = build_sparkline_svg(ep.sparkline)
    domain_clean = esc(ep.public_origin.replace("https://", "").replace("http://", ""))
    return f"""
    <div id="mv-studio-hud">
      <div id="mv-card" class="mv-card">
        <span class="mv-badge {esc(ep.accent)}">{esc(ep.badge)}</span>
        <span class="mv-brand-mini">{esc(ep.brand_name)}</span>
        <h1 class="mv-title">{esc(ep.title)}</h1>
        <p class="mv-sub">{esc(ep.subtitle)}</p>
        <div class="mv-kpis">{kpis_html}</div>
        <div class="mv-spark-wrap">{spark_html}</div>
        <div class="mv-receipt">{esc(ep.receipt_line)}</div>
      </div>
      <div class="mv-cap-stage">
        <div id="mv-cap-box" class="mv-cap-box"></div>
        <div class="mv-cta-pill">Inspect full record at <strong>{domain_clean}</strong></div>
      </div>
    </div>
    """
