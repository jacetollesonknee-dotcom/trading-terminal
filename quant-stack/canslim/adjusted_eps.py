"""Adjusted (non-GAAP) EPS straight from companies' own earnings releases.

Every U.S. earnings release is filed with the SEC as Exhibit 99.1 to an 8-K
(Item 2.02); foreign issuers file it on a 6-K. That press release states the
company's adjusted / non-GAAP diluted EPS, the figure IBD-style screens use.
Free, official, no key.

Method (per company, per release):
1. find the release document in the filing index (EX-99.1, else EX-99);
2. extract the current-quarter adjusted EPS with a few phrasing patterns
   ("Adjusted Diluted EPS of $0.80", "Earnings per share - Non-GAAP 7.48 7.02",
   "GAAP and non-GAAP earnings per diluted share were $2.70 and $2.68");
3. YoY growth, in order of preference: the % the release itself states next to
   the figure ("up 74%"); else the year-ago value printed beside it, confirmed
   against the release four quarters back (split-adjusted if needed); else the
   release four quarters back.

Parsed values are cached permanently in ``canslim/meta/adj_eps.json``
(historical releases never change), so cloud runs re-read only new filings.
Heuristic text parsing: anything not matched is reported as "not found", never guessed.
A release SEC would not hand over (rate limit, network error, filing budget used up) is a different
thing from one without an adjusted figure: it is marked ``unread`` and never cached.
"""

from __future__ import annotations

import html
import json
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from canslim import sec

_UA = "quant-stack-canslim research bot (contact: operator@example.invalid)"
CACHE_FILE = Path(__file__).with_name("meta") / "adj_eps.json"
_NUM = r"\(?\$?\s?-?\d{1,3}(?:,\d{3})*\.\d{2,3}\)?"
_EPSWORD = r"(?:earnings|net income|income|eps)(?:\s+per\s+(?:diluted\s+)?(?:common\s+)?share)?"
_ADJ = r"(?:adjusted|non-gaap|non‑gaap)"
_ATTR = r"(?:\s+attributable to [^$]{0,70}?)?"
_DIL = r"(?:\s*(?:\(\d\)\s*)*[-–—,]\s*diluted,?)?(?:\s*\(\d\))*"
_LABEL = (
    _ADJ + r"\s+(?:diluted\s+)?(?:net\s+)?(?:eps|(?:earnings|net income|income)" + _ATTR +
    r"\s+per\s+(?:diluted\s+)?(?:common\s+)?share" + _ATTR + ")" + _DIL +
    r"|(?:diluted\s+)?(?:earnings|eps|net income)\s+per\s+(?:diluted\s+)?share\s*[–—-]\s*" + _ADJ +
    r"|(?:earnings|net income)\s+per\s+(?:diluted\s+)?share\s+\(?" + _ADJ + r"\)?"
)
# A2: "Non-GAAP net income / earnings per share $ 3,471 $ 2.09 $ 2,760 $ 1.66 ..." (income, EPS pairs)
_PAIRS = re.compile(_ADJ + r"\s+net income\s*/\s*(?:diluted\s+)?earnings per (?:diluted\s+)?share((?:\s*\$?\s*\(?-?[\d,]+(?:\.\d+)?\)?){2,8})", re.I)
# A: "GAAP and non-GAAP earnings per diluted share were $2.70 and $2.68"
_BOTH = re.compile(r"gaap and " + _ADJ + r"\s+(?:diluted\s+)?" + _EPSWORD +
                   r"\s+(?:were|was|of)\s+(" + _NUM + r")\s+and\s+(" + _NUM + r")", re.I)
# B: label then number(s): "Adjusted Diluted EPS of $0.80", table rows "... $ 1.21 $ 0.68 $ 2.96 $ 1.57"
_LAB_NUM = re.compile(r"(" + _LABEL + r")\s*(?:\([^)]{0,200}\)\s*)?(?:,?\s*(?:was|were|of|totaled|came in at|:))?\s*(" + _NUM + r")"
                      r"((?:\s*(?:\(\d\)\s*)?" + _NUM + r"(?![\d-])){0,3})", re.I)
