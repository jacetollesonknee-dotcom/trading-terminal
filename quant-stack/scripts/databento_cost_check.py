"""Quote the cost of Databento GLBX.MDP3 NQ history WITHOUT downloading any data.

Calls only Databento metadata endpoints (list_unit_prices, get_dataset_range,
get_record_count, get_billable_size, get_cost). It requests no time series.

Usage (the key stays on your machine; it is read from the environment):

    pip install databento
    export DATABENTO_API_KEY=db-...        # PowerShell: $env:DATABENTO_API_KEY="db-..."
    python scripts/databento_cost_check.py --years 5

Symbol sets quoted:
  front2   NQ.v.0 + NQ.v.1 (continuous, volume-ranked front and next contract).
           Returns real contract prints (actual instrument_id), unadjusted. This is
           the planned request: front contract for trading, next contract so the
           roll and the post-roll "previous session" profile can be built causally.
  parent   NQ.FUT (every NQ outright AND calendar spread). Upper bound.
"""

# ruff: noqa: T201, PLC0415  (CLI script: prints are the output; lazy import keeps --help dependency-free)
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

DATASET = "GLBX.MDP3"
SYMBOL_SETS = {
    "front2": {"symbols": ["NQ.v.0", "NQ.v.1"], "stype_in": "continuous"},
    "parent": {"symbols": ["NQ.FUT"], "stype_in": "parent"},
}
SCHEMAS = ["trades", "ohlcv-1m"]


def year_windows(end: date, years: int) -> list[tuple[str, str]]:
    """Split [end - years, end) into one-year windows, oldest first."""
    out = []
    if (end.month, end.day) == (2, 29):
        end = end.replace(day=28)
    for k in range(years, 0, -1):
        s = date(end.year - k, end.month, end.day)
        e = date(end.year - k + 1, end.month, end.day)
        out.append((s.isoformat(), e.isoformat()))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--years", type=int, default=5)
    ap.add_argument("--end", default=None, help="YYYY-MM-DD; default = dataset end date")
    ap.add_argument("--json", default=None, help="optional path to write results as JSON")
    args = ap.parse_args()

    key = os.environ.get("DATABENTO_API_KEY")
    if not key:
        print("DATABENTO_API_KEY is not set; nothing was requested.", file=sys.stderr)
        return 2

    import databento as db

    client = db.Historical(key)

    prices = client.metadata.list_unit_prices(dataset=DATASET)
    hist = next((p["unit_prices"] for p in prices if p.get("mode") == "historical"), {})
    print(f"Unit prices ($/GB, historical) for {DATASET}:")
    for s in SCHEMAS:
        print(f"  {s:10s} {hist.get(s, 'n/a')}")

    rng = client.metadata.get_dataset_range(dataset=DATASET)
    end = date.fromisoformat(args.end) if args.end else date.fromisoformat(rng["end"][:10])
    print(f"Dataset range: {rng['start']} .. {rng['end']} (quoting up to {end})\n")

    rows = []
    for set_name, spec in SYMBOL_SETS.items():
        for schema in SCHEMAS:
            tot_n = tot_b = tot_c = 0.0
            for s, e in year_windows(end, args.years):
                q = {"dataset": DATASET, "start": s, "end": e, "schema": schema, **spec}
                n = client.metadata.get_record_count(**q)
                b = client.metadata.get_billable_size(**q)
                c = client.metadata.get_cost(**q)
                tot_n, tot_b, tot_c = tot_n + n, tot_b + b, tot_c + c
                rows.append(
                    {
                        "set": set_name,
                        "schema": schema,
                        "start": s,
                        "end": e,
                        "records": n,
                        "billable_bytes": b,
                        "cost_usd": c,
                    }
                )
                print(
                    f"{set_name:7s} {schema:9s} {s}..{e}  records={n:>13,}  "
                    f"GB={b / 1e9:8.3f}  ${c:10,.2f}"
                )
            print(
                f"{set_name:7s} {schema:9s} TOTAL {args.years}y            "
                f"records={int(tot_n):>13,}  GB={tot_b / 1e9:8.3f}  ${tot_c:10,.2f}\n"
            )

    if args.json:
        with open(args.json, "w") as fh:
            json.dump(
                {"unit_prices_historical": hist, "dataset_range": rng, "rows": rows},
                fh,
                indent=2,
                default=str,
            )
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
