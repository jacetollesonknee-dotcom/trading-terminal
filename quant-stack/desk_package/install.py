"""Install the full CAN SLIM engine into the research desk as its own subagent and Desk Command tab.

    python install.py --desk "C:/path/to/research-desk"            install or update
    python install.py --desk ... --page "C:/path/to/index.html"    also add the tab to that page
    python install.py --desk ... --dry-run                         show what would change

Everything lands in one new folder, ``canslim_engine/``, plus two files: ``scripts/canslim_desk.py`` and
``.claude/agents/canslim-momentum.md``. Nothing under PROTECTED is read or written. A file that would be
overwritten with different content is first copied to ``canslim_engine/backup/<time>/``. Running it again
updates the code and keeps the desk's own records (ledger, paper trades, IBD log, scans) and its version of the
subagent file.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_page

PKG = Path(__file__).resolve().parent
SRC = PKG.parent
NEEDS = {"numpy": "numpy", "httpx": "httpx", "pydantic": "pydantic", "sklearn": "scikit-learn"}
# backtest results travel with the code; everything else in reports/ belongs to the desk once it exists
RESULTS = ("backtest.json", "backtest_trades.json", "model.json", "playbook.json", "finder.json", "markets.json", "conviction.json",
           "portfolio.json", "gates.json", "strategy_stats.json", "shorts.json", "order_check.json", "ibd_lessons.json")
RECORDS = ("ledger.json", "ibd_log.json", "improvements.json", "paper_log.json", "paper_log.md", "shadow.json", "state.json",
           "history.json", "gate_days.json", "dashboard.json")
CONFTEST = '"""Lets the desk\'s test run find the engine."""\n\nimport sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parent))\n'


def plan(desk: Path) -> list[tuple[Path | str, Path, bool]]:
    """(source file or text, target, keep the desk's copy if it exists)"""
    eng = desk / "canslim_engine"
    out: list[tuple[Path | str, Path, bool]] = []
    for f in sorted((SRC / "canslim").rglob("*")):
        if f.is_file() and "__pycache__" not in f.parts:
            out.append((f, eng / f.relative_to(SRC), False))
    out += [(SRC / "ingestion" / n, eng / "ingestion" / n, False) for n in ("__init__.py", "_http.py", "schema.py", "yahoo_client.py")]
    tests = SRC / "tests" / "unit"
    out += [(f, eng / "tests" / f.name, False) for f in (*sorted(tests.glob("test_canslim*.py")), *sorted(tests.glob("data_*.json")))]
    out += [(SRC / "reports" / "canslim" / n, eng / "reports" / "canslim" / n, False) for n in RESULTS]
    out += [(SRC / "reports" / "canslim" / n, eng / "reports" / "canslim" / n, True) for n in RECORDS]
    out += [(PKG / "patch_page.py", eng / "patch_page.py", False), (PKG / "tab" / "canslim_tab.js", eng / "tab" / "canslim_tab.js", False),
            (PKG / "INSTALL.md", eng / "INSTALL.md", False), (CONFTEST, eng / "conftest.py", False),
            ("data/\nbackup/\nreports/canslim/scan_all.json\n", eng / ".gitignore", False),
            (PKG / "scripts" / "canslim_desk.py", desk / "scripts" / "canslim_desk.py", False),
            (PKG / "agents" / "canslim-momentum.md", desk / ".claude" / "agents" / "canslim-momentum.md", True)]
    return [x for x in out if isinstance(x[0], str) or x[0].exists()]


def pages(desk: Path) -> list[Path]:
    """Desk Command page files inside the desk (PROTECTED and dependency folders are skipped)."""
    skip, found = {"PROTECTED", "node_modules", ".git", ".venv", "venv", "canslim_engine"}, []
    for root, dirs, files in os.walk(desk):
        dirs[:] = [d for d in dirs if d not in skip]
        for n in files:
            f = Path(root) / n
            if n.endswith((".html", ".htm")) and 'var DOCS = ["meta","flags"' in f.read_text(encoding="utf-8", errors="ignore"):
                found.append(f)
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--desk", type=Path, required=True)
    ap.add_argument("--page", type=Path, help="Desk Command's html file")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    desk = a.desk.resolve()
    if not (desk / "scripts").is_dir():
        print(f"STOPPED: {desk} has no scripts folder, so it does not look like the research desk. Nothing was changed.")
        return 1
    if a.page and "PROTECTED" in a.page.resolve().parts:
        print("STOPPED: that page is under PROTECTED. Nothing was changed.")
        return 1
    backup = desk / "canslim_engine" / "backup" / datetime.now().strftime("%Y%m%d-%H%M%S")

    def save(f: Path) -> None:
        b = backup / f.resolve().relative_to(desk) if f.resolve().is_relative_to(desk) else backup / f.name
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, b)

    n = {"new": 0, "updated": 0, "same": 0, "kept": 0}
    for src, dst, keep in plan(desk):
        new = src.encode("utf-8") if isinstance(src, str) else src.read_bytes()
        kind = "new" if not dst.exists() else "kept" if keep else "same" if dst.read_bytes() == new else "updated"
        n[kind] += 1
        if kind in ("new", "updated") and not a.dry_run:
            if kind == "updated":
                save(dst)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(new)
        if kind in ("new", "updated") and not dst.is_relative_to(desk / "canslim_engine"):
            print(f"  {kind}: {dst.relative_to(desk)}")
    print("files:", ", ".join(f"{v} {k}" for k, v in n.items()), "(dry run, nothing written)" if a.dry_run else "")
    if a.dry_run:
        print("Desk Command pages found:", [str(p) for p in pages(desk)] or "none")
        return 0
    missing = [pip for mod, pip in NEEDS.items() if importlib.util.find_spec(mod) is None]
    if os.name == "nt" and importlib.util.find_spec("tzdata") is None:
        missing.append("tzdata")
    if missing:
        print("STILL NEEDED:", f'"{sys.executable}" -m pip install {" ".join(missing)}', "then run this installer again.")
        return 1
    if subprocess.run([sys.executable, str(desk / "scripts" / "canslim_desk.py"), "tab"], cwd=desk, check=False).returncode:
        print("The files are in place, but the first tab build failed. See the message above.")
        return 1
    if a.page:
        try:
            old = a.page.read_bytes().decode("utf-8")
            new_page = patch_page.patch(old, patch_page.TAB_JS.read_text(encoding="utf-8"))
        except ValueError as e:
            print("Everything else is installed. The page was NOT changed:", e)
            return 1
        if new_page != old:
            save(a.page)
            a.page.write_bytes(new_page.encode("utf-8"))
        print("tab is in", a.page)
    else:
        print("Desk Command pages found:", [str(p) for p in pages(desk)] or "none in this folder")
        print('Add the tab with: python canslim_engine/patch_page.py "<page>"')
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
