"""IBD "Stock Market Today" ingestion (the same daily show IBD posts on YouTube).

Uses the public podcast RSS feed (Simplecast). From each episode title we pull
the "In Focus" names and resolve them to tickers via SEC's company list, so the
engine can cross-check every stock IBD features against the strict rules.

Optional: ``transcribe()`` turns an episode's audio into text with
faster-whisper (``pip install faster-whisper``; needs ffmpeg). Transcripts are
IBD's copyrighted content, so they are written under ``data/`` (gitignored) for
the operator's/agent's own use and are never committed.
"""

from __future__ import annotations

import html
import re
import subprocess
from dataclasses import dataclass, field
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

FEED_URL = "https://feeds.simplecast.com/QeVni9a0"  # Stock Market Today With IBD (daily)
WEEKLY_URL = "https://feeds.simplecast.com/WvMU0sL6"  # Investing With IBD (weekly)
_UA = "quant-stack-canslim/0.1 (podcast client)"
_STOP = {"inc", "corp", "corporation", "co", "ltd", "holdings", "plc", "the", "group", "company", "sa", "nv", "class", "a"}


@dataclass
class Episode:
    published: datetime
    title: str
    audio_url: str
    focus_names: list[str] = field(default_factory=list)
    tickers: dict[str, str] = field(default_factory=dict)  # name -> ticker

    @property
    def day(self) -> date:
        # the show follows the New York close; a late upload is already tomorrow in UTC
        return self.published.astimezone(ZoneInfo("America/New_York")).date()


def _norm(s: str) -> list[str]:
    s = s.lower().replace("&", " and ").replace(".", "")
    return [w for w in re.split(r"[^a-z0-9]+", s) if w]


def focus_names(title: str) -> list[str]:
    """'Market X; Viking, e.l.f. Beauty, Amphenol In Focus' -> ['Viking', 'e.l.f. Beauty', 'Amphenol']."""
    m = re.search(r"[;:]\s*([^;:]+?)\s+In Focus", title, re.IGNORECASE)
    if not m:
        return []
    return [p.strip() for p in m.group(1).split(",") if p.strip()]


def resolve(name: str, sec_titles: dict[str, str]) -> str | None:
    """Resolve a spoken company name or ticker to a ticker using SEC titles."""
    if name.isupper() and name.replace(".", "").isalpha() and name in sec_titles.values():
        return name
    want = [w for w in _norm(name) if w not in _STOP]
    if not want:
        return None
    # sec_titles preserves SEC's file order, which is by market cap (largest
    # first): the first prefix match is the most likely company IBD discussed.
    for title, tic in sec_titles.items():
        words = [w for w in _norm(title) if w not in _STOP]
        if words[: len(want)] == want:
            return tic
    return None


def fetch_episodes(n: int = 5, sec_titles: dict[str, str] | None = None, url: str | None = None) -> list[Episode]:
    xml = httpx.get(url or FEED_URL, headers={"User-Agent": _UA}, timeout=30, follow_redirects=True).text
    out: list[Episode] = []
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S)[:n]:
        t = re.search(r"<title>(.*?)</title>", item, re.S)
        d = re.search(r"<pubDate>(.*?)</pubDate>", item)
        a = re.search(r'<enclosure[^>]*url="([^"]+)"', item)
        if not (t and d and a):
            continue
        title = html.unescape(t.group(1).replace("<![CDATA[", "").replace("]]>", "")).strip()
        ep = Episode(parsedate_to_datetime(d.group(1)), title, html.unescape(a.group(1)).split("?")[0])
        ep.focus_names = focus_names(title)
        if sec_titles:
            for nm in ep.focus_names:
                tic = resolve(nm, sec_titles)
                if tic:
                    ep.tickers[nm] = tic
        out.append(ep)
    return out


def transcribe(ep: Episode, out_dir: Path, model: str = "base.en") -> Path:
    """Download + transcribe one episode (requires faster-whisper and ffmpeg)."""
    import numpy as np  # noqa: PLC0415
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]  # noqa: PLC0415

    out_dir.mkdir(parents=True, exist_ok=True)
    txt = out_dir / f"{ep.day.isoformat()}.txt"
    if txt.exists() and txt.stat().st_size > 1000:
        return txt
    mp3 = out_dir / f"{ep.day.isoformat()}.mp3"
    with httpx.stream("GET", ep.audio_url, headers={"User-Agent": _UA}, timeout=120, follow_redirects=True) as r:
        r.raise_for_status()
        with mp3.open("wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    raw = subprocess.run(  # noqa: S603
        ["ffmpeg", "-v", "error", "-i", str(mp3), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],  # noqa: S607
        capture_output=True, check=True,
    ).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    segs, _ = WhisperModel(model, device="cpu", compute_type="int8").transcribe(audio, beam_size=1, vad_filter=True)
    with txt.open("w") as f:
        f.write(f"# {ep.title}\n# published {ep.published.isoformat()}\n")
        for s in segs:
            f.write(f"[{int(s.start // 60):02d}:{int(s.start % 60):02d}] {s.text.strip()}\n")
    mp3.unlink(missing_ok=True)
    return txt
