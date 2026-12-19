"""Direct tests for public helpers that were only exercised indirectly (0.32.0). Toy backend, so these check
shapes, files and bookkeeping, not real-fluid numbers."""
import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

import coolprop_export as ex
import coolprop_plots as plots
import coolprop_pro as cp
import fake_coolprop


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fake_coolprop.install(monkeypatch)


def _cycle():
    return cp.vapor_compression_cycle("Toy", 263.0, 313.0, superheat=5, subcool=3, eta_isentropic=0.7)


def test_cycle_path_has_four_connected_processes():
    c = _cycle()
    path = cp.cycle_path("Toy", c, n=15)
    assert list(path) == ["compressor", "condenser", "valve", "evaporator"]
    for seg in path.values():
        assert set(seg) == {"h", "P", "T", "s"} and all(len(v) == 15 for v in seg.values())
    assert path["compressor"]["h"][0] == pytest.approx(c.states[1]["h"])
    assert path["compressor"]["h"][-1] == pytest.approx(c.states[2]["h"])
    assert path["condenser"]["h"][-1] == pytest.approx(c.states[3]["h"])         # ends where the valve starts
    assert path["valve"]["h"][-1] == pytest.approx(c.states[4]["h"])
    assert np.allclose(path["condenser"]["P"], c.p_cond) and np.allclose(path["evaporator"]["P"], c.p_evap)


def test_apply_dark_theme_sets_dark_defaults_and_is_repeatable():
    import matplotlib.pyplot as plt
    plots.apply_dark_theme()
    first = {k: plt.rcParams[k] for k in ("figure.facecolor", "axes.facecolor", "text.color")}
    plots.apply_dark_theme()
    assert {k: plt.rcParams[k] for k in first} == first
    assert first["figure.facecolor"] != first["text.color"]                       # background differs from text colour
    plt.rcdefaults()


def test_save_all_writes_three_pngs(tmp_path):
    import os
    out = plots.save_all("Toy", _cycle(), outdir=str(tmp_path / "figs"))
    assert [os.path.basename(p) for p in out] == ["Toy_dashboard.png", "Toy_cop_surface.png", "Toy_density_surface.png"]
    assert all(os.path.getsize(p) > 1000 for p in out)


def test_cycle_summary_units_and_values():
    c = _cycle()
    t = ex.cycle_summary(c).set_index("quantity")
    assert list(t.columns) == ["value", "unit"]
    assert t.loc["COP", "value"] == pytest.approx(c.COP)
    assert t.loc["Evaporating pressure", "unit"] == "bar" and t.loc["Evaporating pressure", "value"] == pytest.approx(c.p_evap / 1e5)
    assert t.loc["Discharge temperature", "value"] == pytest.approx(c.t_discharge - 273.15)
    assert t.loc["Refrigeration effect", "value"] == pytest.approx(c.q_evap / 1e3)


def test_write_excel_and_pdf_directly(tmp_path):
    import pandas as pd
    c = _cycle()
    sweep = cp.sweep("Toy", "t_cond", [305.0, 310.0, 315.0], t_evap=263.0)
    x = ex.write_excel(tmp_path / "a.xlsx", c, {"sweep: t_cond/1": sweep})        # characters Excel forbids in sheet names
    sheets = pd.ExcelFile(x).sheet_names
    assert sheets[:2] == ["Cycle", "Report"] and len(sheets) == 3 and all(len(s) <= 31 and "/" not in s for s in sheets)
    p = ex.write_pdf(tmp_path / "a.pdf", c, {"sweep": sweep}, title="T <&> check")  # markup characters are escaped
    assert p.read_bytes().startswith(b"%PDF")
    with pytest.raises(ValueError):
        ex.export(tmp_path / "a.txt", c)


def test_version_flag_prints_the_package_version(capsys):
    import coolprop_seasonal as ss
    for mod in (cp, ss, ex):
        with pytest.raises(SystemExit) as exc:
            mod.main(["--version"])
        assert exc.value.code == 0
        assert f"coolprop-pro {cp.__version__}" in capsys.readouterr().out


def test_cycle_to_dict_is_json_safe_and_cli_json_matches(capsys):
    import json
    d = cp.cycle_to_dict(_cycle())
    json.dumps(d, allow_nan=False)                      # no NaN or inf leaks into the JSON
    assert d["fluid"] == "Toy" and d["COP"] > 0 and d["q_evap"] > 0
    nan_cycle = _cycle()
    nan_cycle.t_discharge = float("nan")
    assert cp.cycle_to_dict(nan_cycle)["t_discharge"] is None
    capsys.readouterr()
    assert cp.main(["cycle", "Toy", "--te", "-10", "--tc", "40", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["fluid"] == "Toy" and out["COP"] > 0 and set(out) == set(d)