# C: "EPS increased 7% to $7.48 on a non-GAAP basis"
_ON_BASIS = re.compile(r"(?:eps|earnings per share|per share)[^.$]{0,60}?(?:(\d{1,4}(?:\.\d)?)\s?%\s+to\s+)?(" + _NUM +
                       r")\s+(?:on\s+an?\s+)?" + _ADJ + r"\s+basis", re.I)
# D: "adjusted net earnings ... of $1.11 billion, or $4.84 per diluted share"
_OR_PER = re.compile(_ADJ + r"(?:[^.]|\.\d){0,120}?,?\s+or\s+(" + _NUM + r")\s+per\s+(?:diluted\s+)?share", re.I)
_PCT = re.compile(r"^[^.]{0,40}?\b(up|down|increase[sd]?|decrease[sd]?|grew|rose|fell)\b[^.%]{0,20}?(\d{1,4}(?:\.\d)?)\s?%", re.I)
_BAD_GAP = re.compile(r"includ|charge|benefit|impact|guidance|outlook|expect|range|fiscal year ending|full[- ]year|"
                      r"nine months|six months|twelve months|year[- ]to[- ]date", re.I)


def _val(tok: str) -> float:
    neg = tok.strip().startswith("(") and tok.strip().endswith(")")
    v = float(re.sub(r"[^\d.\-]", "", tok))
    return -abs(v) if neg else v


@dataclass
class ReleaseEPS:
    filed: str
    eps: float | None
    stated_yoy: float | None
    peers: list[float]          # other numbers printed beside it (e.g. year-ago column)
    snippet: str
    unread: str = ""            # why the release could not be read ("" = it was)


def _pct_after(t: str, end: int) -> float | None:
    p = _PCT.search(t[end: end + 120])
    if not p:
        return None
    return float(p.group(2)) * (-1 if p.group(1).lower().startswith(("down", "decreas", "fell")) else 1)


def _ok(t: str, start: int, end: int) -> bool:
    after = t[end: end + 14].lower()
    if re.match(r"\s*(?:-|–|to\s+\$?\d)", after) or re.match(r"\s*(?:billion|million|thousand)", after):
        return False  # a range (guidance) or a dollar amount, not EPS
    before = t[max(0, start - 160): start].lower()
    return not re.search(r"guidance|outlook|expects?|forecast|range of|is expected|fiscal (?:year )?20\d\d (?:outlook|guidance)", before[-90:])


def parse_release(text: str) -> tuple[float | None, float | None, list[float], str]:
    """Current-quarter adjusted EPS, stated YoY %, adjacent numbers, snippet (earliest valid mention)."""
    t = re.sub(r"\s+", " ", text)
    cands: list[tuple[int, float, float | None, list[float], str]] = []
    for m in _BOTH.finditer(t):
        if _ok(t, m.start(2), m.end(2)):
            cands.append((m.start(), _val(m.group(2)), _pct_after(t, m.end()), [], t[m.start(): m.end() + 80]))
    for m in _PAIRS.finditer(t):
        decs = [_val(x) for x in re.findall(_NUM, m.group(1))]
        if decs:
            cands.append((m.start(), decs[0], _pct_after(t, m.end()), decs[1:], t[m.start(): m.end() + 40]))
    for m in _LAB_NUM.finditer(t):
        gap = t[m.end(1): m.start(2)]
        if _BAD_GAP.search(gap) or not _ok(t, m.start(1), m.end(2)):
            continue
        peers = [_val(x) for x in re.findall(_NUM, m.group(3) or "")]
        cands.append((m.start(), _val(m.group(2)), _pct_after(t, m.end(2)), peers, t[m.start(): m.end() + 80]))
    for m in _ON_BASIS.finditer(t):
        if _ok(t, m.start(2), m.end(2)):
            yoy = float(m.group(1)) if m.group(1) else None
            if yoy is not None and re.search(r"decreas|declin|fell|down", t[max(0, m.start() - 10): m.start(2)], re.I):
                yoy = -yoy
            cands.append((m.start(), _val(m.group(2)), yoy, [], t[m.start(): m.end() + 60]))
    for m in _OR_PER.finditer(t):
        if not _BAD_GAP.search(t[m.start(): m.start(1)]):
            cands.append((m.start(), _val(m.group(1)), None, [], t[m.start(): m.end() + 60]))
    cands = [c for c in cands if abs(c[1]) < 500]
    if not cands:
        return None, None, [], ""
    _pos, eps, yoy, peers, snip = min(cands, key=lambda c: c[0])
    if yoy is None:  # borrow a stated % or a comparison column from a later mention of the same figure
        for c in sorted(cands):
            if abs(c[1] - eps) < 0.005 and c[2] is not None:
                yoy = c[2]
                break
    if not peers:
        for c in sorted(cands):
            if abs(c[1] - eps) < 0.005 and c[3]:
                peers = c[3]
                break
    return eps, yoy, peers, snip


