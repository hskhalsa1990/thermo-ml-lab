"""Tests for coolprop_seasonal (0.24.0). Arithmetic and plumbing on the toy backend only."""
import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

import coolprop_pro as cp
import coolprop_seasonal as ss
import fake_coolprop


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fake_coolprop.install(monkeypatch)


BINS = [(290.0, 2000, 0.5), (300.0, 3000, 0.8), (308.0, 500, 1.0)]


def test_bins_from_hourly_counts_hours_and_mean_load():
    b = ss.bins_from_hourly([280, 281, 290, 291, 291.5], loads=[0.2, 0.4, 1, 1, 0.5], width=5)
    assert sum(h for _, h, _ in b) == 5
    assert b[0][1] == 2 and b[0][2] == pytest.approx(0.3)
    with pytest.raises(ValueError):
        ss.bins_from_hourly([])
    with pytest.raises(ValueError):
        ss.bins_from_hourly([280], loads=[1.5])


def test_full_load_bin_matches_cycle_cop():
    df = ss.seasonal_performance("Toy", [(300.0, 100, 1.0)], 263.0, 10.0, approach=10.0, eta_isentropic=0.7)
    cyc = cp.vapor_compression_cycle("Toy", 263.0, 310.0, eta_isentropic=0.7)
    assert df.attrs["seasonal_cop"] == pytest.approx(cyc.COP * 0.92, rel=1e-9)  # motor efficiency


def test_cycling_loss_lowers_seasonal_cop_and_cd_zero_is_ideal():
    a = ss.seasonal_performance("Toy", BINS, 263.0, 20.0, cd=0.0)
    b = ss.seasonal_performance("Toy", BINS, 263.0, 20.0, cd=0.3)
    assert b.attrs["seasonal_cop"] < a.attrs["seasonal_cop"]
    assert a.attrs["cooling_kwh"] == pytest.approx(20 * (2000 * 0.5 + 3000 * 0.8 + 500 * 1.0))


def test_head_pressure_floor_and_energy_shares():
    free = ss.seasonal_performance("Toy", BINS, 263.0, 20.0)
    held = ss.seasonal_performance("Toy", BINS, 263.0, 20.0, t_cond_min=310.0)
    assert held.attrs["seasonal_cop"] < free.attrs["seasonal_cop"]
    assert free.drop(index="TOTAL")["share_of_energy"].sum() == pytest.approx(1.0)
    assert (held.drop(index="TOTAL")["t_cond_C"] >= 310.0 - 273.15 - 1e-9).all()


def test_cost_report_plot_and_zero_load():
    df = ss.seasonal_performance("Toy", BINS + [(310.0, 10, 0.0)], 263.0, 20.0, price_per_kwh=0.2)
    assert df.attrs["cost_per_year"] == pytest.approx(df.attrs["electric_kwh"] * 0.2)
    assert "seasonal COP" in ss.seasonal_report(df)
    assert ss.plot_seasonal(df) is not None


def test_validation():
    for kw in (dict(design_kw=0), dict(cd=1.0), dict(approach=-1), dict(price_per_kwh=-1)):
        args = dict(design_kw=10.0)
        args.update(kw)
        with pytest.raises(ValueError):
            ss.seasonal_performance("Toy", BINS, 263.0, **args)
    with pytest.raises(ValueError):
        ss.seasonal_performance("Toy", [], 263.0, 10.0)
    with pytest.raises(ValueError):
        ss.seasonal_performance("Toy", [(300.0, 10, 1.2)], 263.0, 10.0)


def test_cli(capsys):
    assert ss.main(["Toy", "--te", "-10", "--kw", "20", "--bins", "17:2000:0.5,27:3000:0.8", "--price", "0.2"]) == 0
    assert "seasonal COP" in capsys.readouterr().out
    assert ss.main(["Toy", "--te", "-10", "--kw", "20", "--bins", "17:2000:1.5"]) == 1


def test_parse_bins_and_seasonal_view():
    import coolprop_app as app
    assert app.parse_bins("10:100:0.5\n20:200:1") == [(283.15, 100.0, 0.5), (293.15, 200.0, 1.0)]
    for bad in ("", "10:100", "a:b:c"):
        with pytest.raises(ValueError):
            app.parse_bins(bad)
    out = app.seasonal_view("Toy", -10.0, 20.0, "17:2000:0.5,27:3000:0.8", price_per_kwh=0.2)
    assert "seasonal COP" in out["title"] and "TOTAL" in out["table"].index and out["figure"] is not None


def test_export_seasonal_sheet(tmp_path):
    import coolprop_export as ex
    out = tmp_path / "s.xlsx"
    assert ex.main(["--fluid", "Toy", "--t-evap", "-10", "--t-cond", "40", "--seasonal-bins",
                    "17:2000:0.5,27:3000:0.8", "--kw", "20", "--out", str(out)]) == 0
    import pandas as pd
    assert "TOTAL" in pd.read_excel(out, sheet_name="seasonal")["bin"].astype(str).tolist()
    with pytest.raises(SystemExit):
        ex.main(["--fluid", "Toy", "--seasonal-bins", "17:2000:0.5", "--out", str(tmp_path / "x.xlsx")])


