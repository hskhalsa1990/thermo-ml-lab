"""Check the notebooks without Jupyter (0.2 tooling).

    python check_notebooks.py              # static checks on every notebook
    python check_notebooks.py --run        # also execute every code cell, headless
    python check_notebooks.py --run ex1    # execute only notebooks whose name contains 'ex1'
    python check_notebooks.py --json       # the same report as JSON, for scripts and CI annotations
    python check_notebooks.py --run --timings   # with --run, also print how long each notebook took

Static checks: valid nbformat 4 JSON, python3 kernel, every data file a notebook names exists,
no absolute paths, no Python 2 leftovers (print statements, xrange), random numbers are seeded,
nbformat 4.5 notebooks have unique cell ids, no code cell has a stored error output (a traceback saved
in the file). Repository checks (run when no pattern is given): every
exercise notebook is in the CI matrix and the README table, and every link in index.ipynb resolves.
--run executes the code cells in order, from the repository folder (where the data files are), with the Agg backend, and
skips IPython magics (lines starting with % or !). Failures name the notebook and the cell number.
This is a smoke test: it proves the notebooks run, not that their numbers are right
(checks.ipynb does that). Exit code 0 = all fine, 1 = something failed.
"""
import argparse
import contextlib
import io
import json
import os
import re
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_RE = re.compile(r"""['"]([\w\-./]+\.(?:mat|txt|png|csv))['"]""")
COURSE_NOTEBOOK = re.compile(r"(ex\d+\w*|checks|index)\.ipynb$")      # the course notebooks; not CoolProp_Pro_Showcase
RANDOM_USE = re.compile(r"np\.random\.(?!seed)|\brandom\.(sample|choice|shuffle|randint|random)\(|\bsample\(")
SEEDED = re.compile(r"np\.random\.seed\(|\.seed\(")
PY2_PRINT = re.compile(r"^\s*print\s+[\"'\w]")


def notebooks(pattern: str = ""):
    return [p for p in notebooks_in(ROOT) if pattern in p.name]


def code_cells(path: Path):
    nb = json.loads(path.read_text(encoding="utf-8"))
    return nb, [("".join(c["source"]) if isinstance(c["source"], list) else c["source"])
                for c in nb["cells"] if c["cell_type"] == "code"]


def static_problems(path: Path) -> list:
    """Return a list of problem strings for one notebook (empty = clean)."""
    problems = []
    try:
        nb, cells = code_cells(path)
    except (ValueError, KeyError) as exc:
        return [f"not a readable notebook: {exc}"]
    if nb.get("nbformat") != 4:
        problems.append(f"nbformat {nb.get('nbformat')} (expected 4)")
    if nb.get("nbformat_minor", 0) >= 5:       # nbformat 4.5 requires a unique id on every cell
        ids = [c.get("id") for c in nb.get("cells", [])]
        if None in ids:
            problems.append("nbformat 4.5 but some cells have no id")
        elif len(ids) != len(set(ids)):
            problems.append("duplicate cell ids")
    kernel = nb.get("metadata", {}).get("kernelspec", {}).get("name")
    if kernel != "python3":
        problems.append(f"kernel is {kernel!r}, expected 'python3'")
    for i, src in enumerate(cells, 1):
        for line in src.splitlines():
            code = line.split("#", 1)[0]
            if PY2_PRINT.match(code) or "xrange(" in code:
                problems.append(f"code cell {i}: Python 2 syntax: {line.strip()[:60]}")
            if re.search(r"['\"](/|[A-Za-z]:\\)(Users|home|content|mnt)\b", code):
                problems.append(f"code cell {i}: absolute path: {line.strip()[:60]}")
        for ref in DATA_RE.findall(src):
            if not ref.startswith("/") and not (path.parent / ref).exists():
                problems.append(f"code cell {i}: data file not found: {ref}")
    for i, cell in enumerate((c for c in nb.get("cells", []) if c.get("cell_type") == "code"), 1):
        errs = [o for o in cell.get("outputs", []) if o.get("output_type") == "error"]
        if errs:
            problems.append(f"code cell {i}: stored error output ({errs[0].get('ename', 'error')})")
    joined = "\n".join(re.sub(r"#.*", "", c) for c in cells)
    if RANDOM_USE.search(joined) and not SEEDED.search(joined):
        problems.append("uses random numbers but never seeds them (add random.seed(0) / np.random.seed(0))")
    return problems


