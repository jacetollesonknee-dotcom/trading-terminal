"""The research-desk installer, tab patcher and wrapper script."""

from __future__ import annotations

import importlib.util
import re
from datetime import date, datetime
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[2] / "desk_package"
PAGE = """<nav role="tablist">
  <button role="tab" id="t-flags" data-tab="flags" aria-selected="true">Flags</button>
</nav>
  <section class="tab" id="flags"></section>
<script>
  var TABS = ["flags","macro"];
  var DOCS = ["meta","flags","macro"];
  var RENDER = {meta: renderFresh, flags: renderFlags, macro: renderMacro};
  function renderAll(){ ["meta","flags","macro"].forEach(renderOne); }
</script>
"""


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def tab():
    return (PKG / "tab" / "canslim_tab.js").read_text(encoding="utf-8")


def test_patch_adds_the_tab_once_and_can_be_repeated(tab):
    pp = load("patch_page", PKG / "patch_page.py")
    new = pp.patch(PAGE, tab)
    assert (
        new.count('id="t-canslim"')
        == new.count('<section class="tab" id="canslim"')
        == new.count("function renderCanslim(")
        == 1
    )
    assert '"flags","canslim","macro"' in new and "canslim: renderCanslim" in new
    assert pp.patch(new, tab) == new
    assert "NEWCODE" in pp.patch(new, tab.replace("var csView", "var NEWCODE, csView"))


def test_patch_keeps_windows_line_endings(tab):
    pp = load("patch_page", PKG / "patch_page.py")
    new = pp.patch(PAGE.replace("\n", "\r\n"), tab)
    assert new.count("\n") == new.count("\r\n")


def test_patch_refuses_a_page_it_does_not_know(tab):
    pp = load("patch_page", PKG / "patch_page.py")
    with pytest.raises(ValueError, match="nothing was changed"):
        pp.patch(PAGE.replace("var DOCS", "var FILES"), tab)


def test_plan_stays_inside_the_desk_and_out_of_protected(tmp_path):
    ins = load("install", PKG / "install.py")
    targets = [dst.relative_to(tmp_path).as_posix() for _, dst, _ in ins.plan(tmp_path)]
    outside = {t for t in targets if not t.startswith("canslim_engine/")}
    assert outside == {"scripts/canslim_desk.py", ".claude/agents/canslim-momentum.md"}
    assert not any("PROTECTED" in t or "__pycache__" in t for t in targets)
    keep = {dst.name for _, dst, k in ins.plan(tmp_path) if k}
    assert {"ledger.json", "ibd_log.json", "paper_log.json", "dashboard.json"} <= keep


@pytest.mark.parametrize(
    ("now", "want"),
    [
        (datetime(2026, 12, 28, 18, 5), date(2026, 12, 28)),  # Monday after the close
        (datetime(2026, 12, 29, 8, 46), date(2026, 12, 28)),  # Tuesday morning
        (datetime(2026, 12, 28, 8, 46), date(2026, 12, 25)),  # Monday morning looks back to Friday
    ],
)
def test_last_session(now, want):
    assert load("canslim_desk", PKG / "scripts" / "canslim_desk.py").last_session(now) == want


def test_plan_ships_the_files_its_tests_read(tmp_path):
    ins = load("install", PKG / "install.py")
    names = {dst.name for _, dst, _ in ins.plan(tmp_path)}
    here = Path(__file__).parent
    wanted = {
        n
        for f in here.glob("test_canslim*.py")
        for n in re.findall(r"data_[\w.-]+\.json", f.read_text(encoding="utf-8"))
    }
    assert wanted
    assert wanted <= names