def test_seasonal_tewi_uses_bin_energy():
    df = ss.seasonal_performance("Toy", BINS, 263.0, 20.0)
    t = ss.seasonal_tewi(df, 10.0, 1300.0, 0.05, 15, 0.4, recovery_eff=0.9)
    ref = cp.tewi(10.0, 1300.0, 0.05, 15, df.attrs["electric_kwh"], 0.4, 0.9)
    assert t.total_kg_co2e == pytest.approx(ref.total_kg_co2e)
    assert t.indirect_kg_co2e == pytest.approx(df.attrs["electric_kwh"] * 15 * 0.4)


def test_compare_fluids_seasonal_sorted_with_tewi_and_failures():
    tab = ss.compare_fluids_seasonal(["Toy", "Toy2"], BINS, 263.0, 20.0, charges={"Toy": 10.0, "Toy2": 8.0},
                                     gwps={"Toy": 1300.0, "Toy2": 5.0}, grid_kg_co2_per_kwh=0.4)
    assert set(tab.index) == {"Toy", "Toy2"} and tab["seasonal_COP"].notna().all()
    assert tab["TEWI_t_CO2e"].notna().all() and (tab["direct_share"] >= 0).all()
    assert tab.loc["Toy", "TEWI_t_CO2e"] > tab.loc["Toy2", "TEWI_t_CO2e"]   # GWP 1300 vs 5, same toy energy
    # a bin hotter than the toy fluid's critical temperature fails that fluid with a note, not the table
    hot = ss.compare_fluids_seasonal(["Toy"], [(400.0, 10, 1.0)], 263.0, 20.0)
    assert np.isnan(hot.loc["Toy", "seasonal_COP"]) and "ValueError" in hot.loc["Toy", "note"]


def test_compare_fluids_seasonal_validation():
    with pytest.raises(ValueError):
        ss.compare_fluids_seasonal([], BINS, 263.0, 20.0)
    with pytest.raises(ValueError):
        ss.compare_fluids_seasonal(["Toy"], BINS, 263.0, 20.0, grid_kg_co2_per_kwh=0.4)
    miss = ss.compare_fluids_seasonal(["Toy"], BINS, 263.0, 20.0, charges={"Other": 1.0}, grid_kg_co2_per_kwh=0.4)
    assert "no charge given" in miss.loc["Toy", "note"]


def test_parse_charges_and_comparison_cli(capsys):
    assert ss.parse_charges("R134a:12, R32:9") == {"R134a": 12.0, "R32": 9.0}
    for bad in ("", "R134a", "R134a:x"):
        with pytest.raises(ValueError):
            ss.parse_charges(bad)
    base = ["--te", "-10", "--kw", "20", "--bins", "17:2000:0.5,27:3000:0.8"]
    assert ss.main(["Toy", "Toy2", *base, "--grid", "0.4", "--charges", "Toy:10,Toy2:8"]) == 0
    out = capsys.readouterr().out
    assert "Toy " in out and "TEWI" in out and "t CO2e" in out
    assert ss.main(["Toy", "Toy2", *base]) == 0               # ranking without TEWI
    assert "TEWI" not in capsys.readouterr().out
    assert ss.main(["Toy", *base, "--grid", "0.4"]) == 1       # grid without charges


def test_seasonal_view_with_several_fluids():
    import coolprop_app as app
    out = app.seasonal_view("Toy, Toy2", -10.0, 20.0, "17:2000:0.5,27:3000:0.8",
                            charges_text="Toy:10,Toy2:8", grid=0.4)
    assert out["title"] == "2 of 2 fluids feasible" and "TEWI_t_CO2e" in out["table"].columns
    assert "seasonal COP" in out["report"]


