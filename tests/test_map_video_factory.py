import csv
import json
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from map_video_factory import (
    VideoLedger,
    build_episodes_from_catalog,
    build_ffmpeg_mux_cmd,
    build_sparkline_svg,
    group_caption_phrases,
    hud_markup,
    lint_episode_copy,
    parse_ffprobe_json,
    slugify_safe,
    spoken_address,
    start_stage_server,
    write_review_artifacts,
)


class MapVideoFactoryTests(unittest.TestCase):
    def test_catalog_selection_zero_repeat_ledger_and_cli(self) -> None:
        catalog = json.loads((ROOT / "examples" / "targets.example.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            db = Path(td) / "ledger.sqlite"
            ledger = VideoLedger(db)
            try:
                eps1 = build_episodes_from_catalog(catalog, ledger=ledger, limit=1)
                self.assertEqual(len(eps1), 1)
                self.assertEqual(lint_episode_copy(eps1[0]), [])
                ledger.record(eps1[0], "/tmp/a.mp4", "/tmp/a.png")

                eps2 = build_episodes_from_catalog(catalog, ledger=ledger, limit=5)
                self.assertEqual(len(eps2), 1)
                self.assertNotEqual(eps1[0].feature_id, eps2[0].feature_id)
                ledger.record(eps2[0], "/tmp/b.mp4", "/tmp/b.png")

                eps3 = build_episodes_from_catalog(catalog, ledger=ledger, limit=5)
                self.assertEqual(eps3, [])
            finally:
                ledger.close()

        cli = subprocess.run(
            [sys.executable, "-m", "map_video_factory.cli", "--targets", str(ROOT / "examples" / "targets.example.json"), "--dry-run", "--count", "2"],
            cwd=ROOT,
            env=dict(__import__("os").environ, PYTHONPATH=str(ROOT / "src")),
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(cli.returncode, 0, cli.stderr)
        data = json.loads(cli.stdout)
        self.assertEqual(len(data), 2)

    def test_linter_blocks_libel_pii_and_bad_coords(self) -> None:
        catalog = json.loads((ROOT / "examples" / "targets.example.json").read_text(encoding="utf-8"))
        ep = build_episodes_from_catalog(catalog, limit=1)[0]
        self.assertEqual(lint_episode_copy(ep), [])

        orig = ep.script_spoken
        ep.script_spoken = orig + " Alleged fraud occurred."
        self.assertTrue(any("fraud" in e for e in lint_episode_copy(ep)))

        ep.script_spoken = orig + " Inspect Apt 4B."
        self.assertTrue(any("pii" in e.lower() for e in lint_episode_copy(ep)))

        ep.script_spoken = orig
        ep.lng, ep.lat = 0.0, 0.0
        self.assertTrue(any("coordinates" in e.lower() for e in lint_episode_copy(ep)))

    def test_stage_server_ffmpeg_builder_probe_and_review_board(self) -> None:
        catalog = json.loads((ROOT / "examples" / "targets.example.json").read_text(encoding="utf-8"))
        ep = build_episodes_from_catalog(catalog, limit=1)[0]

        with start_stage_server(ep) as srv:
            with urllib.request.urlopen(srv["url"], timeout=3) as resp:
                html_doc = resp.read().decode("utf-8")
            self.assertIn("__MAP_STUDIO__", html_doc)
            self.assertIn("map-canvas", html_doc)
            self.assertIn("Array.isArray(cam.center)", html_doc)
            self.assertIn("(state.lat - SPEC.lat)", html_doc)

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            fake_mp4 = out_dir / f"{ep.episode_id}.mp4"
            fake_png = out_dir / f"{ep.episode_id}.png"
            fake_mp4.write_bytes(b"mp4")
            fake_png.write_bytes(b"png")
            from unittest import mock

            with mock.patch(
                "map_video_factory.cli.render_episode_video",
                return_value={
                    "episode": ep.to_dict(),
                    "mp4_path": str(fake_mp4),
                    "thumb_path": str(fake_png),
                    "probe": {"video_codec": "h264", "width": 1080, "height": 1920, "audio_codec": "aac", "duration_sec": 3.0},
                },
            ):
                from map_video_factory.cli import main as cli_main

                rc = cli_main(["--targets", str(ROOT / "examples" / "targets.example.json"), "--render", "--count", "1", "--out-dir", str(out_dir), "--ledger", str(out_dir / "l.sqlite")])
                self.assertEqual(rc, 0)
                self.assertTrue((out_dir / "review.html").exists())
                self.assertTrue((out_dir / "posting_queue.csv").exists())

        cmd = build_ffmpeg_mux_cmd(Path("in.webm"), Path("vo.mp3"), Path("out.mp4"), duration_sec=6.5, studio_bed=True)
        self.assertIn("libx264", cmd)
        self.assertIn("yuv420p", cmd)
        self.assertIn("+faststart", cmd)
        self.assertTrue(any("loudnorm=I=-14" in c for c in cmd))

        probe = parse_ffprobe_json(
            json.dumps(
                {
                    "format": {"duration": "6.42"},
                    "streams": [
                        {"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920},
                        {"codec_type": "audio", "codec_name": "aac"},
                    ],
                }
            ),
            size_bytes=524288,
        )
        self.assertEqual(probe["width"], 1080)
        self.assertEqual(probe["height"], 1920)
        self.assertEqual(probe["video_codec"], "h264")
        self.assertEqual(probe["audio_codec"], "aac")

        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            artifacts = write_review_artifacts(
                [{"episode": ep.to_dict(), "mp4_path": str(out_dir / f"{ep.episode_id}.mp4"), "thumb_path": str(out_dir / f"{ep.episode_id}.png"), "probe": probe}],
                out_dir,
            )
            self.assertTrue(Path(artifacts["review_html"]).exists())
            self.assertIn("Review Board", Path(artifacts["review_html"]).read_text(encoding="utf-8"))
            with Path(artifacts["posting_queue_csv"]).open("r", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["episode_id"], ep.episode_id)

    def test_spoken_address_captions_and_hud_markup(self) -> None:
        self.assertEqual(spoken_address("620 FT WASHINGTON AVE"), "620 Fort Washington Avenue")
        self.assertEqual(slugify_safe("Odéon, Paris"), "odeon_paris")
        words = [
            {"text": "82", "start": 0.0, "end": 0.3},
            {"text": "units", "start": 0.32, "end": 0.7},
            {"text": "dropped.", "start": 0.72, "end": 1.1},
            {"text": "Check", "start": 1.2, "end": 1.4},
            {"text": "filings", "start": 1.42, "end": 1.8},
        ]
        phrases = group_caption_phrases(words)
        self.assertEqual([p["text"] for p in phrases], ["82 units dropped.", "Check filings"])

        catalog = json.loads((ROOT / "examples" / "targets.example.json").read_text(encoding="utf-8"))
        ep = build_episodes_from_catalog(catalog, limit=1)[0]
        svg = build_sparkline_svg(ep.sparkline)
        self.assertIn("<svg", svg)
        markup = hud_markup(ep)
        self.assertIn("mv-studio-hud", markup)

    def test_hygiene_no_secrets_private_domains_or_dashes(self) -> None:
        banned = [
            "kopek" + "tides",
            "altdata" + "feeds",
            "shinns" + "list",
            "shinn" + "gov",
            "livepolitical" + "data",
            "shinn" + "company",
            "l5o." + "io",
            "rentcap" + "atlas",
        ]
        home_pat = re.compile(r"\x2fUsers\x2f")
        ts_pat = re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+\b")
        mit_pat = re.compile(r"\b" + "MI" + r"T\b")
        for p in ROOT.rglob("*"):
            if not p.is_file() or any(part in {".git", "__pycache__", ".venv", "venv", ".pytest_cache"} or part.endswith(".egg-info") for part in p.parts):
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")
            self.assertNotIn("\u2014", txt, f"em-dash in {p}")
            self.assertNotIn("\u2013", txt, f"en-dash in {p}")
            self.assertIsNone(home_pat.search(txt), f"home path in {p}")
            self.assertIsNone(ts_pat.search(txt), f"tailscale IP in {p}")
            self.assertIsNone(mit_pat.search(txt), f"unexpected license term in {p}")
            low = txt.lower()
            for dom in banned:
                self.assertNotIn(dom, low, f"private domain in {p}")


if __name__ == "__main__":
    unittest.main()
