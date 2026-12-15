"""Automated target picker, script builder, copy safety linter, and zero-repeat SQLite ledger."""

from __future__ import annotations

import datetime as dt
import re
import sqlite3
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

BANNED_TERMS_RE = re.compile(
    r"\b(fraud|fraudulent|scam|scammer|criminal|crime|illegal|illegally|steal|stealing|stole|"
    r"cheat|cheating|crook|slumlord|guilty|lawbreaker)\b",
    re.IGNORECASE,
)
PII_UNIT_RE = re.compile(r"\b(apt|apartment|unit|suite|#)\s*[0-9]+[a-zA-Z]?\b", re.IGNORECASE)

ABBREV_SPOKEN = [
    (re.compile(r"\bST\b"), "Street"),
    (re.compile(r"\bAVE\b"), "Avenue"),
    (re.compile(r"\bBLVD\b"), "Boulevard"),
    (re.compile(r"\bRD\b"), "Road"),
    (re.compile(r"\bPL\b"), "Place"),
    (re.compile(r"\bDR\b"), "Drive"),
    (re.compile(r"\bPKWY\b"), "Parkway"),
    (re.compile(r"\bCT\b"), "Court"),
    (re.compile(r"\bLN\b"), "Lane"),
    (re.compile(r"\bFT\b"), "Fort"),
    (re.compile(r"\bMT\b"), "Mount"),
    (re.compile(r"\bW\b"), "West"),
    (re.compile(r"\bE\b"), "East"),
    (re.compile(r"\bN\b"), "North"),
    (re.compile(r"\bS\b"), "South"),
]


@dataclass
class EpisodeSpec:
    episode_id: str
    fmt: str
    region_slug: str
    region_name: str
    feature_id: str
    title: str
    subtitle: str
    badge: str
    accent: str
    lng: float
    lat: float
    camera_beats: list[dict[str, Any]]
    kpis: list[dict[str, str]]
    sparkline: list[dict[str, Any]] = field(default_factory=list)
    receipt_line: str = ""
    script_spoken: str = ""
    script_display: str = ""
    post_caption: str = ""
    pinned_comment: str = ""
    hashtags: list[str] = field(default_factory=list)
    deep_link: str = ""
    public_origin: str = "https://atlas.example.com"
    brand_name: str = "Civic Atlas"
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def slugify_safe(text: str) -> str:
    norm = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", norm.lower()).strip("_")[:48] or "item"


def title_case_address(addr: str) -> str:
    raw = re.sub(r"\s+", " ", str(addr or "").strip())
    if not raw:
        return ""
    words = raw.title().split(" ")
    fixed = []
    for w in words:
        if re.match(r"^[0-9]+(St|Nd|Rd|Th)$", w):
            fixed.append(w.lower())
        elif w.upper() in {"LLC", "LP", "INC", "NY", "NYC", "US", "DC", "NJ", "CA", "UK", "EU"}:
            fixed.append(w.upper())
        else:
            fixed.append(w)
    return " ".join(fixed)


def spoken_address(addr: str) -> str:
    s = re.sub(r"\s+", " ", str(addr or "").strip().upper())
    for pat, repl in ABBREV_SPOKEN:
        s = pat.sub(repl, s)
    return title_case_address(s)


def lint_episode_copy(ep: EpisodeSpec) -> list[str]:
    errors: list[str] = []
    for fname, txt in [
        ("title", ep.title),
        ("subtitle", ep.subtitle),
        ("badge", ep.badge),
        ("receipt_line", ep.receipt_line),
        ("script_spoken", ep.script_spoken),
        ("script_display", ep.script_display),
        ("post_caption", ep.post_caption),
        ("pinned_comment", ep.pinned_comment),
    ]:
        if not txt:
            continue
        m = BANNED_TERMS_RE.search(txt)
        if m:
            errors.append(f"{fname} contains banned term '{m.group(0)}'")
        p = PII_UNIT_RE.search(txt)
        if p:
            errors.append(f"{fname} contains unit-level PII '{p.group(0)}'")
    word_count = len(ep.script_spoken.split())
    if word_count < 35 or word_count > 125:
        errors.append(f"script_spoken word count {word_count} outside 35-125 target range")
    if not (-180 <= ep.lng <= 180 and -90 <= ep.lat <= 90) or (ep.lng == 0 and ep.lat == 0):
        errors.append(f"invalid coordinates ({ep.lng}, {ep.lat})")
    return errors


