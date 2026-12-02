"""Small committed metadata cache (SEC SIC industry per ticker).

Cloud runs start from a fresh container, so the slow-to-build industry map is
kept in the repo (public SEC data, tiny) and only missing tickers are fetched.
"""

from __future__ import annotations

import json
from pathlib import Path

from canslim.fundamentals import EdgarClient

SIC_FILE = Path(__file__).with_name("meta") / "sic_map.json"


def load_sic() -> dict[str, list[str]]:
    return json.loads(SIC_FILE.read_text()) if SIC_FILE.exists() else {}


def update_sic(edgar: EdgarClient, tickers: list[str], limit: int = 4000) -> dict[str, list[str]]:
    m = load_sic()
    todo = [t for t in tickers if t not in m][:limit]
    for t in todo:
        name, ind, sic = edgar.profile(t)
        m[t] = [name, ind, sic]
    if todo:
        SIC_FILE.parent.mkdir(parents=True, exist_ok=True)
        SIC_FILE.write_text(json.dumps(m, separators=(",", ":"), sort_keys=True))
    return m
