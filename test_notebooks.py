"""Fast tests for check_notebooks.py. Static checks cover every notebook; one small notebook is executed."""
import json

import pytest

import check_notebooks as cn


def _nb(tmp_path, source, kernel="python3", name="t.ipynb"):
    nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"name": kernel}},
          "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                     "id": "c1", "source": source}]}
    p = tmp_path / name
    p.write_text(json.dumps(nb))
    return p


@pytest.mark.parametrize("path", cn.notebooks(), ids=lambda p: p.name)
def test_every_notebook_is_statically_clean(path):
    assert cn.static_problems(path) == []


def test_finds_all_eleven_notebooks():
    assert len(cn.notebooks()) == 11
    assert [p.name for p in cn.notebooks("ex6")] == ["ex6.ipynb", "ex6_spam.ipynb"]


def test_detects_python2_wrong_kernel_absolute_path_and_missing_data(tmp_path):
    p = _nb(tmp_path, "print 'hi'\nfor i in xrange(3): pass\nx = '/home/me/data.txt'\ny = 'data/none.mat'", kernel="python2")
    text = "\n".join(cn.static_problems(p))
    assert "Python 2 syntax" in text and "kernel is 'python2'" in text
    assert "absolute path" in text and "data file not found: data/none.mat" in text


def test_clean_notebook_passes_and_comments_are_ignored(tmp_path):
    assert cn.static_problems(_nb(tmp_path, "# print 'old'\nx = 1")) == []


def test_unreadable_notebook(tmp_path):
    bad = tmp_path / "bad.ipynb"
    bad.write_text("{not json")
    assert "not a readable notebook" in cn.static_problems(bad)[0]


def test_run_reports_cell_number_and_missing_module(tmp_path):
    assert cn.run_notebook(_nb(tmp_path, "x = 1\n%matplotlib inline\ny = x + 1")) == []
    out = cn.run_notebook(_nb(tmp_path, "x = 1\n", name="a.ipynb"))
    assert out == []
    boom = cn.run_notebook(_nb(tmp_path, "1/0", name="b.ipynb"))
    assert "code cell 1" in boom[0] and "ZeroDivisionError" in boom[0]
    miss = cn.run_notebook(_nb(tmp_path, "import not_a_real_module_xyz", name="c.ipynb"))
    assert "missing module not_a_real_module_xyz" in miss[0]


def test_main_exit_codes(tmp_path, capsys):
    assert cn.main(["no-such-notebook-name"]) == 1
    assert cn.main(["index"]) == 0
    assert "1 of 1 notebooks passed" in capsys.readouterr().out


def test_ex1_runs_end_to_end():
    pytest.importorskip("scipy")
    assert cn.run_notebook(cn.ROOT / "ex1.ipynb") == []


def test_ex1_learning_rate_and_cross_check_sections():
    pytest.importorskip("scipy")
    pytest.importorskip("sklearn")
    import numpy as np
    ns = {}
    assert cn.run_notebook(cn.ROOT / "ex1.ipynb", ns) == []
    costs = {a: ns["gradient_descent_vec"](ns["Xnorm"], ns["y"], a, 100)[0] for a in ns["alphas"]}
    assert all(c[-1] < c[0] for a, c in costs.items() if a <= 0.3)          # sensible rates converge
    assert not (costs[1.3][-1] < costs[1.3][0])                              # a rate that is too large does not
    assert costs[0.1][-1] < costs[0.003][-1]                                 # and a bigger safe rate gets further
    # the three ways of fitting agree on the exercise's example house (within a dollar)
    assert abs(ns["price_sklearn"] - ns["price_normal"]) < 1e-3
    assert abs(ns["price_gd"] - ns["price_normal"]) < 1.0
    assert np.isclose(ns["price_normal"], 293081.46, atol=0.01)              # the value stored in the notebook


