#!/usr/bin/env python
"""Run every real-CoolProp check and write a report.

    pip install CoolProp pytest
    python verify_with_coolprop.py                 # writes verification_report.md
    python verify_with_coolprop.py my_report.md

Runs (1) coolprop_pro.self_check and (2) every test in test_with_real_coolprop.py, then writes a
Markdown report with the environment, a pass/fail table and the error text of anything that failed.
Exit code: 0 all passed, 1 something failed, 2 CoolProp or pytest is missing (nothing was run).
"""
import datetime
import importlib
import inspect
import platform
import sys
import traceback

MAX_DETAIL = 600


def _short(text: str) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= MAX_DETAIL else text[:MAX_DETAIL] + " ..."


def _run_real_tests():
    mod = importlib.import_module("test_with_real_coolprop")
    rows = []
    for name, fn in inspect.getmembers(mod, inspect.isfunction):
        if not name.startswith("test_"):
            continue
        if inspect.signature(fn).parameters:
            rows.append((name, "SKIP", "needs pytest fixtures; run it with pytest"))
            continue
        try:
            fn()
            rows.append((name, "PASS", ""))
        except Exception:
            rows.append((name, "FAIL", _short(traceback.format_exc(limit=2).strip().splitlines()[-1])))
    return rows


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    out_path = argv[0] if argv else "verification_report.md"
    try:
        import CoolProp
    except ImportError:
        print("CoolProp is not installed: pip install CoolProp")
        return 2
    try:
        import pytest  # noqa: F401  (the real-fluid tests import it)
    except ImportError:
        print("pytest is not installed: pip install pytest")
        return 2
    import coolprop_pro as cp

    rows = []
    try:
        for name, ok, detail in cp.self_check(verbose=False):
            rows.append((f"selfcheck: {name}", "PASS" if ok else "FAIL", _short(detail)))
    except Exception:
        rows.append(("selfcheck", "FAIL", _short(traceback.format_exc().strip().splitlines()[-1])))
    try:
        rows += [(f"test: {n}", s, d) for n, s, d in _run_real_tests()]
    except Exception:
        rows.append(("test module", "FAIL", _short(traceback.format_exc().strip().splitlines()[-1])))

    n_pass = sum(1 for _, s, _ in rows if s == "PASS")
    n_fail = sum(1 for _, s, _ in rows if s == "FAIL")
    n_skip = sum(1 for _, s, _ in rows if s == "SKIP")
    lines = [
        "# CoolProp Pro verification report", "",
        f"* date: {datetime.datetime.now().isoformat(timespec='seconds')}",
        f"* coolprop_pro: {getattr(cp, '__version__', '?')}",
        f"* CoolProp: {getattr(CoolProp, '__version__', '?')}",
        f"* Python: {platform.python_version()} on {platform.platform()}", "",
        f"**{n_pass} passed, {n_fail} failed, {n_skip} skipped**", "",
        "| check | result | detail |", "| --- | --- | --- |",
    ]
    lines += [f"| {n} | {s} | {d.replace('|', '/')} |" for n, s, d in rows]
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"{n_pass} passed, {n_fail} failed, {n_skip} skipped. Report written to {out_path}")
    for n, s, d in rows:
        if s == "FAIL":
            print(f"  FAIL {n}: {d}")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
