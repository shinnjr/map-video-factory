"""Neural voiceover synthesis with millisecond word-boundary grouping and macOS say fallback."""

from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Any

DEFAULT_VOICE = "en-US-AndrewMultilingualNeural"
DEFAULT_RATE = "+12%"


def _probe_duration(audio_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path),
        ],
        text=True,
    ).strip()
    return float(out)


async def _run_edge_tts(text: str, out_mp3: Path, voice: str, rate: str) -> list[dict[str, Any]]:
    import edge_tts

    comm = edge_tts.Communicate(text, voice=voice, rate=rate, boundary="WordBoundary")
    words: list[dict[str, Any]] = []
    with out_mp3.open("wb") as fh:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                fh.write(chunk["data"])
            elif ctype == "WordBoundary":
                start = round(float(chunk["offset"]) / 1e7, 3)
                dur = round(float(chunk["duration"]) / 1e7, 3)
                words.append({"text": str(chunk["text"]), "start": start, "end": round(start + dur, 3)})
    return words


def _run_macos_say_fallback(text: str, out_mp3: Path) -> list[dict[str, Any]]:
    tmp_aiff = out_mp3.with_suffix(".aiff")
    subprocess.run(["say", "-v", "Samantha", "-r", "195", "-o", str(tmp_aiff), text], check=True)
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(tmp_aiff), "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    tmp_aiff.unlink(missing_ok=True)
    dur = _probe_duration(out_mp3)
    tokens = re.findall(r"\S+", text)
    weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", tok))) for tok in tokens]
    total_w = max(1, sum(weights))
    words: list[dict[str, Any]] = []
    cursor = 0.08
    usable = max(0.5, dur - 0.16)
    for tok, w in zip(tokens, weights):
        span = usable * (w / total_w)
        words.append({"text": tok, "start": round(cursor, 3), "end": round(cursor + span, 3)})
        cursor += span
    return words


def group_caption_phrases(words: list[dict[str, Any]], max_words: int = 4, max_chars: int = 24) -> list[dict[str, Any]]:
    """Group word boundaries into compact 3-4 word kinetic TikTok/Reels caption phrases."""
    phrases: list[dict[str, Any]] = []
    buf: list[dict[str, Any]] = []

    def flush() -> None:
        nonlocal buf
        if not buf:
            return
        phrases.append(
            {
                "start": buf[0]["start"],
                "end": buf[-1]["end"],
                "words": buf,
                "text": " ".join(w["text"] for w in buf),
            }
        )
        buf = []

    for w in words:
        cand_chars = sum(len(x["text"]) for x in buf) + len(buf) + len(w["text"])
        gap_sec = (w["start"] - buf[-1]["end"]) if buf else 0.0
        if buf and (len(buf) >= max_words or cand_chars > max_chars or gap_sec >= 0.25):
            flush()
        buf.append(w)
        if re.search(r"[.!?]$", w["text"]):
            flush()
    flush()
    return phrases


def synthesize_voiceover(text: str, out_mp3: Path, voice: str = DEFAULT_VOICE, rate: str = DEFAULT_RATE) -> dict[str, Any]:
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    engine = "edge-tts"
    try:
        words = asyncio.run(_run_edge_tts(text, out_mp3, voice=voice, rate=rate))
        if not words or out_mp3.stat().st_size < 4096:
            raise RuntimeError("Empty edge-tts output")
    except (OSError, RuntimeError, ValueError, ImportError, TimeoutError):
        engine = "macos-say"
        words = _run_macos_say_fallback(text, out_mp3)

    duration = _probe_duration(out_mp3)
    phrases = group_caption_phrases(words)
    timeline = {
        "engine": engine,
        "voice": voice if engine == "edge-tts" else "Samantha",
        "duration_sec": round(duration, 3),
        "word_count": len(words),
        "words": words,
        "phrases": phrases,
    }
    out_mp3.with_suffix(".timeline.json").write_text(json.dumps(timeline, indent=2, ensure_ascii=False), encoding="utf-8")
    return timeline
