"""Small committed metadata cache (SEC SIC industry per ticker).

Cloud runs start from a fresh container, so the slow-to-build industry map is
kept in the repo (public SEC data, tiny) and only missing tickers are fetched.
"""

from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path

from canslim.fundamentals import EdgarClient

SIC_FILE = Path(__file__).with_name("meta") / "sic_map.json"


def load_sic() -> dict[str, list[str]]:
    return json.loads(SIC_FILE.read_text()) if SIC_FILE.exists() else {}


def update_sic(edgar: EdgarClient, tickers: list[str], limit: int = 4000) -> dict[str, list[str]]:
    """The map with up to ``limit`` missing tickers looked up. A lookup SEC did not answer is not
    stored (an empty industry would stick for good), so the next run asks again."""
    m = load_sic()
    new = {}
    for t in [t for t in tickers if t not in m][:limit]:
        with contextlib.suppress(Exception):
            new[t] = list(edgar.lookup(t))
    m |= new
    if new:
        SIC_FILE.parent.mkdir(parents=True, exist_ok=True)
        SIC_FILE.write_text(json.dumps(m, separators=(",", ":"), sort_keys=True))
    return m


_NOTE_ISSUERS = {"BANK OF MONTREAL": "BMO", "BARCLAYS": "BCS", "UBS GROUP": "UBS", "UBS AG": "UBS", "DEUTSCHE BANK": "DB",
                 "CREDIT SUISSE": "CS", "JPMORGAN CHASE": "JPM", "CITIGROUP": "C", "GOLDMAN SACHS GROUP": "GS",
                 "MORGAN STANLEY": "MS", "ROYAL BANK OF CANADA": "RY", "HSBC HOLDINGS": "HSBC"}
_FUND_NAME = re.compile(r"\b(ETF|ETN|FUND)\b", re.IGNORECASE)


def is_fund(sym: str, sic: dict[str, list[str]]) -> bool:
    """Funds are not companies: commodity, currency and crypto pools (SIC 6221), and index or
    closed-end funds, which SEC lists without an industry code. SEC files exchange-traded notes
    (GDXU, FNGU, DGP) under the bank that issues them, so for those banks only their own stock counts."""
    name, _, code = (sic.get(sym) or ["", "", ""])[:3]
    for issuer, own in _NOTE_ISSUERS.items():
        if issuer in (name or "").upper():
            return sym.split("-", maxsplit=1)[0] != own
    return code == "6221" or (not code and bool(_FUND_NAME.search(name or "")))