def test_showcase_notebook_seasonal_cells_run_on_the_toy_backend():
    import json
    from pathlib import Path
    nb = json.loads((Path(__file__).parent / "CoolProp_Pro_Showcase.ipynb").read_text(encoding="utf-8"))
    text = lambda c: c["source"] if isinstance(c["source"], str) else "".join(c["source"])   # both forms are valid nbformat
    ids = [c["id"] for c in nb["cells"]]
    assert len(ids) == len(set(ids))                                  # nbformat 4.5 needs unique cell ids
    for c in nb["cells"]:
        if c["cell_type"] == "code":                                  # every code cell at least compiles
            src = "\n".join(l for l in text(c).splitlines() if not l.lstrip().startswith("%"))
            compile(src, c["id"], "exec")
    ns = {"display": lambda *_: None}
    for cell in nb["cells"]:
        if cell["id"] in ("n26c", "n27c", "n28c", "n29c", "n30c", "n31c", "n32c", "n33c", "n34c", "n35c"):
            exec(text(cell), ns)
    assert ns["season"].attrs["seasonal_cop"] > 1 and len(ns["tab"]) == 3
    assert ns["life"]["total_pv"] > ns["life"]["capex"]
    assert list(ns["cmp"]["rank"]) == [1, 2, 3] and ns["saving"] > 0   # section 30 ranks three options
    assert ns["risk"]["prob_best"].sum() == pytest.approx(1.0)        # section 31 runs the simulation
    assert ns["emis"]["total_t"].min() > 0 and ns["risk_c"]["prob_best"].sum() == pytest.approx(1.0)   # sections 32, 33
    assert ns["sens"] and ns["sens"][0]["span"] >= ns["sens"][-1]["span"]        # section 34 ranks the inputs
    assert ns["cross"].attrs["cheapest_at_zero"] in ns["carbon_options"]            # section 35 finds the switch points
    assert ns["p_be"] > 0                                             # section 29 runs and finds a crossing
    import matplotlib.pyplot as plt
    plt.close("all")


def _weather(tmp_path, rows, header="temp_C,load"):
    f = tmp_path / "w.csv"
    f.write_text(header + "\n" + "\n".join(rows) + "\n")
    return f


def test_bins_from_csv_units_hours_and_load(tmp_path):
    f = _weather(tmp_path, ["10,0.2", "11,0.4", "30,1.0", "31,1.0", ",0.5"])      # last row has no temperature
    b = ss.bins_from_csv(f, load_col="load", width=5.0)
    assert sum(h for _, h, _ in b) == 4 and len(b) == 2
    assert b[0][0] == pytest.approx(283.65) and b[0][2] == pytest.approx(0.3)
    half = ss.bins_from_csv(f, load_col="load", width=5.0, hours_per_row=0.5)
    assert sum(h for _, h, _ in half) == pytest.approx(2.0)
    k = ss.bins_from_csv(_weather(tmp_path, ["283.15", "283.15"], "t"), temp_col="t", unit="K")
    f_ = ss.bins_from_csv(_weather(tmp_path, ["50", "50"], "t"), temp_col="t", unit="F")
    assert k[0][0] == pytest.approx(283.15) and f_[0][0] == pytest.approx(283.15)
    assert k[0][2] == 1.0                                                          # no load column: full load


def test_bins_from_csv_errors(tmp_path):
    f = _weather(tmp_path, ["10,0.2"])
    for kw in (dict(temp_col="nope"), dict(load_col="nope"), dict(unit="X"), dict(hours_per_row=0)):
        with pytest.raises(ValueError):
            ss.bins_from_csv(f, **kw)
    with pytest.raises(ValueError):
        ss.bins_from_csv(_weather(tmp_path, [",0.2"]))


def test_cli_weather_file(tmp_path, capsys):
    f = _weather(tmp_path, [f"{10 + i % 25},{0.3 + (i % 25) / 40}" for i in range(500)])
    base = ["Toy", "--te", "-10", "--kw", "20", "--weather", str(f), "--load-col", "load"]
    assert ss.main(base) == 0 and "seasonal COP" in capsys.readouterr().out
    assert ss.main(["Toy", "--te", "-10", "--kw", "20", "--weather", str(tmp_path / "missing.csv")]) == 1
    with pytest.raises(SystemExit):          # --bins and --weather are mutually exclusive
        ss.main(["Toy", "--te", "-10", "--kw", "20", "--weather", str(f), "--bins", "10:1:1"])


def test_upload_like_files_and_app_view_with_weather_bins():
    import io
    import coolprop_app as app
    f = io.StringIO("temp_C,load\n10,0.5\n20,0.7\n30,1.0\n31,1.0\n")
    assert ss.csv_columns(f) == ["temp_C", "load"]
    b1 = ss.bins_from_csv(f, load_col="load", width=5.0)
    b2 = ss.bins_from_csv(f, load_col="load", width=5.0)          # second read of the same object
    assert b1 == b2 and sum(h for _, h, _ in b1) == 4
    out = app.seasonal_view("Toy", -10.0, 20.0, "", bins=b1)       # the typed bins are ignored
    assert out["table"].attrs["seasonal_cop"] > 1
    assert "TOTAL" in out["table"].index


def test_json_output_is_valid_for_single_and_multi_fluid(capsys):
    import json
    base = ["--te", "-10", "--kw", "20", "--bins", "17:2000:0.5,27:3000:0.8", "--json"]
    capsys.readouterr()
    assert ss.main(["Toy", *base]) == 0
    one = json.loads(capsys.readouterr().out)
    assert one["summary"]["seasonal_cop"] > 0 and len(one["rows"]) >= 2
    assert ss.main(["Toy", "Toy2", *base, "--grid", "0.4", "--charges", "Toy:10,Toy2:8"]) == 0
    two = json.loads(capsys.readouterr().out)
    assert {r["fluid"] for r in two["rows"]} == {"Toy", "Toy2"}