class AdjustedEPS:
    def __init__(self, max_fetch: int = 300) -> None:
        self.http = httpx.Client(headers={"User-Agent": _UA}, timeout=30, follow_redirects=True)
        self.cache: dict[str, dict[str, Any]] = json.loads(CACHE_FILE.read_text()) if CACHE_FILE.exists() else {}
        self.budget = max_fetch
        self.dirty = False
        self._save_lock, self._saved_at = threading.Lock(), time.monotonic()

    def close(self) -> None:
        self.save()
        self.http.close()

    def save(self, every_s: float = 0.0) -> None:
        """Keep what was read so far, at most once per ``every_s``: a scan that is cut off does not start over."""
        with self._save_lock:
            if not self.dirty or time.monotonic() - self._saved_at < every_s:
                return
            self.dirty = False
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = CACHE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(self.cache), separators=(",", ":"), sort_keys=True))
            tmp.replace(CACHE_FILE)
            self._saved_at = time.monotonic()

    def _get(self, url: str) -> httpx.Response:
        return sec.get(self.http, url)

    def _releases(self, cik: int, n: int) -> list[tuple[str, str]]:
        d = self._get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json").json()["filings"]["recent"]
        out = []
        for acc, form, items, dt in zip(d["accessionNumber"], d["form"], d["items"], d["filingDate"], strict=False):
            if (form == "8-K" and "2.02" in (items or "")) or form == "6-K":
                out.append((acc, dt))
        foreign = sum(1 for f in d["form"][:40] if f == "6-K") > 3
        return out[: n * 4 if foreign else n]

    def _parse_filing(self, cik: int, acc: str, filed: str) -> ReleaseEPS:
        key = f"{cik}:{acc}"
        if key in self.cache:
            c = self.cache[key]
            return ReleaseEPS(filed, c["eps"], c.get("yoy"), c.get("peers", []), c.get("s", ""))
        if self.budget <= 0:
            return ReleaseEPS(filed, None, None, [], "budget", unread="filing budget used up")
        self.budget -= 1
        nod = acc.replace("-", "")
        try:
            idx = self._get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{nod}/{acc}-index.html").text
            doc = None
            for pref in (r"EX-99\.1\b", r"EX-99\b", r"EX-99\.\d"):
                for row in re.findall(r"<tr[^>]*>(.*?)</tr>", idx, re.S):
                    if re.search(r">\s*" + pref, row):
                        h = re.search(r'href="([^"]+\.html?)"', row)
                        if h:
                            doc = h.group(1)
                            break
                if doc:
                    break
            if not doc:
                rel = ReleaseEPS(filed, None, None, [], "no EX-99")
            else:
                raw = self._get("https://www.sec.gov" + doc).text
                txt = html.unescape(re.sub(r"<[^>]+>", " ", raw))
                eps, yoy, peers, snip = parse_release(txt)
                rel = ReleaseEPS(filed, eps, yoy, peers, snip[:160])
        except Exception as e:
            return ReleaseEPS(filed, None, None, [], f"error: {e}"[:80], unread=sec.why_unread(e))
        self.cache[key] = {"eps": rel.eps, "yoy": rel.stated_yoy, "peers": rel.peers, "s": rel.snippet, "f": filed}
        self.dirty = True
        return rel

    def series(self, cik: int, n: int = 8) -> list[ReleaseEPS]:
        """Newest first. Foreign 6-K filers include non-earnings 6-Ks; those parse to None and are dropped."""
        rels = [self._parse_filing(cik, a, d) for a, d in self._releases(cik, n)]
        return [r for r in rels if r.eps is not None][:n]