class VideoLedger:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS episodes (
                episode_id TEXT PRIMARY KEY,
                fmt TEXT NOT NULL,
                region_slug TEXT NOT NULL,
                feature_id TEXT NOT NULL,
                title TEXT NOT NULL,
                script_spoken TEXT NOT NULL,
                post_caption TEXT NOT NULL,
                deep_link TEXT NOT NULL,
                video_path TEXT,
                thumb_path TEXT,
                status TEXT NOT NULL DEFAULT 'rendered',
                created_at_utc TEXT NOT NULL,
                UNIQUE(fmt, region_slug, feature_id)
            )
            """
        )
        self.conn.commit()

    def seen_keys(self) -> set[tuple[str, str, str]]:
        rows = self.conn.execute("SELECT fmt, region_slug, feature_id FROM episodes").fetchall()
        return {(r[0], r[1], r[2]) for r in rows}

    def record(self, ep: EpisodeSpec, video_path: str, thumb_path: str, status: str = "rendered") -> None:
        now = dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        self.conn.execute(
            """
            INSERT OR REPLACE INTO episodes
            (episode_id, fmt, region_slug, feature_id, title, script_spoken, post_caption,
             deep_link, video_path, thumb_path, status, created_at_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ep.episode_id, ep.fmt, ep.region_slug, ep.feature_id, ep.title,
                ep.script_spoken, ep.post_caption, ep.deep_link, video_path, thumb_path, status, now,
            ),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def _deep_link(origin: str, region: str, feature_id: str) -> str:
    clean = origin.rstrip("/")
    return f"{clean}/?region={region}&id={feature_id}"


def build_episodes_from_catalog(
    catalog: dict[str, Any],
    *,
    formats: list[str] | None = None,
    ledger: VideoLedger | None = None,
    limit: int = 4,
) -> list[EpisodeSpec]:
    origin = str(catalog.get("public_origin") or "https://atlas.example.com").rstrip("/")
    brand = str(catalog.get("brand_name") or "Civic Atlas")
    seen = ledger.seen_keys() if ledger is not None else set()
    wanted_formats = set(formats or [])
    out: list[EpisodeSpec] = []

    for rec in catalog.get("records") or []:
        fmt = str(rec.get("fmt") or "metric_drop")
        if wanted_formats and fmt not in wanted_formats:
            continue
        rslug = str(rec.get("region_slug") or "region")
        fid = str(rec.get("feature_id") or "")
        if not fid or (fmt, rslug, fid) in seen:
            continue
        disp_addr = title_case_address(str(rec.get("address") or fid))
        sp_addr = spoken_address(str(rec.get("address") or fid))
        base_v = int(rec.get("baseline_value") or 0)
        cur_v = int(rec.get("current_value") or 0)
        delta = base_v - cur_v
        yr = int(rec.get("year_built") or 0)
        units = int(rec.get("total_units") or 0)
        lng = float(rec.get("lng") or 0.0)
        lat = float(rec.get("lat") or 0.0)
        locality = str(rec.get("locality") or rec.get("region_name") or rslug)
        rc = str(rec.get("region_code") or "")
        pcode = str(rec.get("postal_code") or "")
        deep = _deep_link(origin, rslug, fid)
        script = (
            f"Public records show a {delta:,} point drop for {sp_addr} in {locality}. "
            f"Built in {yr} with {units:,} total units recorded in municipal filings, the published baseline stood at {base_v:,}. "
            f"In the latest verified dataset update, that tracked count moved down to {cur_v:,}. "
            f"Public filings include lawful exemptions as well as administrative updates, so residents often check official records to confirm current status. "
            f"Share this clip with someone tracking records near {sp_addr} so they can inspect the full timeline on {brand}."
        )
        ep = EpisodeSpec(
            episode_id=f"{fmt}_{rslug}_{slugify_safe(disp_addr)}_{slugify_safe(fid)}",
            fmt=fmt,
            region_slug=rslug,
            region_name=str(rec.get("region_name") or rslug),
            feature_id=fid,
            title=disp_addr,
            subtitle=f"{locality}, {rc} {pcode} | Built {yr} | {units:,} Units",
            badge=f"{rslug.upper()} PUBLIC FILING",
            accent="crimson" if fmt == "metric_drop" else "cobalt",
            lng=lng,
            lat=lat,
            camera_beats=[
                {"t": 0.0, "action": "init", "center": [lng, lat], "zoom": 11.4, "pitch": 0},
                {"t": 1.2, "action": "flyTo", "center": [lng, lat], "zoom": 16.2, "pitch": 32, "duration": 3600},
                {"t": 6.0, "action": "reveal_card"},
            ],
            kpis=[
                {"label": "BASELINE", "value": f"{base_v:,}", "tone": "neutral"},
                {"label": "CURRENT", "value": f"{cur_v:,}", "tone": "crimson" if cur_v < base_v else "emerald"},
                {"label": "NET CHANGE", "value": f"{-delta:+,}", "tone": "crimson" if delta > 0 else "neutral"},
            ],
            sparkline=list(rec.get("sparkline") or []),
            receipt_line=str(rec.get("source_note") or "Public records dataset"),
            script_spoken=script,
            script_display=script,
            post_caption=f"{base_v:,} -> {cur_v:,} verified change for {disp_addr} ({locality}). Inspect the full ledger at {origin}.",
            pinned_comment=f"Inspect {disp_addr} directly on the public map: {deep}",
            hashtags=["#publicdata", "#civictech", f"#{slugify_safe(rslug)}"],
            deep_link=deep,
            public_origin=origin,
            brand_name=brand,
        )
        if not lint_episode_copy(ep):
            out.append(ep)
            seen.add((fmt, rslug, fid))
            if len(out) >= limit:
                break
    return out
