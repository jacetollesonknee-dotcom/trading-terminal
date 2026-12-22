"""Build `Market` objects for each free data source (paths relative to quant-stack/)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import data as D
from . import profile as P
from .strategy import Market

RAW = Path("data/raw")

SOURCES = {
    "nq_fut_firstrate": "NQZ26 single contract, CME exchange volume, 1-minute (FirstRate free "
    "sample), front-month window 2026-09-14..2026-12-10",
    "nq_fut_yahoo": "NQ=F continuous front month, CME volume, Yahoo (15m and 5m, last ~60 days)",
    "nq_fut_hf": "NQ continuous front month, 1-minute, CME volume, Hugging Face "
    "mdelcristo/NQ-F_1min_OHLCV_Parquet (MIT), 2015-01..2025-07, split into single-contract "
    "segments (quarterly_segments)",
    "ndx_cfd_dukascopy": "USATECHIDXUSD Nasdaq-100 CFD, Dukascopy 1-minute BID, TICK volume",
}


def _market(src: pd.DataFrame, name: str, src_label: str = "P1m") -> Market:
    b15 = D.resample(src)
    dev1, fin1 = P.developing_profiles(src, b15)
    dev15, fin15 = P.developing_profiles(b15, b15)
    profiles = {
        src_label: (dev1, P.previous_session_levels(b15, fin1)),
        "P15m": (dev15, P.previous_session_levels(b15, fin15)),
    }
    if src_label != "P1m":  # keep a uniform key; record what it really is
        profiles["P1m"] = profiles[src_label]
    mk = Market(b15, src, profiles, name)
    mk.profile_src_label = src_label
    return mk


def nq_fut_hf() -> list[Market]:
    m1 = D.add_session(D.load_hf_nq(RAW / "hf_nq"))
    out = []
    for label, sess in D.quarterly_segments(m1["session"].unique()).items():
        part = m1[m1["session"].isin(sess)]
        mk = _market(part, f"nq_fut_hf:{label}")
        mk.segment = label
        out.append(mk)
    return out


def nq_fut_firstrate() -> Market:
    m1 = D.add_session(D.load_firstrate(RAW / "firstrate/NQ_Z26_1min_sample.csv"))
    # front-month window: first session with >100k contracts .. session before roll week
    m1 = m1[(m1["session"] >= "2026-09-14") & (m1["session"] <= "2026-12-10")]
    return _market(m1, "nq_fut_firstrate")


def nq_fut_yahoo() -> Market:
    m5 = D.add_session(D.load_yahoo_chart(RAW / "yahoo/yf_NQ_5m.json"))
    return _market(m5, "nq_fut_yahoo", src_label="P5m")


def ndx_cfd_dukascopy(start: str | None = None) -> Market:
    m1 = D.add_session(D.load_dukascopy_1m(RAW / "dukascopy/USATECHIDXUSD", start=start))
    return _market(m1, "ndx_cfd_dukascopy")


BUILDERS = {
    "nq_fut_hf": nq_fut_hf,
    "nq_fut_firstrate": nq_fut_firstrate,
    "nq_fut_yahoo": nq_fut_yahoo,
    "ndx_cfd_dukascopy": ndx_cfd_dukascopy,
}
