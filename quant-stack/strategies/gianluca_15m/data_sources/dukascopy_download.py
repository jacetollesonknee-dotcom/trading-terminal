"""Download free Dukascopy 1-minute BID candles (USATECHIDXUSD = Nasdaq-100 CFD).

Source: https://datafeed.dukascopy.com/datafeed/<SYM>/<YYYY>/<MM-1>/<DD>/BID_candles_min_1.bi5
Format (verified by decoding): LZMA; 24-byte big-endian records
(int32 seconds-from-UTC-midnight, int32 open, close, low, high [price*1000], float32 volume).
Volume is Dukascopy's own tick/liquidity volume, NOT CME exchange volume.

Polite: one request at a time, delay between requests, exponential backoff on 429/errors.
Files are cached; reruns skip days already on disk.
"""

from __future__ import annotations

import argparse
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BASE = "https://datafeed.dukascopy.com/datafeed"


def fetch(url: str, tries: int = 10) -> bytes | None:
    delay = 10.0
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
        except Exception:  # noqa: S110 - network flake, retried below
            pass
        time.sleep(delay)
        delay = min(delay * 1.5, 60)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="USATECHIDXUSD")
    ap.add_argument("--start", default="2017-01-01")
    ap.add_argument("--end", default=date.today().isoformat())
    ap.add_argument("--out", default="data/raw/dukascopy")
    ap.add_argument("--sleep", type=float, default=1.5)
    ap.add_argument("--newest-first", action="store_true")
    a = ap.parse_args()
    out = Path(a.out) / a.symbol
    out.mkdir(parents=True, exist_ok=True)
    start, end = date.fromisoformat(a.start), date.fromisoformat(a.end)
    days = [start + timedelta(days=i) for i in range((end - start).days)]
    if a.newest_first:
        days.reverse()
    failed = []
    for n, d in enumerate(days):
        if n % 50 == 0:
            print(f"{n}/{len(days)} {d}", flush=True)
        if d.weekday() != 5:  # Saturday has no session
            f = out / f"{d.isoformat()}.bi5"
            if not f.exists():
                path = f"{a.symbol}/{d.year}/{d.month - 1:02d}/{d.day:02d}"
                url = f"{BASE}/{path}/BID_candles_min_1.bi5"
                b = fetch(url)
                if b is None:
                    failed.append(d.isoformat())
                else:
                    f.write_bytes(b)
                time.sleep(a.sleep)
    print("failed days:", failed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
