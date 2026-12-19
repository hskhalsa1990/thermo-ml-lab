"""pyproject.toml stays in step with the code (0.28.0)."""
import re
from pathlib import Path

import pytest

tomllib = pytest.importorskip("tomllib")
HERE = Path(__file__).parent
NOT_PACKAGED = {"fake_coolprop", "check_notebooks", "make_figures"}     # test helper, notebook checker, figure script
CFG = tomllib.loads((HERE / "pyproject.toml").read_text(encoding="utf-8"))


def test_listed_modules_exist_and_every_runtime_module_is_listed():
    listed = set(CFG["tool"]["setuptools"]["py-modules"])
    assert all((HERE / f"{m}.py").exists() for m in listed)
    runtime = {p.stem for p in HERE.glob("*.py") if not p.stem.startswith("test_") and p.stem not in NOT_PACKAGED}
    assert runtime == listed, f"unlisted modules: {runtime - listed}, missing files: {listed - runtime}"


def test_console_scripts_point_at_real_functions():
    import importlib
    for name, target in CFG["project"]["scripts"].items():
        mod, func = target.split(":")
        assert callable(getattr(importlib.import_module(mod), func)), name


def test_version_is_a_plain_constant_setuptools_can_read():
    text = (HERE / "coolprop_pro.py").read_text(encoding="utf-8")
    assert re.search(r'^__version__ = "\d+\.\d+\.\d+"$', text, re.M)
    assert CFG["tool"]["setuptools"]["dynamic"]["version"]["attr"] == "coolprop_pro.__version__"


def test_runtime_requirements_match_requirements_txt():
    names = lambda items: {re.split(r"[<>=\s]", i.strip())[0].lower() for i in items if i.strip() and not i.startswith("#")}
    txt = [ln.split("#")[0] for ln in (HERE / "requirements.txt").read_text().splitlines()]
    declared = names(CFG["project"]["dependencies"])
    required = names(txt) - {"streamlit", "pytest", "jupyter"}     # those three are marked optional there
    assert required == declared
