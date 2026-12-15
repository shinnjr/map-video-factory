"""Local 9:16 HTML5 Canvas MapLibre-compatible choreography stage for headless Playwright recording."""

from __future__ import annotations

import html
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .episode_engine import EpisodeSpec


def render_stage_html(ep: EpisodeSpec) -> str:
    payload = json.dumps(
        {
            "episodeId": ep.episode_id,
            "title": ep.title,
            "lng": ep.lng,
            "lat": ep.lat,
            "cameraBeats": ep.camera_beats,
            "accent": ep.accent,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=1080, height=1920, initial-scale=1" />
  <title>{html.escape(ep.title)}</title>
  <style>
    html, body, #map-stage, #map-canvas {{
      width: 1080px;
      height: 1920px;
      margin: 0;
      padding: 0;
      overflow: hidden;
      background: #0c131d;
    }}
  </style>
</head>
<body>
  <div id="map-stage">
    <canvas id="map-canvas" width="1080" height="1920"></canvas>
  </div>
  <script>
    (function () {{
      const SPEC = {payload};
      const canvas = document.getElementById("map-canvas");
      const ctx = canvas.getContext("2d");
      const firstBeat = (SPEC.cameraBeats && SPEC.cameraBeats[0]) || {{}};
      const state = {{
        lng: Number(firstBeat.lng ?? SPEC.lng ?? -73.98),
        lat: Number(firstBeat.lat ?? SPEC.lat ?? 40.75),
        zoom: Number(firstBeat.zoom ?? 15.2),
        pitch: Number(firstBeat.pitch ?? 45),
        bearing: Number(firstBeat.bearing ?? -12),
        highlightId: SPEC.episodeId || "target",
        t0: performance.now(),
        frameCount: 0,
      }};

      window.__MAP_STUDIO__ = {{
        setCamera(cam) {{
          if (!cam) return;
          if (Array.isArray(cam.center) && cam.center.length >= 2) {{
            state.lng = Number(cam.center[0]);
            state.lat = Number(cam.center[1]);
          }}
          if (cam.lng !== undefined) state.lng = Number(cam.lng);
          if (cam.lat !== undefined) state.lat = Number(cam.lat);
          if (cam.zoom !== undefined) state.zoom = Number(cam.zoom);
          if (cam.pitch !== undefined) state.pitch = Number(cam.pitch);
          if (cam.bearing !== undefined) state.bearing = Number(cam.bearing);
        }},
        highlightFeature(id) {{
          state.highlightId = String(id || "");
        }},
        getFrameState() {{
          return {{ ...state }};
        }},
      }};

      function draw(now) {{
        state.frameCount += 1;
        const t = (now - state.t0) / 1000;
        const w = 1080, h = 1920;

        const grad = ctx.createLinearGradient(0, 0, 0, h);
        grad.addColorStop(0, "#101a28");
        grad.addColorStop(0.55, "#0d1622");
        grad.addColorStop(1, "#070c14");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, w, h);

        ctx.save();
        ctx.translate(w / 2, h * 0.56);
        const scale = Math.max(0.65, (state.zoom - 11.5) * 0.36);
        const tilt = Math.max(0.55, Math.cos((state.pitch * Math.PI) / 180));
        ctx.scale(scale, scale * tilt);
        ctx.rotate((state.bearing * Math.PI) / 180);

        const panX = ((state.lng - SPEC.lng) * 2800);
        const panY = ((state.lat - SPEC.lat) * -2800);
        ctx.translate(panX, panY);

        // Street grid blocks
        ctx.strokeStyle = "rgba(148, 163, 184, 0.16)";
        ctx.lineWidth = 2;
        for (let gx = -900; gx <= 900; gx += 90) {{
          ctx.beginPath();
          ctx.moveTo(gx, -1100);
          ctx.lineTo(gx, 1100);
          ctx.stroke();
        }}
        for (let gy = -1100; gy <= 1100; gy += 110) {{
          ctx.beginPath();
          ctx.moveTo(-900, gy);
          ctx.lineTo(900, gy);
          ctx.stroke();
        }}

        // Surrounding city parcels
        const accentHex = SPEC.accent === "green" ? "#16a34a" : SPEC.accent === "amber" ? "#d97706" : "#dc2626";
        for (let r = -3; r <= 3; r += 1) {{
          for (let c = -3; c <= 3; c += 1) {{
            if (r === 0 && c === 0) continue;
            ctx.fillStyle = "rgba(30, 41, 59, 0.85)";
            ctx.strokeStyle = "rgba(71, 85, 105, 0.5)";
            ctx.lineWidth = 1.5;
            ctx.fillRect(c * 90 + 10, r * 110 + 10, 70, 90);
            ctx.strokeRect(c * 90 + 10, r * 110 + 10, 70, 90);
          }}
        }}

        // Target parcel highlight + pulse radar
        ctx.fillStyle = accentHex;
        ctx.globalAlpha = 0.78;
        ctx.fillRect(-45, -55, 90, 110);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 4;
        ctx.strokeRect(-45, -55, 90, 110);

        const pulse = 58 + ((t * 42) % 85);
        ctx.beginPath();
        ctx.arc(0, 0, pulse, 0, Math.PI * 2);
        ctx.strokeStyle = accentHex;
        ctx.globalAlpha = Math.max(0.08, 1 - (pulse - 58) / 85);
        ctx.lineWidth = 5;
        ctx.stroke();
        ctx.globalAlpha = 1;

        ctx.restore();
        requestAnimationFrame(draw);
      }}

      requestAnimationFrame(draw);
    }})();
  </script>
</body>
</html>
"""


@contextmanager
def start_stage_server(ep: EpisodeSpec) -> Iterator[dict[str, Any]]:
    body = render_stage_html(ep).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path.split("?")[0] in {"/", "/stage"}:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(204)
            self.end_headers()

        def log_message(self, _format: str, *_args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield {"host": host, "port": port, "url": f"http://{host}:{port}/stage"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
