"""Safe-zone 9:16 HUD markup, SVG sparklines, Playwright recorder, and ffmpeg H.264/AAC muxer."""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from .episode_engine import EpisodeSpec
from .stage_server import start_stage_server
from .voiceover import DEFAULT_RATE, DEFAULT_VOICE, synthesize_voiceover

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
#mv-studio-hud { position: fixed; inset: 0; z-index: 9999; pointer-events: none; font-family: Inter, system-ui, -apple-system, sans-serif; color: #0f172a; }
.mv-card { position: absolute; top: 150px; left: 48px; right: 48px; background: rgba(255,255,255,0.96); border: 2px solid rgba(15,23,42,0.08); box-shadow: 0 24px 60px rgba(2,6,23,0.45); border-radius: 28px; padding: 28px 32px; }
.mv-badge { display: inline-block; font-size: 22px; font-weight: 800; letter-spacing: 0.08em; padding: 7px 16px; border-radius: 999px; color: #ffffff; background: #dc2626; }
.mv-badge.green { background: #16a34a; }
.mv-badge.amber { background: #d97706; }
.mv-brand-mini { float: right; font-size: 22px; font-weight: 800; color: #475569; margin-top: 6px; }
.mv-title { margin: 14px 0 8px; font-size: 46px; line-height: 1.08; font-weight: 900; letter-spacing: -0.025em; }
.mv-sub { margin: 0 0 18px; font-size: 26px; line-height: 1.3; color: #475569; font-weight: 600; }
.mv-kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 16px; }
.mv-kpi { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 18px; padding: 14px 16px; }
.mv-kpi-k { font-size: 18px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; }
.mv-kpi-v { font-size: 38px; font-weight: 900; margin-top: 4px; color: #0f172a; }
.mv-kpi-v.red { color: #dc2626; }
.mv-kpi-v.green { color: #16a34a; }
.mv-kpi-v.amber { color: #d97706; }
.mv-spark-lbls { display: flex; justify-content: space-between; font-size: 20px; color: #475569; margin-top: 6px; }
.mv-receipt { margin-top: 14px; padding-top: 12px; border-top: 1px solid #e2e8f0; font-size: 21px; font-weight: 600; color: #334155; }
.mv-cap-stage { position: absolute; left: 48px; right: 135px; bottom: 370px; display: flex; flex-direction: column; gap: 14px; }
.mv-cap-box { background: rgba(2,6,23,0.88); color: #ffffff; border: 2px solid rgba(255,255,255,0.16); border-radius: 22px; padding: 18px 24px; font-size: 40px; font-weight: 900; line-height: 1.15; min-height: 60px; box-shadow: 0 14px 36px rgba(2,6,23,0.55); }
.mv-cap-word { display: inline-block; margin-right: 10px; opacity: 0.85; }
.mv-cap-word.is-active { color: #facc15; opacity: 1; transform: scale(1.06); }
.mv-cta-pill { display: inline-block; align-self: flex-start; background: rgba(255,255,255,0.95); color: #0f172a; border-radius: 999px; padding: 11px 22px; font-size: 24px; font-weight: 700; }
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


def build_ffmpeg_mux_cmd(
    video_in: Path | str,
    audio_in: Path,
    mp4_out: Path,
    *,
    duration_sec: float,
    studio_bed: bool = True,
    input_framerate: float | None = None,
) -> list[str]:
    """Build deterministic ffmpeg H.264/AAC + EBU R128 loudnorm mux command."""
    dur = max(1.0, float(duration_sec))
    cmd = ["ffmpeg", "-y"]
    if input_framerate and input_framerate > 0:
        cmd.extend(["-framerate", f"{input_framerate:.3f}"])
    cmd.extend(["-i", str(video_in), "-i", str(audio_in)])
    if studio_bed:
        cmd.extend(["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "sine=frequency=110:sample_rate=44100"])
        af = (
            "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[vo];"
            "[2:a]volume=0.018[bed];"
            "[vo][bed]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        cmd.extend(["-filter_complex", af, "-map", "0:v:0", "-map", "[aout]"])
    else:
        cmd.extend(["-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-map", "0:v:0", "-map", "1:a:0"])
    cmd.extend(
        [
            "-t",
            f"{dur:.2f}",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "30",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(mp4_out),
        ]
    )
    return cmd


def parse_ffprobe_json(raw_json: str, *, size_bytes: int = 0) -> dict[str, Any]:
    data = json.loads(raw_json)
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    vstream = next((s for s in streams if s.get("codec_type") == "video"), {})
    astream = next((s for s in streams if s.get("codec_type") == "audio"), {})
    return {
        "video_codec": vstream.get("codec_name", ""),
        "width": int(vstream.get("width") or 0),
        "height": int(vstream.get("height") or 0),
        "audio_codec": astream.get("codec_name", ""),
        "duration_sec": round(float(fmt.get("duration") or vstream.get("duration") or 0.0), 3),
        "size_bytes": size_bytes,
    }


def probe_video(mp4_path: Path) -> dict[str, Any]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(mp4_path)],
        text=True,
    )
    info = parse_ffprobe_json(out, size_bytes=mp4_path.stat().st_size)
    if info["video_codec"] != "h264" or info["audio_codec"] != "aac":
        raise RuntimeError(f"Unexpected codecs in {mp4_path}: {info}")
    if info["width"] != 1080 or info["height"] != 1920:
        raise RuntimeError(f"Unexpected resolution in {mp4_path}: {info}")
    if info["duration_sec"] <= 0:
        raise RuntimeError(f"Empty duration in {mp4_path}: {info}")
    return info


def render_episode_video(
    ep: EpisodeSpec,
    out_dir: Path,
    *,
    stage_url: str | None = None,
    voice: str = DEFAULT_VOICE,
    rate: str = DEFAULT_RATE,
    duration_override: float | None = None,
    studio_bed: bool = True,
    headless: bool = True,
    chrome_channel: str | None = "chrome",
) -> dict[str, Any]:
    """Synthesize voiceover, record animated Playwright 9:16 video, mux to H.264/AAC MP4, and probe."""
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_mp3 = out_dir / f"{ep.episode_id}.mp3"
    thumb_png = out_dir / f"{ep.episode_id}.png"
    mp4_out = out_dir / f"{ep.episode_id}.mp4"

    timeline = synthesize_voiceover(ep.script_spoken, audio_mp3, voice=voice, rate=rate)
    target_dur = float(duration_override) if duration_override else max(3.5, float(timeline["duration_sec"]) + 0.35)

    webm_dir = Path(tempfile.mkdtemp(prefix="mvf_webm_"))
    recorded_webm: Path | None = None
    try:
        with start_stage_server(ep) as srv:
            target_url = stage_url or srv["url"]
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch(channel=chrome_channel, headless=headless) if chrome_channel else pw.chromium.launch(headless=headless)
                except (OSError, RuntimeError, PlaywrightError):
                    browser = pw.chromium.launch(headless=headless)

                use_frame_capture = False
                context = None
                page = None
                try:
                    context = browser.new_context(
                        viewport={"width": 1080, "height": 1920},
                        record_video_dir=str(webm_dir),
                        record_video_size={"width": 1080, "height": 1920},
                    )
                    page = context.new_page()
                except (OSError, RuntimeError, PlaywrightError) as exc:
                    if "ffmpeg" not in str(exc).lower():
                        raise
                    if context is not None:
                        context.close()
                    use_frame_capture = True
                    context = browser.new_context(viewport={"width": 1080, "height": 1920})
                    page = context.new_page()

                page.goto(target_url, wait_until="domcontentloaded")
                page.add_style_tag(content=STUDIO_CSS)
                hud_html = hud_markup(ep)
                page.evaluate(
                    """(markup) => {
                      const prev = document.getElementById('mv-studio-hud');
                      if (prev) prev.remove();
                      document.body.insertAdjacentHTML('beforeend', markup);
                    }""",
                    hud_html,
                )

                phrases = timeline.get("phrases") or []
                beats = ep.camera_beats or [{"lng": ep.lng, "lat": ep.lat, "zoom": 15.2, "pitch": 45, "bearing": -10}]
                thumb_taken = False
                last_beat_idx = -1
                frames_dir = webm_dir / "frames"
                frame_idx = 0
                if use_frame_capture:
                    frames_dir.mkdir(parents=True, exist_ok=True)
                    step_sec = 0.1
                    steps = max(12, round(target_dur / step_sec))
                    for i in range(steps):
                        elapsed = i * step_sec
                        frac = min(0.999, elapsed / target_dur)
                        beat_idx = min(len(beats) - 1, int(frac * len(beats)))
                        if beat_idx != last_beat_idx:
                            last_beat_idx = beat_idx
                            page.evaluate("(b) => window.__MAP_STUDIO__ && window.__MAP_STUDIO__.setCamera(b)", beats[beat_idx])
                        active_phrase = next(
                            (ph for ph in phrases if float(ph["start"]) <= elapsed <= float(ph["end"]) + 0.15),
                            None,
                        )
                        if active_phrase:
                            words_html = "".join(
                                f'<span class="mv-cap-word{" is-active" if float(w["start"]) <= elapsed <= float(w["end"]) + 0.1 else ""}">{html.escape(str(w["text"]))}</span>'
                                for w in active_phrase.get("words") or []
                            )
                            page.evaluate(
                                "(h) => { const el = document.getElementById('mv-cap-box'); if (el) el.innerHTML = h; }",
                                words_html,
                            )
                        fp = frames_dir / f"frame_{frame_idx:05d}.png"
                        page.screenshot(path=str(fp))
                        frame_idx += 1
                        if not thumb_taken and elapsed >= min(1.0, target_dur * 0.4):
                            shutil.copy2(fp, thumb_png)
                            thumb_taken = True
                    if not thumb_taken and frame_idx > 0:
                        shutil.copy2(frames_dir / "frame_00000.png", thumb_png)
                else:
                    t_start = time.monotonic()
                    while True:
                        elapsed = time.monotonic() - t_start
                        if elapsed >= target_dur:
                            break
                        frac = min(0.999, elapsed / target_dur)
                        beat_idx = min(len(beats) - 1, int(frac * len(beats)))
                        if beat_idx != last_beat_idx:
                            last_beat_idx = beat_idx
                            page.evaluate("(b) => window.__MAP_STUDIO__ && window.__MAP_STUDIO__.setCamera(b)", beats[beat_idx])

                        active_phrase = next(
                            (ph for ph in phrases if float(ph["start"]) <= elapsed <= float(ph["end"]) + 0.15),
                            None,
                        )
                        if active_phrase:
                            words_html = "".join(
                                f'<span class="mv-cap-word{" is-active" if float(w["start"]) <= elapsed <= float(w["end"]) + 0.1 else ""}">{html.escape(str(w["text"]))}</span>'
                                for w in active_phrase.get("words") or []
                            )
                            page.evaluate(
                                "(h) => { const el = document.getElementById('mv-cap-box'); if (el) el.innerHTML = h; }",
                                words_html,
                            )
                        if not thumb_taken and elapsed >= min(1.0, target_dur * 0.4):
                            page.screenshot(path=str(thumb_png))
                            thumb_taken = True
                        time.sleep(0.05)

                    if not thumb_taken:
                        page.screenshot(path=str(thumb_png))

                video_obj = None if use_frame_capture else page.video
                context.close()
                browser.close()
                if video_obj is not None:
                    recorded_webm = Path(video_obj.path())

        if use_frame_capture:
            fps = max(1.0, frame_idx / target_dur)
            cmd = build_ffmpeg_mux_cmd(
                str(webm_dir / "frames" / "frame_%05d.png"),
                audio_mp3,
                mp4_out,
                duration_sec=target_dur,
                studio_bed=studio_bed,
                input_framerate=fps,
            )
        else:
            if recorded_webm is None or not recorded_webm.exists():
                webms = sorted(webm_dir.glob("*.webm"))
                if not webms:
                    raise RuntimeError("Playwright failed to produce recorded WebM file")
                recorded_webm = webms[0]
            cmd = build_ffmpeg_mux_cmd(recorded_webm, audio_mp3, mp4_out, duration_sec=target_dur, studio_bed=studio_bed)
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=True)
        probe = probe_video(mp4_out)
        return {
            "episode": ep.to_dict(),
            "mp4_path": str(mp4_out),
            "thumb_path": str(thumb_png),
            "audio_path": str(audio_mp3),
            "duration_sec": probe["duration_sec"],
            "probe": probe,
            "voice_engine": timeline["engine"],
        }
    finally:
        shutil.rmtree(webm_dir, ignore_errors=True)