def _year_ago(rels: list[ReleaseEPS], i: int) -> ReleaseEPS | None:
    """The release filed closest to one year before release ``i`` (within +/-50 days)."""
    from datetime import date  # noqa: PLC0415

    d0 = date.fromisoformat(rels[i].filed)
    best = None
    for r in rels[i + 1:]:
        gap = abs((d0 - date.fromisoformat(r.filed)).days - 365)
        if gap <= 50 and (best is None or gap < best[0]):
            best = (gap, r)
    return best[1] if best else None


def yoy_growth(rels: list[ReleaseEPS], i: int = 0) -> tuple[float | None, str]:
    """YoY % for release ``i`` (0 = latest) and how it was obtained."""
    if i >= len(rels):
        return None, "n/a"
    cur = rels[i]
    if cur.stated_yoy is not None:
        return cur.stated_yoy, "stated in release"
    ago = _year_ago(rels, i)
    if cur.peers and ago is not None and ago.eps and cur.eps is not None:
        for p in cur.peers:
            for k in (1, 2, 3, 4, 5, 10, 20):
                if p > 0 and abs(p * k - ago.eps) <= 0.03 * abs(ago.eps) + 0.011:
                    return (cur.eps / p - 1) * 100, "vs year-ago column" + ("" if k == 1 else f" (split 1:{k})")
    if ago is not None and ago.eps and ago.eps > 0 and cur.eps is not None:
        return (cur.eps / ago.eps - 1) * 100, "vs year-ago release"
    if cur.peers and cur.peers[0] > 0 and cur.eps is not None:
        return (cur.eps / cur.peers[0] - 1) * 100, "vs comparison column (unconfirmed)"
    return None, "n/a"


@dataclass
class AdjProfile:
    q_dates: list[str]            # oldest -> newest (filing dates)
    q_yoy: list[float | None]     # YoY % per quarter, oldest -> newest
    annual: list[float | None]    # approx. annual growth for the last 3 fiscal years, oldest -> newest
    latest_eps: float | None
    current: bool                 # newest parsed release == company's newest earnings release
    method: str
    unread: str = ""              # releases exist that could not be read and the profile needs them: why


def build_profile(src: AdjustedEPS, cik: int) -> AdjProfile | None:
    """Adjusted-EPS growth profile from up to 16 releases (cached after the first read).

    Annual growth for each of the last 3 years is approximated as the mean of that
    year's four quarterly YoY rates; each rate comes from its own release (stated %
    or year-ago column), so stock splits don't distort it.

    ``unread`` is set when a release inside those quarters could not be read (the years would slide),
    or an older one that a missing or unconfirmed growth rate may need. Such a company is unverified:
    it has not been shown to report no adjusted figure, so GAAP must not stand in.
    """
    try:
        all_rel = src._releases(cik, 16)
    except Exception as e:
        why = sec.why_unread(e)
        return AdjProfile([], [], [], None, False, "n/a", unread=why) if why else None
    if not all_rel:
        return None
    rels = [src._parse_filing(cik, a, d) for a, d in all_rel]
    newest_filed = all_rel[0][1]
    lost = [r for r in rels if r.unread]
    unread = lost[0].unread if lost else ""
    rels = [r for r in rels if r.eps is not None]
    if not rels:
        return AdjProfile([], [], [], None, False, "n/a", unread=unread) if unread else None
    yo = [yoy_growth(rels, i) for i in range(len(rels))]
    q = [(rels[i].filed, yo[i][0]) for i in range(len(rels))][:12]
    annual: list[float | None] = []
    for y in range(3):
        chunk = [v for _, v in q[4 * y: 4 * y + 4] if v is not None]
        annual.append(sum(chunk) / len(chunk) if len(chunk) >= 3 else None)
    current = rels[0].filed >= newest_filed or "6-K" in yo[0][1]
    # foreign filers: any 6-K is "newest", so judge currency by age instead
    from datetime import date  # noqa: PLC0415

    current = current or (date.fromisoformat(newest_filed) - date.fromisoformat(rels[0].filed)).days <= 30
    gap = yo[0][0] is None or "unconfirmed" in yo[0][1] or any(a is None for a in annual)
    if not (any(r.filed >= q[-1][0] for r in lost) or (current and gap)):
        unread = ""  # nothing the rules read is affected
    return AdjProfile(
        q_dates=[d for d, _ in q][::-1], q_yoy=[v for _, v in q][::-1], annual=annual[::-1],
        latest_eps=rels[0].eps, current=current, method=yo[0][1], unread=unread,
    )
