"""Test versions of rule/signal changes, run beside the live engine until the user approves.

``reports/canslim/shadow.json``::

    {"proposals": [{"id": "...", "created": "YYYY-MM-DD", "description": "...",
                    "changes": {"canslim.technicals.BREAKOUT_VOL": 1.5},
                    "status": "testing" | "approved" | "rejected",
                    "backtest": {"before": {...}, "after": {...}, "before_2022_on": {...}, "after_2022_on": {...}}}]}

``python -m canslim run --session post --shadow`` applies every ``testing`` proposal's changes
to a fresh process and writes everything to ``reports/canslim/shadow/`` (its own report, ledger
and dashboard file). The live call, live ideas, live ledger and the paper log never read it.
Only the user's approval promotes a change into the live code.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text()) if path.exists() else {"proposals": []}


def active_changes(doc: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for p in doc.get("proposals", []):
        # kind "gate" = a market-timing test, tracked daily by canslim.gates without a second scan
        if p.get("status") == "testing" and p.get("kind") != "gate":
            out.update(p.get("changes", {}))
    return out


def apply(changes: dict[str, Any]) -> list[str]:
    """Patch module constants (and same-named copies imported into other canslim modules)."""
    done = []
    for dotted, value in changes.items():
        mod_name, _, attr = dotted.rpartition(".")
        mod = importlib.import_module(mod_name)
        old = getattr(mod, attr)
        setattr(mod, attr, value)
        for name, m in list(sys.modules.items()):
            if name.startswith("canslim") and m is not mod and getattr(m, attr, object()) == old:
                setattr(m, attr, value)
        done.append(f"{dotted}: {old} -> {value}")
    return done
