"""Add (or update) the "CAN SLIM Trades" tab in the Desk Command page.

    python patch_page.py path/to/desk-command.html [--out other.html] [--check]

Every place it edits must be found exactly once, otherwise nothing is written and the missing place is
named. Running it again only replaces the tab's own code, so it is safe to repeat after an update.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TAB_JS = Path(__file__).with_name("tab") / "canslim_tab.js"
START, END = "  // CAN SLIM Trades tab: start", "  // CAN SLIM Trades tab: end\n"
BUTTON = '<button role="tab" id="t-canslim" data-tab="canslim" aria-selected="false">CAN SLIM Trades</button>'
SECTION = '<section class="tab" id="canslim" hidden></section>'
# (what it is, pattern, replacement)
EDITS: list[tuple[str, str, str]] = [
    ("the Flags tab button", r'([ \t]*)(<button role="tab" id="t-flags"[^\n]*</button>)', rf"\1\2\n\1{BUTTON}"),
    ("the Flags section", r'([ \t]*)(<section class="tab" id="flags"></section>)', rf"\1\2\n\1{SECTION}"),
    ("the TABS list", r'(var TABS = \["flags",)', r'\1"canslim",'),
    ("the DOCS list", r'(var DOCS = \["meta","flags",)', r'\1"canslim",'),
    ("the RENDER map", r"(var RENDER = \{meta: renderFresh, flags: renderFlags,)", r"\1 canslim: renderCanslim,"),
    ("the renderAll list", r'(function renderAll\(\)\{ \["meta","flags",)', r'\1"canslim",'),
]


def patch(page: str, tab: str) -> str:
    nl = "\r\n" if "\r\n" in page else "\n"
    page, tab = page.replace("\r\n", "\n"), tab.replace("\r\n", "\n")
    if START in page:
        a, b = page.index(START), page.index(END) + len(END)
        return (page[:a] + tab + page[b:]).replace("\n", nl)
    for what, pat, rep in EDITS:
        n = len(re.findall(pat, page))
        if n != 1:
            msg = f"expected {what} once, found {n}; nothing was changed"
            raise ValueError(msg)
        page = re.sub(pat, rep, page, count=1)
    # function declarations are hoisted, so the tab's code can sit just before the RENDER map
    k = page.index("  var RENDER = {")
    return (page[:k] + tab + "\n" + page[k:]).replace("\n", nl)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("page", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--check", action="store_true", help="report only; write nothing")
    a = ap.parse_args()
    raw = a.page.read_bytes().decode("utf-8")
    try:
        new = patch(raw, TAB_JS.read_text(encoding="utf-8"))
    except ValueError as e:
        print("NOT PATCHED:", e)
        return 1
    if a.check:
        print("OK: up to date" if new == raw else "OK: can be patched")
        return 0
    (a.out or a.page).write_bytes(new.encode("utf-8"))
    print("patched" if new != raw else "already up to date", a.out or a.page)
    return 0


if __name__ == "__main__":
    sys.exit(main())