def repo_problems(root: Path = None) -> list:
    """Consistency of the notebook list with the CI workflow, the README table and index.ipynb.

    index.ipynb only links to the exercises, so it is not expected in the CI matrix or the README table.
    The workflow is looked for at .github/workflows/coursera-ml.yml and the table in COURSERA_ML.md, both in
    the repository root; a missing workflow or README is reported, not skipped silently.
    """
    root = root or ROOT
    problems = []
    names = [p.relative_to(root).as_posix() for p in notebooks_in(root) if p.name != "index.ipynb"]
    for label, path in (("CI workflow", root / ".github" / "workflows" / "coursera-ml.yml"),
                        ("README", root / "COURSERA_ML.md")):
        if not path.exists():
            problems.append(f"{label} not found at {path.relative_to(root).as_posix()}")
            continue
        text = path.read_text(encoding="utf-8")
        problems += [f"{n} is not in the {label}" for n in names if n not in text]
    index = root / "index.ipynb"
    if index.exists():
        nb = json.loads(index.read_text(encoding="utf-8"))
        text = "\n".join("".join(c["source"]) if isinstance(c["source"], list) else c["source"]
                         for c in nb["cells"])
        for link in re.findall(r"\]\(([^)#]+\.ipynb)\)", text):
            if not (root / link).exists():
                problems.append(f"index.ipynb links to a missing notebook: {link}")
    return problems


def notebooks_in(root: Path):
    """The course notebooks in one folder (the repository is flat, so there is no recursion)."""
    return sorted(p for p in root.glob("*.ipynb") if COURSE_NOTEBOOK.match(p.name))


def run_notebook(path: Path, namespace: dict = None) -> list:
    """Execute the code cells in order; return problem strings. Needs no Jupyter."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _, cells = code_cells(path)
    ns = namespace if namespace is not None else {}
    ns["__name__"] = "__main__"
    old = os.getcwd()
    os.chdir(path.parent)
    sys.path.insert(0, str(path.parent))
    problems = []
    try:
        for i, src in enumerate(cells, 1):
            lines = [("" if ln.lstrip().startswith(("%", "!")) else ln) for ln in src.splitlines()]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    exec(compile("\n".join(lines), f"{path.name}[cell {i}]", "exec"), ns)
            except ModuleNotFoundError as exc:
                problems.append(f"code cell {i}: missing module {exc.name} (pip install -r requirements-ml.txt)")
                break
            except Exception:
                tb = traceback.format_exc(limit=1).strip().splitlines()[-1]
                problems.append(f"code cell {i}: {tb[:150]}")
                break
            finally:
                plt.close("all")
    finally:
        sys.path.remove(str(path.parent))
        os.chdir(old)
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pattern", nargs="?", default="", help="only notebooks whose name contains this")
    ap.add_argument("--run", action="store_true", help="also execute the code cells")
    ap.add_argument("--json", action="store_true", help="print the report as JSON instead of text")
    ap.add_argument("--timings", action="store_true", help="with --run, report seconds per notebook")
    a = ap.parse_args(argv)
    found = notebooks(a.pattern)
    if not found:
        print("no notebooks matched")
        return 1
    import time
    bad = 0
    report = {"notebooks": []}
    say = (lambda *_: None) if a.json else print
    for p in found:
        rel = p.relative_to(ROOT).as_posix()
        problems = static_problems(p)
        seconds = None
        if a.run and not problems:
            t0 = time.perf_counter()
            problems = run_notebook(p)
            seconds = round(time.perf_counter() - t0, 2)
        timing = f" ({seconds:.1f}s)" if a.timings and seconds is not None else ""
        say(f"{'FAIL' if problems else 'ok  '} {rel}{timing}")
        for msg in problems:
            say(f"       {msg}")
        bad += bool(problems)
        report["notebooks"].append({"path": rel, "ok": not problems, "problems": problems, "seconds": seconds})
    say(f"{len(found) - bad} of {len(found)} notebooks passed")
    report["passed"], report["total"] = len(found) - bad, len(found)
    if not a.pattern:
        repo = repo_problems()
        say(f"{'FAIL' if repo else 'ok  '} repository consistency (CI matrix, README table, index links)")
        for msg in repo:
            say(f"       {msg}")
        bad += bool(repo)
        report["repository"] = {"ok": not repo, "problems": repo}
    report["ok"] = not bad
    if a.json:
        print(json.dumps(report, indent=2))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