def test_unseeded_randomness_is_flagged_and_seeded_is_not(tmp_path):
    bad = cn.static_problems(_nb(tmp_path, "import numpy as np\nx = np.random.rand(3)", name="u.ipynb"))
    assert any("never seeds" in m for m in bad)
    ok = cn.static_problems(_nb(tmp_path, "import numpy as np\nnp.random.seed(0)\nx = np.random.rand(3)", name="s.ipynb"))
    assert ok == []
    assert cn.static_problems(_nb(tmp_path, "x = 1", name="n.ipynb")) == []


def test_ex5_random_start_repeats_between_runs():
    pytest.importorskip("scipy")
    first, second = {}, {}
    assert cn.run_notebook(cn.ROOT / "ex5.ipynb", first) == []
    assert cn.run_notebook(cn.ROOT / "ex5.ipynb", second) == []
    import numpy as np
    assert np.array_equal(first["mytheta"], second["mytheta"])


def test_nbformat_45_needs_unique_cell_ids(tmp_path):
    def nb45(ids):
        cells = [{"cell_type": "markdown", "metadata": {}, "source": "x", **({"id": i} if i else {})} for i in ids]
        p = tmp_path / "n45.ipynb"
        p.write_text(json.dumps({"nbformat": 4, "nbformat_minor": 5,
                                 "metadata": {"kernelspec": {"name": "python3"}}, "cells": cells}))
        return cn.static_problems(p)
    assert nb45(["a", "b"]) == []
    assert "no id" in nb45(["a", None])[0]
    assert "duplicate cell ids" in nb45(["a", "a"])[0]


def test_repository_is_consistent():
    assert cn.repo_problems() == []


def test_repo_problems_reports_drift(tmp_path):
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    for name in ("ex1.ipynb", "ex1b.ipynb"):
        _nb(tmp_path, "x = 1", name=name)
    _nb(tmp_path, "x = 1", name="CoolProp_Pro_Showcase.ipynb")        # not a course notebook: ignored
    (tmp_path / ".github" / "workflows" / "coursera-ml.yml").write_text("matrix: ex1.ipynb")
    (tmp_path / "COURSERA_ML.md").write_text("ex1.ipynb and ex1b.ipynb")
    index = {"nbformat": 4, "nbformat_minor": 0, "metadata": {}, "cells": [
        {"cell_type": "markdown", "metadata": {}, "source": "[a](ex1.ipynb) [b](ex9.ipynb)"}]}
    (tmp_path / "index.ipynb").write_text(json.dumps(index))
    out = "\n".join(cn.repo_problems(tmp_path))
    assert "ex1b.ipynb is not in the CI workflow" in out and "ex9.ipynb" in out
    assert "not in the README" not in out and "CoolProp_Pro_Showcase" not in out


def test_stored_error_output_is_reported(tmp_path):
    p = _nb(tmp_path, "x = 1")
    nb = json.loads(p.read_text())
    nb["cells"][0]["outputs"] = [{"output_type": "error", "ename": "ValueError", "evalue": "bad", "traceback": []}]
    p.write_text(json.dumps(nb))
    assert any("stored error output (ValueError)" in m for m in cn.static_problems(p))


def test_json_report_is_valid_and_matches_the_exit_code(capsys):
    capsys.readouterr()
    code = cn.main(["ex1", "--json"])
    out = json.loads(capsys.readouterr().out)           # nothing but JSON on stdout
    assert code == 0 and out["ok"] is True and out["passed"] == out["total"] == 1
    assert out["notebooks"][0]["path"] == "ex1.ipynb" and out["notebooks"][0]["seconds"] is None
    assert "repository" not in out                       # a pattern skips the repository checks


def test_json_report_lists_problems_and_timings_for_a_run(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cn, "ROOT", tmp_path)
    _nb(tmp_path, "x = 1", name="ex1.ipynb")          # only course-named notebooks are checked
    capsys.readouterr()
    assert cn.main(["--run", "--timings", "--json"]) in (0, 1)
    out = json.loads(capsys.readouterr().out)
    assert out["notebooks"][0]["seconds"] is not None
