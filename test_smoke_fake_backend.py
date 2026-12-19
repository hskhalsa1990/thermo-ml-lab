"""Plumbing tests against a toy backend (fake_coolprop). These prove the code runs end to end,
not that the physics is right - see test_with_real_coolprop.py for that."""
import matplotlib

matplotlib.use("Agg")

import numpy as np
import pytest

import coolprop_pro as cp
import coolprop_plots as plots
import fake_coolprop


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fake_coolprop.install(monkeypatch)


def test_cycle_runs_and_balances():
    c = cp.vapor_compression_cycle("Toy", 263.0, 313.0, superheat=5, subcool=3, eta_isentropic=0.7)
    assert c.COP > 1
    assert c.q_cond == pytest.approx(c.q_evap + c.w_comp)  # first law
    assert 0 < c.second_law_efficiency < 1
    assert 0 <= c.states[4]["x"] <= 1
    assert list(c.table().index) == [1, 2, 3, 4]


def test_dome_compare_rankine():
    d = cp.saturation_dome("Toy", n=20)
    assert np.all(np.diff(d["P"]) > 0)
    df = cp.compare_fluids(["A", "B"], T=300, P=2e5)
    assert list(df.index) == ["A", "B"] and df["Tcrit_K"].notna().all()
    r = cp.rankine_cycle("Toy", p_boiler=2.0e6, p_cond=2.0e5)
    assert 0 < r.efficiency < 1


def test_plots_render():
    c = cp.vapor_compression_cycle("Toy", 263.0, 313.0)
    for fig in (plots.plot_ts_with_cycle("Toy", c), plots.plot_ph_with_cycle("Toy", c),
                plots.plot_density_surface("Toy", (200, 400), (1e4, 1e7), n=8),
                plots.plot_cop_surface("Toy", (255, 275), (300, 330), n=5),
                plots.plot_compare_bars(cp.compare_fluids(["A", "B"]), "Tcrit_K")):
        assert fig.axes


def test_new_cycle_fields():
    c = cp.vapor_compression_cycle("Toy", 263.0, 313.0, superheat=5, subcool=3)
    assert c.pressure_ratio == pytest.approx(c.p_cond / c.p_evap) and c.pressure_ratio > 1
    assert c.t_discharge == pytest.approx(c.states[2]["T"])
    assert c.vol_capacity > 0
    assert "COP" in cp.cycle_report(c)


def test_rejects_transcritical_and_bad_input():
    with pytest.raises(ValueError):
        cp.vapor_compression_cycle("Toy", 263.0, 400.0)      # above the toy critical temperature (380 K)
    with pytest.raises(ValueError):
        cp.vapor_compression_cycle("Toy", 263.0, 313.0, superheat=-1)


def test_rank_refrigerants_survives_bad_fluid():
    df = cp.rank_refrigerants(["A", "B"], 263.0, 313.0)
    assert list(df.index) == ["A", "B"] and df["COP"].notna().all()


def test_rankine_reheat_runs():
    r = cp.rankine_cycle("Toy", p_boiler=2.0e6, p_cond=2.0e5, p_reheat=6.0e5, t_turbine_in=370.0)
    assert sorted(r.states) == [1, 2, 3, 4, 5, 6] and 0 < r.efficiency < 1
    with pytest.raises(ValueError):
        cp.rankine_cycle("Toy", 2.0e6, 2.0e5, p_reheat=3.0e6)


def test_new_plots_and_gif(tmp_path):
    c = cp.vapor_compression_cycle("Toy", 263.0, 313.0)
    r = cp.rankine_cycle("Toy", p_boiler=2.0e6, p_cond=2.0e5)
    assert plots.plot_rankine_ts("Toy", r).axes
    assert plots.plot_cycle_dashboard("Toy", c).axes
    fig = plots.plot_cop_surface("Toy", (255, 275), (300, 330), n=5)
    out = plots.animate_rotation(fig, str(tmp_path / "r.gif"), frames=4)
    assert (tmp_path / "r.gif").stat().st_size > 0 and out.endswith(".gif")


def test_internal_heat_exchanger_cycle():
    base = cp.vapor_compression_cycle("Toy", 263.0, 313.0, superheat=5, subcool=3)
    c = cp.vapor_compression_cycle("Toy", 263.0, 313.0, superheat=5, subcool=3, ihx_eff=0.5)
    assert sorted(c.states) == [1, 2, 3, 4, 5, 6] and sorted(base.states) == [1, 2, 3, 4]
    assert c.states[1]["h"] > c.states[5]["h"] and c.states[3]["h"] < c.states[6]["h"]
    assert c.states[1]["h"] - c.states[5]["h"] == pytest.approx(c.states[6]["h"] - c.states[3]["h"])
    assert c.q_cond == pytest.approx(c.q_evap + c.w_comp)
    assert c.cop_heating == pytest.approx(c.COP + 1)
    with pytest.raises(ValueError):
        cp.vapor_compression_cycle("Toy", 263.0, 313.0, ihx_eff=1.0)
    assert plots.plot_ts_with_cycle("Toy", c).axes


def test_sweep_and_plot():
    df = cp.sweep("Toy", "t_cond", [305.0, 310.0, 315.0, 5000.0], t_evap=263.0)
    assert list(df.index) == [305.0, 310.0, 315.0, 5000.0]
    assert df["COP"].iloc[:3].is_monotonic_decreasing  # hotter condenser, lower COP
    assert np.isnan(df["COP"].iloc[3])                 # impossible point becomes NaN, no crash
    assert plots.plot_sweep(df).axes


def test_regen_cycle_and_exports(tmp_path):
    r = cp.rankine_regen_cycle("Toy", p_boiler=2.0e6, p_extract=6.0e5, p_cond=2.0e5, t_turbine_in=370.0)
    assert sorted(r.states) == [1, 2, 3, 4, 5, 6, 7] and 0 < r.states[6]["y"] < 1 and 0 < r.efficiency < 1
    assert plots.plot_rankine_ts("Toy", r).axes
    with pytest.raises(ValueError):
        cp.rankine_regen_cycle("Toy", 2.0e6, 3.0e6, 2.0e5)
    c = cp.vapor_compression_cycle("Toy", 263.0, 313.0)
    d = c.to_dict()
    assert d["COP"] == c.COP and set(d["states"]) == {"1", "2", "3", "4"}
    import json
    json.dumps(d)  # must be serialisable
    assert (tmp_path / "s.csv").exists() is False
    assert c.save_csv(str(tmp_path / "s.csv")) and (tmp_path / "s.csv").stat().st_size > 0


def test_sweep_rankine():
    df = cp.sweep_rankine("Toy", "p_boiler", [1.0e6, 2.0e6, 9.0e4], p_cond=2.0e5, t_turbine_in=370.0)
    assert df["efficiency"].iloc[:2].notna().all() and np.isnan(df["efficiency"].iloc[2])


def test_brayton_cycle_and_regen():
    kw = dict(fluid="Toy", p_low=2.0e5, p_high=8.0e5, t_in=300.0, t_turbine_in=600.0)
    b = cp.brayton_cycle(**kw)
    assert sorted(b.states) == [1, 2, 3, 4] and 0 < b.efficiency < 1 and b.pressure_ratio == pytest.approx(4.0)
    g = cp.brayton_cycle(regen_eff=0.7, **kw)
    assert sorted(g.states) == [1, 2, 3, 4, 5, 6] and g.efficiency > b.efficiency
    assert g.states[2]["h"] < g.states[5]["h"] <= g.states[4]["h"]
    assert g.states[5]["h"] - g.states[2]["h"] == pytest.approx(g.states[4]["h"] - g.states[6]["h"])
    assert plots.plot_brayton_ts("Toy", g).axes
    for bad in (dict(p_high=1.0e5), dict(t_turbine_in=290.0), dict(regen_eff=1.0)):
        with pytest.raises(ValueError):
            cp.brayton_cycle(**{**kw, **bad})


def test_transcritical_cycle_and_optimum():
    c = cp.transcritical_cycle("Toy", 263.0, 6.0e6, 330.0)
    assert sorted(c.states) == [1, 2, 3, 4] and c.COP > 0 and c.pressure_ratio > 1
    assert c.q_cond == pytest.approx(c.q_evap + c.w_comp)
    assert plots.plot_cycle_dashboard("Toy", c).axes
    p_best, df = cp.optimal_gas_cooler_pressure("Toy", 263.0, 330.0, n=7)
    assert df.index.min() * 1e5 <= p_best <= df.index.max() * 1e5 and df["COP"].max() == pytest.approx(
        df.loc[p_best / 1e5, "COP"])
    for bad in (dict(p_gas_cooler=3.0e6), dict(t_gc_out=250.0), dict(superheat=-1.0), dict(t_evap=390.0)):
        kw = dict(fluid="Toy", t_evap=263.0, p_gas_cooler=6.0e6, t_gc_out=330.0); kw.update(bad)
        with pytest.raises(ValueError):
            cp.transcritical_cycle(**kw)


def test_exergy_breakdown_balances():
    kw = dict(superheat=5, subcool=3)
    for ihx in (0.0, 0.5):
        c = cp.vapor_compression_cycle("Toy", 263.0, 313.0, ihx_eff=ihx, **kw)
        ex = cp.exergy_analysis(c, t0=303.0, t_cold=268.0)
        total = ex.table["destruction_kJ_kg"].sum() * 1e3
        assert total == pytest.approx(c.w_comp - ex.w_min, rel=1e-9)     # exergy balance closes
        assert ex.efficiency == pytest.approx(ex.w_min / c.w_comp)
        assert ex.table["share_percent"].sum() == pytest.approx(100.0)
        assert len(ex.table) == 4
    assert "IHX" in ex.table.index[2]
    assert plots.plot_exergy_bars(ex).axes
    t = cp.transcritical_cycle("Toy", 263.0, 6.0e6, 330.0)
    ext = cp.exergy_analysis(t, t0=303.0)
    assert ext.table["destruction_kJ_kg"].sum() * 1e3 == pytest.approx(t.w_comp - ext.w_min, rel=1e-9)
    with pytest.raises(ValueError):
        cp.exergy_analysis(c, t0=303.0, t_cold=310.0)


def test_two_stage_cycle_balances_and_scan():
    r = cp.two_stage_cycle("Toy", 263.0, 313.0, superheat=3, subcool=2)
    assert sorted(r.states) == list(range(1, 9)) and 0 < r.flash_quality < 1
    assert r.states[2]["P"] == pytest.approx(r.p_inter) and 263.0 < r.t_discharge
    x = r.flash_quality
    q_cond = (r.states[4]["h"] - r.states[5]["h"]) / (1 - x)
    assert q_cond == pytest.approx(r.q_evap + r.w_total, rel=1e-9)      # first law closes
    assert r.states[8]["h"] == r.states[7]["h"]
    assert plots.plot_two_stage_ts("Toy", r).axes
    p_best, df = cp.optimal_intermediate_pressure("Toy", 263.0, 313.0, n=9)
    assert df["COP"].max() == pytest.approx(df.loc[p_best / 1e5, "COP"])
    with pytest.raises(ValueError):
        cp.two_stage_cycle("Toy", 263.0, 313.0, p_inter=1.0e3)          # below evaporating pressure
    with pytest.raises(ValueError):
        cp.two_stage_cycle("Toy", 263.0, 400.0)                         # above critical


def test_orc_cycle_with_and_without_recuperator():
    kw = dict(fluid="Toy", p_boiler=2.0e6, p_cond=2.0e5, t_turbine_in=450.0)
    plain = cp.orc_cycle(**kw)
    assert sorted(plain.states) == [1, 2, 3, 4] and 0 < plain.efficiency < 1
    rec = cp.orc_cycle(recup_eff=0.8, **kw)
    assert sorted(rec.states) == [1, 2, 3, 4, 5, 6] and rec.efficiency > plain.efficiency
    st = rec.states
    assert st[3]["h"] - st[2]["h"] == pytest.approx(st[5]["h"] - st[6]["h"])    # recuperator balance
    assert rec.q_in == pytest.approx(st[4]["h"] - st[3]["h"])
    assert plots.plot_rankine_ts("Toy", rec).axes
    for bad in (dict(recup_eff=1.0), dict(p_cond=3.0e6), dict(eta_pump=0.0)):
        with pytest.raises(ValueError):
            cp.orc_cycle(**{**kw, **bad})


def test_app_run_cycle_every_kind():
    import coolprop_app as app
    cases = {
        "vapor": dict(t_evap=263.0, t_cond=313.0, superheat=3, subcool=2, ihx_eff=0.5),
        "transcritical": dict(t_evap=263.0, t_gc_out=330.0, p_gas_cooler=6.0e6),
        "two_stage": dict(t_evap=263.0, t_cond=313.0, superheat=3, subcool=2),
        "rankine": dict(p_boiler=2.0e6, p_cond=2.0e5, t_turbine_in=370.0),
        "orc": dict(p_boiler=2.0e6, p_cond=2.0e5, t_turbine_in=450.0, recup_eff=0.8),
        "brayton": dict(p_low=2.0e5, p_high=8.0e5, t_in=300.0, t_turbine_in=600.0, regen_eff=0.7),
        "engine": dict(r=9.0, variant="otto", t_max=2000.0),
        "rank": dict(fluids=["A", "B"], t_evap=263.0, t_cond=313.0),
        "ejector": dict(t_evap=255.0, t_cond=330.0),
        "economizer": dict(t_evap=255.0, t_cond=330.0, dt_sub=5.0),
        "cascade": dict(fluid_high="Toy", t_evap=255.0, t_cond=330.0, t_inter=290.0),
        "mixture": dict(components=["A", "B"], fractions=[0.4, 0.6], t_evap_dew=263.0, t_cond_dew=313.0,
                        superheat=3, subcool=2),
        "absorption": dict(q_evap_kw=100.0, t_gen=363.15, t_amb=303.15, t_evap=280.15),
    }
    assert set(cases) == set(app.KINDS) - {"compare", "seasonal", "options"}   # covered by compare_view / seasonal_view / options_view tests
    for kind, p in cases.items():
        res = app.run_cycle(kind, "Toy", **p)
        assert res["title"] and res["metrics"] and res["figure"].axes and res["table"] is not None, kind
    for variant, extra in (("reheat", 6.0e5), ("regen", 6.0e5)):
        r = app.run_cycle("rankine", "Toy", p_boiler=2.0e6, p_cond=2.0e5, t_turbine_in=370.0,
                          variant=variant, p_mid=extra)
        assert "Efficiency" in r["metrics"]
    assert app.run_cycle("two_stage", "Toy", t_evap=263.0, t_cond=313.0)["metrics"]["Gain"]   # optimises p_inter
    with pytest.raises(ValueError):
        app.run_cycle("nope", "Toy")
    with pytest.raises(ValueError):
        app.run_cycle("rankine", "Toy", p_boiler=2.0e6, p_cond=2.0e5, variant="weird")


def test_self_check_machinery(capsys=None):
    def good():
        return "fine"

    def bad():
        raise AssertionError("out of range")

    def crash():
        raise RuntimeError("boom")

    res = cp.self_check([("good", good), ("bad", bad), ("crash", crash)], verbose=False)
    assert [(n, ok) for n, ok, _ in res] == [("good", True), ("bad", False), ("crash", False)]
    assert "out of range" in res[1][2] and "RuntimeError" in res[2][2]
    names = [n for n, _ in cp.default_checks()]
    assert len(names) == 15 and len(set(names)) == 15
    # the default checks name real fluids, which the toy backend does not know: they must fail cleanly
    out = cp.self_check(verbose=False)
    assert len(out) == 15 and all(isinstance(ok, bool) for _, ok, _ in out)
    assert cp.main(["selfcheck"]) in (0, 1)


def test_engine_plot_and_cli():
    res = cp.air_standard_cycle(16.0, 300.0, 101325.0, rp=1.5, rc=1.3)
    assert plots.plot_air_standard_pv(res).axes
    assert cp.main(["engine", "otto", "--r", "9", "--tmax", "2000"]) == 0
    assert cp.main(["engine", "dual", "--r", "16", "--rp", "1.5", "--rc", "1.3"]) == 0
    assert cp.main(["engine", "diesel", "--r", "18"]) == 1      # --tmax missing -> clean error, not a crash


def test_size_plant_refrigeration_and_power():
    c = cp.vapor_compression_cycle("Toy", 263.0, 313.0, superheat=3, subcool=2)
    d = cp.size_plant(c, 10.0, eta_vol=0.8, eta_motor=0.9, hours_per_year=4000, price_per_kwh=0.2)
    assert d["mass_flow_kg_s"] == pytest.approx(10e3 / c.q_evap)
    assert d["compressor_shaft_kW"] == pytest.approx(10.0 / c.COP)                # COP = Q / W
    assert d["electrical_kW"] == pytest.approx(d["compressor_shaft_kW"] / 0.9)
    assert d["heat_rejected_kW"] == pytest.approx(10.0 + d["compressor_shaft_kW"])
    assert d["displacement_m3_h"] == pytest.approx(d["suction_flow_m3_h"] / 0.8)
    assert d["cost_per_year"] == pytest.approx(d["electrical_kW"] * 4000 * 0.2)
    ts = cp.size_plant(cp.two_stage_cycle("Toy", 263.0, 313.0), 10.0)
    assert ts["compressor_shaft_kW"] > 0 and ts["suction_flow_m3_h"] != ts["suction_flow_m3_h"]   # NaN, not a guess
    r = cp.rankine_cycle("Toy", 2.0e6, 2.0e5, t_turbine_in=370.0)
    p = cp.size_plant(r, 100.0)
    assert p["heat_input_kW"] * r.efficiency == pytest.approx(100.0)
    assert p["heat_rejected_kW"] == pytest.approx(p["heat_input_kW"] - 100.0)
    b = cp.brayton_cycle("Toy", p_low=2.0e5, p_high=8.0e5, t_in=300.0, t_turbine_in=600.0)
    assert cp.size_plant(b, 50.0)["mass_flow_kg_s"] == pytest.approx(50e3 / b.w_net)
    for bad in (dict(duty_kw=0.0), dict(duty_kw=5.0, eta_vol=1.5), dict(duty_kw=5.0, eta_motor=0.0)):
        with pytest.raises(ValueError):
            cp.size_plant(c, **bad)
    with pytest.raises(TypeError):
        cp.size_plant("not a cycle", 5.0)


def test_ranking_plots_and_multi_fluid_surface(tmp_path):
    df = cp.rank_refrigerants(["A", "B", "C"], 263.0, 313.0, superheat=3, subcool=2)
    assert plots.plot_rank_bars(df).axes and plots.plot_rank_bubble(df).axes
    assert plots.plot_rank_bars(df, "pressure_ratio").axes
    fig = plots.plot_multi_fluid_surface(["A", "B"], (255.0, 275.0), (300.0, 330.0), n=5)
    ax = fig.axes[0]
    assert len(ax.collections) == 2                      # one surface per fluid
    out = plots.animate_rotation(fig, str(tmp_path / "multi.gif"), frames=3)
    assert (tmp_path / "multi.gif").stat().st_size > 0 and out.endswith(".gif")
    with pytest.raises(ValueError):
        plots.plot_multi_fluid_surface([], (255.0, 275.0), (300.0, 330.0))


def test_app_engine_rank_sizing_exergy():
    import coolprop_app as app
    d = app.run_cycle("engine", variant="diesel", r=18.0, t_max=1800.0)
    assert d["result"].kind == "diesel" and d["figure"].axes
    assert app.run_cycle("engine", variant="dual", r=16.0, rp=1.5, rc=1.3)["result"].kind == "dual"
    rk = app.run_cycle("rank", fluids=["A", " B ", ""], t_evap=263.0, t_cond=313.0)
    assert rk["metrics"]["Fluids ranked"] == "2 of 2" and list(rk["table"].index) == list(rk["result"].index)
    v = app.run_cycle("vapor", "Toy", t_evap=263.0, t_cond=313.0, superheat=3, subcool=2,
                      duty_kw=10.0, t0=303.0, t_cold=268.0)
    assert v["sizing"]["compressor_shaft_kW"] == pytest.approx(10.0 / v["result"].COP)
    assert 0 < v["exergy"].efficiency < 1 and v["exergy_figure"].axes
    r = app.run_cycle("rankine", "Toy", p_boiler=2.0e6, p_cond=2.0e5, t_turbine_in=370.0, duty_kw=100.0)
    assert r["sizing"]["heat_input_kW"] > 100.0
    for bad in (dict(kind="engine", variant="otto", r=9.0, t_max=2000.0, duty_kw=5.0),   # sizing needs a cycle
                dict(kind="rankine", fluid="Toy", p_boiler=2.0e6, p_cond=2.0e5, t0=303.0),  # exergy needs refrigeration
                dict(kind="rank", fluids=[], t_evap=263.0, t_cond=313.0),
                dict(kind="engine", variant="weird", r=9.0, t_max=2000.0)):
        with pytest.raises(ValueError):
            app.run_cycle(**bad)


# ---- 0.16.0 plumbing: cascade and mixture on the toy fluid
def test_cascade_runs_and_balances():
    r = cp.cascade_cycle("Toy", "Toy", 255.0, 330.0, dt_hx=5.0)
    assert r.w_total == pytest.approx(r.w_low + r.w_high)
    assert r.mass_ratio == pytest.approx(r.low.q_cond / r.high.q_evap)        # cascade HX energy balance
    assert 0 < r.COP < r.COP_carnot and 0 < r.second_law_efficiency < 1
    assert r.low.p_cond == pytest.approx(r.high.p_evap * (r.low.p_cond / r.high.p_evap))
    assert set(r.table().index.get_level_values("loop")) == {"low", "high"}
    assert "COP" in r.to_dict()


def test_cascade_rejects_bad_input():
    with pytest.raises(ValueError):
        cp.cascade_cycle("Toy", "Toy", 255.0, 330.0, dt_hx=-1)
    with pytest.raises(ValueError):
        cp.cascade_cycle("Toy", "Toy", 330.0, 255.0)
    with pytest.raises(ValueError):
        cp.cascade_cycle("Toy", "Toy", 255.0, 330.0, t_inter=250.0)       # below the evaporator


def test_optimal_cascade_temperature():
    t_best, df = cp.optimal_cascade_temperature("Toy", "Toy", 255.0, 330.0, n=9)
    assert df.index.min() <= t_best <= df.index.max()
    assert df["COP"].max() == pytest.approx(df.loc[t_best, "COP"])


def test_size_plant_cascade_and_mixture():
    r = cp.cascade_cycle("Toy", "Toy", 255.0, 330.0)
    s = cp.size_plant(r, 10.0)
    assert s["heat_rejected_kW"] == pytest.approx(10.0 + s["compressor_shaft_kW"])
    assert s["mass_flow_high_loop_kg_s"] == pytest.approx(s["mass_flow_kg_s"] * r.mass_ratio)
    m = cp.mixture_cycle(["A", "B"], [0.4, 0.6], 263.0, 313.0, superheat=3, subcool=2)
    assert cp.size_plant(m, 10.0)["mass_flow_kg_s"] > 0


def test_mixture_cycle_on_toy():
    m = cp.mixture_cycle(["A", "B"], [0.4, 0.6], 263.0, 313.0, superheat=3, subcool=2)
    assert m.q_cond == pytest.approx(m.q_evap + m.w_comp)                     # first law
    assert m.glide_evap == pytest.approx(0.0, abs=1e-9)                       # toy fluid is pure
    assert 0 < m.COP < m.cop_lorenz and m.COP_carnot == m.cop_lorenz
    assert m.fluid == "A[0.4]&B[0.6]" and sum(m.fractions) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        cp.mixture_cycle(["A", "B"], [0.4, 0.6], 313.0, 263.0)


def test_cli_new_commands(capsys):
    assert cp.main(["absorption", "--kw", "100", "--tgen", "90", "--tamb", "30", "--te", "7"]) == 0
    assert "driving heat" in capsys.readouterr().out
    assert cp.main(["cascade", "Toy", "Toy", "--te", "-18", "--tc", "57", "--kw", "10"]) == 0
    assert "cascade" in capsys.readouterr().out
    assert cp.main(["mixture", "A", "B", "--x", "0.4", "0.6", "--te", "-10", "--tc", "40"]) == 0
    assert "Lorenz" in capsys.readouterr().out


def test_app_new_kinds_extras():
    import coolprop_app as app
    c = app.run_cycle("cascade", "Toy", fluid_high="Toy", t_evap=255.0, t_cond=330.0, duty_kw=10.0)  # optimises t_inter
    assert c["sweep"] is not None and c["sweep"]["COP"].notna().any()
    assert c["sizing"]["mass_flow_high_loop_kg_s"] > 0 and "Cascade temperature" in c["metrics"]
    m = app.run_cycle("mixture", components=["A", "B"], fractions=[0.4, 0.6], t_evap_dew=263.0, t_cond_dew=313.0,
                      duty_kw=10.0, t0=303.0, t_cold=268.0)
    assert m["sizing"]["compressor_shaft_kW"] > 0 and 0 < m["exergy"].efficiency < 1
    a = app.run_cycle("absorption", q_evap_kw=100.0, t_gen=363.15, t_amb=303.15, t_evap=280.15, cop=0.7)
    assert a["result"].cop == pytest.approx(0.7) and a["table"].loc["cooling", "kW"] == pytest.approx(100.0)
    for bad in (dict(kind="absorption", q_evap_kw=100.0, t_gen=363.15, t_amb=303.15, t_evap=280.15, duty_kw=5.0),
                dict(kind="cascade", fluid="Toy", fluid_high="Toy", t_evap=255.0, t_cond=330.0, t0=303.0)):
        with pytest.raises(ValueError):
            app.run_cycle(**bad)


def test_new_plots_draw():
    import coolprop_plots as plots
    r = cp.cascade_cycle("Toy", "Toy", 255.0, 330.0)
    assert len(plots.plot_cascade_ph(r).axes) == 2
    _, df = cp.optimal_cascade_temperature("Toy", "Toy", 255.0, 330.0, n=7)
    assert plots.plot_cascade_sweep(df).axes
    m = cp.mixture_cycle(["A", "B"], [0.4, 0.6], 263.0, 313.0)
    assert plots.plot_mixture_glide(m).axes
    assert plots.plot_absorption_flows(cp.absorption_chiller(50.0, 363.15, 303.15, 280.15)).axes


# ---- 0.16.0 edge cases
def test_cascade_edge_cases():
    r0 = cp.cascade_cycle("Toy", "Toy", 255.0, 330.0, dt_hx=0.0)               # zero approach is allowed
    r10 = cp.cascade_cycle("Toy", "Toy", 255.0, 330.0, dt_hx=10.0)
    assert r0.COP >= r10.COP                                                    # a bigger approach costs COP
    with pytest.raises(ValueError):
        cp.optimal_cascade_temperature("Toy", "Toy", 255.0, 330.0, n=2)
    with pytest.raises(ValueError):
        cp.optimal_cascade_temperature("Toy", "Toy", 300.0, 304.0)              # too close for two loops
    with pytest.raises(ValueError):
        cp.cascade_cycle("Toy", "Toy", 255.0, 330.0, t_inter=400.0)             # above the condenser


def test_absorption_edge_cases():
    lim = cp.absorption_cop_max(363.15, 303.15, 280.15)
    assert cp.absorption_chiller(10.0, 363.15, 303.15, 280.15, eta_ii=1.0).cop == pytest.approx(lim)
    with pytest.raises(ValueError):
        cp.absorption_chiller(10.0, 363.15, 303.15, 280.15, eta_ii=1.2)
    with pytest.raises(ValueError):
        cp.absorption_chiller(10.0, 363.15, 303.15, 280.15, cop=0.0)
    hot = cp.absorption_chiller(10.0, 393.15, 303.15, 280.15, eta_ii=0.35)      # hotter driving heat raises the limit
    assert hot.cop_max > lim


def test_mixture_edge_cases():
    a = cp.mixture_cycle(["A", "B"], [1, 1], 263.0, 313.0)                      # unnormalised input
    assert a.fractions == [0.5, 0.5]
    with pytest.raises(ValueError):
        cp.mixture_cycle(["A", "B"], [0.5, 0.5], 263.0, 313.0, superheat=-1)
    with pytest.raises(ValueError):
        cp.mixture_cycle(["A", "B"], [0.5, 0.5], 263.0, 313.0, eta_isentropic=1.5)
    with pytest.raises(ValueError):
        cp.mixture_cycle(["A"], [1.0], 263.0, 313.0)


# ---- 0.17.0: closed economiser
def test_economizer_energy_balances():
    r = cp.economizer_cycle("Toy", 255.0, 330.0, superheat=3, subcool=2, dt_sub=5.0)
    s = r.states
    # subcooler: injected stream heating equals main-stream liquid cooling
    assert r.inj_ratio * (s[7]["h"] - s[6]["h"]) == pytest.approx(s[5]["h"] - s[8]["h"])
    # mixing at the injection port conserves enthalpy
    assert (1 + r.inj_ratio) * s[3]["h"] == pytest.approx(s[2]["h"] + r.inj_ratio * s[7]["h"])
    assert r.q_evap == pytest.approx(s[1]["h"] - s[8]["h"]) and r.COP == pytest.approx(r.q_evap / r.w_total)
    assert 0 < r.inj_ratio < 1 and s[8]["T"] == pytest.approx(s[6]["T"] + 5.0)
    assert r.table().shape[0] == 9 and "COP" in r.to_dict()


def test_economizer_rejects_bad_input():
    with pytest.raises(ValueError):
        cp.economizer_cycle("Toy", 255.0, 330.0, dt_sub=-1)
    p_e = cp._ps()("P", "T", 255.0, "Q", 1, "Toy")
    with pytest.raises(ValueError):
        cp.economizer_cycle("Toy", 255.0, 330.0, p_inter=p_e * 0.5)             # below the evaporator
    with pytest.raises(ValueError):
        cp.economizer_cycle("Toy", 255.0, 330.0, dt_sub=500.0)                  # approach too large to subcool


def test_optimal_economizer_pressure_and_sizing():
    p_best, df = cp.optimal_economizer_pressure("Toy", 255.0, 330.0, n=9)
    assert df["COP"].max() == pytest.approx(df.loc[p_best / 1e5, "COP"])
    with pytest.raises(ValueError):
        cp.optimal_economizer_pressure("Toy", 255.0, 330.0, n=2)
    r = cp.economizer_cycle("Toy", 255.0, 330.0, p_best)
    s = cp.size_plant(r, 10.0)
    assert s["mass_flow_injection_kg_s"] == pytest.approx(s["mass_flow_kg_s"] * r.inj_ratio)
    assert s["displacement_m3_h"] > 0 and s["heat_rejected_kW"] == pytest.approx(10.0 + s["compressor_shaft_kW"])


def test_economizer_app_plot_cli(capsys):
    import coolprop_app as app
    import coolprop_plots as plots
    a = app.run_cycle("economizer", "Toy", t_evap=255.0, t_cond=330.0, duty_kw=10.0)
    assert a["pressure_scan"]["COP"].notna().any() and a["sizing"]["mass_flow_injection_kg_s"] > 0
    assert plots.plot_economizer_ph("Toy", a["result"]).axes
    assert cp.main(["economizer", "Toy", "--te", "-18", "--tc", "57", "--kw", "10"]) == 0
    assert "economiser" in capsys.readouterr().out


# ---- 0.18.0: ejector cycle
def test_ejector_solution_satisfies_its_balances():
    r = cp.ejector_cycle("Toy", 255.0, 330.0)
    s, w = r.states, r.omega
    assert w > 0 and r.p_evap < r.p_diffuser < r.p_cond and r.pressure_lift > 1
    assert s[7]["x"] == pytest.approx(1.0 / (1.0 + w))                          # separator quality closes the loop
    # separator: (1 + w) h_in = h_vapour + w h_liquid (per kg of compressor flow)
    assert (1 + w) * s[7]["h"] == pytest.approx(s[1]["h"] + w * s[8]["h"], rel=1e-6)
    # ejector energy balance: motive enthalpy plus kinetic energy plus suction enthalpy leaves as h0
    u2 = 2 * (s[3]["h"] - s[4]["h"])
    assert (1 + w) * s[7]["h"] == pytest.approx(s[4]["h"] + 0.5 * u2 + w * s[5]["h"], rel=1e-6)
    assert r.q_evap == pytest.approx(s[5]["h"] - s[8]["h"]) and r.COP == pytest.approx(r.q_evap / r.w_total)
    assert r.table().shape[0] == 9 and "COP" in r.to_dict()


def test_ejector_efficiency_trends_and_errors():
    good = cp.ejector_cycle("Toy", 255.0, 330.0, eta_nozzle=0.9, eta_diffuser=0.85)
    poor = cp.ejector_cycle("Toy", 255.0, 330.0, eta_nozzle=0.6, eta_diffuser=0.6)
    assert good.p_diffuser > poor.p_diffuser                                    # better ejector lifts more pressure
    with pytest.raises(ValueError):
        cp.ejector_cycle("Toy", 255.0, 330.0, eta_nozzle=0.0)
    with pytest.raises(ValueError):
        cp.ejector_cycle("Toy", 330.0, 255.0)
    with pytest.raises(ValueError):
        cp.ejector_cycle("Toy", 255.0, 330.0, superheat=-1)


def test_ejector_sizing_app_plot_cli(capsys):
    import coolprop_app as app
    import coolprop_plots as plots
    a = app.run_cycle("ejector", "Toy", t_evap=255.0, t_cond=330.0, duty_kw=10.0, superheat=3, subcool=2)
    sz = a["sizing"]
    assert sz["mass_flow_compressor_kg_s"] == pytest.approx(sz["mass_flow_kg_s"] / a["result"].omega)
    assert sz["heat_rejected_kW"] == pytest.approx(10.0 + sz["compressor_shaft_kW"]) and sz["displacement_m3_h"] > 0
    assert plots.plot_ejector_ph("Toy", a["result"]).axes
    assert cp.main(["ejector", "Toy", "--te", "-18", "--tc", "57", "--kw", "10"]) == 0
    assert "ejector" in capsys.readouterr().out


# ---- 0.19.0: transcritical ejector
def test_transcritical_ejector_balances_and_baseline():
    r = cp.ejector_cycle("Toy", 263.0, 330.0, p_gas_cooler=6.0e6)
    s, w = r.states, r.omega
    assert r.p_cond == 6.0e6 and r.p_evap < r.p_diffuser < r.p_cond
    assert s[7]["x"] == pytest.approx(1.0 / (1.0 + w))
    assert (1 + w) * s[7]["h"] == pytest.approx(s[1]["h"] + w * s[8]["h"], rel=1e-6)
    u2 = 2 * (s[3]["h"] - s[4]["h"])
    assert (1 + w) * s[7]["h"] == pytest.approx(s[4]["h"] + 0.5 * u2 + w * s[5]["h"], rel=1e-6)
    base = cp.transcritical_cycle("Toy", 263.0, 6.0e6, 330.0)
    assert r.COP_single_stage == pytest.approx(base.COP)                          # compared against the transcritical valve cycle
    assert s[3]["T"] == pytest.approx(330.0)                                      # gas-cooler outlet, subcool ignored
    assert cp.ejector_cycle("Toy", 263.0, 330.0, subcool=20, p_gas_cooler=6.0e6).COP == pytest.approx(r.COP)


def test_transcritical_ejector_optimiser_and_errors():
    p_best, df = cp.optimal_ejector_gas_cooler_pressure("Toy", 263.0, 330.0, n=7)
    assert df["COP"].max() == pytest.approx(df.loc[p_best / 1e5, "COP"])
    with pytest.raises(ValueError):
        cp.optimal_ejector_gas_cooler_pressure("Toy", 263.0, 330.0, n=2)
    with pytest.raises(ValueError):
        cp.optimal_ejector_gas_cooler_pressure("Toy", 263.0, 330.0, p_min=6e6, p_max=5e6)
    with pytest.raises(ValueError):
        cp.ejector_cycle("Toy", 263.0, 330.0, p_gas_cooler=1.0e5)                 # below the evaporator pressure
    with pytest.raises(ValueError):
        cp.ejector_cycle("Toy", 390.0, 330.0, p_gas_cooler=6.0e6)                 # evaporator above critical


def test_transcritical_ejector_app_cli(capsys):
    import coolprop_app as app
    a = app.run_cycle("ejector", "Toy", t_evap=263.0, t_cond=330.0, transcritical=True, duty_kw=10.0)
    assert "Gas-cooler pressure" in a["metrics"] and a["pressure_scan"]["COP"].notna().any()
    assert a["sizing"]["mass_flow_compressor_kg_s"] > 0
    b = app.run_cycle("ejector", "Toy", t_evap=263.0, t_cond=330.0, p_gas_cooler=6.0e6)
    assert b["pressure_scan"] is None and b["result"].p_cond == 6.0e6
    assert cp.main(["ejector", "Toy", "--te", "-10", "--tc", "57", "--transcritical", "--pgc", "6"]) == 0
    assert "gas-cooler pressure 6.00 MPa" in capsys.readouterr().out
    assert cp.main(["ejector", "Toy", "--te", "-10", "--tc", "57", "--transcritical"]) == 0
    assert "ejector" in capsys.readouterr().out


# ---- 0.20.0: charge estimate
def test_charge_estimate_is_volume_times_density():
    ps = cp._ps()
    r = cp.charge_estimate("Toy", 263.0, 320.0, evaporator_l=3.0, condenser_l=4.0, liquid_line_l=1.0,
                           suction_line_l=2.0, discharge_line_l=0.5, receiver_l=3.0)
    p_e, p_c = ps("P", "T", 263.0, "Q", 1, "Toy"), ps("P", "T", 320.0, "Q", 0, "Toy")
    g_e, l_e = ps("D", "P", p_e, "Q", 1, "Toy"), ps("D", "P", p_e, "Q", 0, "Toy")
    g_c, l_c = ps("D", "P", p_c, "Q", 1, "Toy"), ps("D", "P", p_c, "Q", 0, "Toy")
    assert r.breakdown["evaporator"] == pytest.approx(3e-3 * (0.75 * g_e + 0.25 * l_e))
    assert r.breakdown["condenser"] == pytest.approx(4e-3 * (0.25 * l_c + 0.75 * g_c))
    assert r.breakdown["liquid_line"] == pytest.approx(1e-3 * l_c)
    assert r.breakdown["suction_line"] == pytest.approx(2e-3 * g_e)
    assert r.breakdown["discharge_line"] == pytest.approx(0.5e-3 * g_c)
    assert r.breakdown["receiver"] == pytest.approx(3e-3 * (0.3 * l_c + 0.7 * g_c))
    assert r.total_kg == pytest.approx(sum(r.breakdown.values())) and sum(r.fractions.values()) == pytest.approx(1.0)
    assert list(r.table().index) == list(r.breakdown) and cp.gwp100("Toy") == 1300.0


def test_charge_estimate_trends_and_errors():
    a = cp.charge_estimate("Toy", 263.0, 320.0, condenser_l=4.0, cond_liquid_fraction=0.1)
    b = cp.charge_estimate("Toy", 263.0, 320.0, condenser_l=4.0, cond_liquid_fraction=0.6)
    assert b.total_kg > a.total_kg                                              # more liquid in the condenser, more charge
    assert "evaporator" not in a.breakdown                                      # zero-volume components are left out
    one = cp.charge_estimate("Toy", 263.0, 320.0, liquid_line_l=1.0)
    two = cp.charge_estimate("Toy", 263.0, 320.0, liquid_line_l=2.0)
    assert two.total_kg == pytest.approx(2 * one.total_kg)
    for bad in (dict(evaporator_l=-1.0), dict(condenser_l=0.0, liquid_line_l=0.0), dict(superheat=-1.0),
                dict(evap_vapour_fraction=1.5), dict(t_evap=330.0)):
        kw = dict(fluid="Toy", t_evap=263.0, t_cond=320.0, condenser_l=1.0); kw.update(bad)
        with pytest.raises(ValueError):
            cp.charge_estimate(**kw)


def test_charge_and_tewi_cli(capsys):
    assert cp.main(["charge", "Toy", "--te", "-10", "--tc", "47", "--evaporator", "3", "--condenser", "4",
                    "--liquid-line", "1"]) == 0
    assert "charge estimate" in capsys.readouterr().out
    assert cp.main(["tewi", "--charge", "10", "--gwp", "1430", "--leak", "0.05", "--years", "15",
                    "--kwh", "40000", "--grid", "0.4", "--recovery", "0.9"]) == 0
    out = capsys.readouterr().out
    assert "TEWI 252.2 t CO2e" in out and "refrigerant leaked 7.5 kg" in out


def test_tewi_plot():
    import coolprop_plots as plots
    a = cp.tewi(10.0, 1430.0, 0.05, 15, 40000.0, 0.4)
    b = cp.tewi(10.0, 1.0, 0.05, 15, 44000.0, 0.4)
    assert plots.plot_tewi_compare({"R134a": a, "CO2": b}).axes
    with pytest.raises(ValueError):
        plots.plot_tewi_compare({})


# ---- 0.20.1: verification kit
def test_verify_script_without_coolprop(monkeypatch, tmp_path):
    import sys
    import verify_with_coolprop as v
    monkeypatch.setitem(sys.modules, "CoolProp", None)                          # makes "import CoolProp" fail
    out = tmp_path / "r.md"
    assert v.main([str(out)]) == 2 and not out.exists()


def test_verify_script_reports_failures_cleanly(tmp_path):
    import sys
    import verify_with_coolprop as v
    out = tmp_path / "r.md"
    try:
        code = v.main([str(out)])                                               # toy backend: real-fluid checks must FAIL, not crash
    finally:
        sys.modules.pop("test_with_real_coolprop", None)                        # do not leak the imported test module
    text = out.read_text(encoding="utf-8")
    assert code == 1 and "# CoolProp Pro verification report" in text
    assert "selfcheck: " in text and "test: test_real_" in text and "FAIL" in text
    assert f"coolprop_pro: {cp.__version__}" in text and "| check | result | detail |" in text


# ---- 0.21.0: sweeps for the newer cycles and the comparison table
import coolprop_compare as cc


def test_sweep_cycle_each_kind_runs():
    for kind in ("vapor", "two_stage", "economizer", "ejector"):
        df = cc.sweep_cycle(kind, "Toy", "t_cond", [305.0, 313.0], t_evap=263.0)
        assert list(df.index) == [305.0, 313.0]
        assert df["COP"].notna().all() and (df["COP"] > 0).all()
        assert df.attrs["cycle"] == cc._KINDS[kind]


def test_sweep_cycle_cascade_needs_pair_and_balances():
    df = cc.sweep_cycle("cascade", ("Toy", "Toy"), "t_cond", [313.0], t_evap=253.0)
    assert df["COP"].notna().all()
    with pytest.raises(ValueError):
        cc.sweep_cycle("cascade", "Toy", "t_cond", [313.0], t_evap=253.0)


def test_sweep_cycle_failed_points_become_nan_rows():
    df = cc.sweep_cycle("vapor", "Toy", "t_cond", [313.0, 1.0e6], t_evap=263.0)
    assert df["COP"].iloc[0] > 0 and np.isnan(df["COP"].iloc[1])


def test_sweep_cycle_rejects_unknown_kind():
    with pytest.raises(ValueError):
        cc.sweep_cycle("magic", "Toy", "t_cond", [313.0], t_evap=263.0)


def test_compare_cycles_table_and_gains():
    df = cc.compare_cycles("Toy", 263.0, 313.0, cascade_low="Toy")
    assert set(df.index) == {cc._KINDS[k] for k in ("vapor", "two_stage", "economizer", "ejector", "cascade")}
    assert df.loc[cc._KINDS["vapor"], "cop_vs_base"] == pytest.approx(0.0)
    assert df["COP"].notna().all()
    text = cc.comparison_report(df)
    assert "vapour compression" in text and "vs vapour compression" in text


def test_compare_cycles_infeasible_row_is_nan_with_note():
    df = cc.compare_cycles("Toy", 263.0, 313.0, cascade_low="Toy")
    bad = cc.compare_cycles("Toy", 263.0, 1.0e6)
    assert bad["COP"].isna().all()
    assert bad["note"].str.len().gt(0).all()
    assert df["note"].eq("").all()


# ---- 0.21.0: economiser stage efficiencies, ejector losses, efficiency grids
def test_economizer_default_stage_efficiencies_unchanged():
    base = cp.economizer_cycle("Toy", 263.0, 313.0, eta_isentropic=0.7)
    same = cp.economizer_cycle("Toy", 263.0, 313.0, eta_isentropic=0.7, eta_stage1=0.7, eta_stage2=0.7)
    assert same.COP == pytest.approx(base.COP)
    better = cp.economizer_cycle("Toy", 263.0, 313.0, eta_isentropic=0.7, eta_stage2=0.9)
    assert better.COP > base.COP and better.states[4]["h"] < base.states[4]["h"]
    with pytest.raises(ValueError):
        cp.economizer_cycle("Toy", 263.0, 313.0, eta_stage1=1.5)


def test_ejector_loss_breakdown_is_nonnegative_and_grows_with_losses():
    lo = cp.ejector_cycle("Toy", 263.0, 313.0, eta_nozzle=0.9, eta_diffuser=0.9)
    hi = cp.ejector_cycle("Toy", 263.0, 313.0, eta_nozzle=0.7, eta_diffuser=0.6)
    assert lo.nozzle_loss >= 0 and lo.diffuser_loss >= 0
    assert hi.nozzle_loss > lo.nozzle_loss and hi.diffuser_loss > lo.diffuser_loss
    t = cc.ejector_loss_table(hi)
    assert t.loc["total", "kJ_per_kg_motive"] == pytest.approx(
        t.loc["nozzle", "kJ_per_kg_motive"] + t.loc["diffuser", "kJ_per_kg_motive"])


def test_efficiency_grids_have_shape_and_monotone_trends():
    g = cc.economizer_efficiency_grid("Toy", 263.0, 313.0, etas_stage1=(0.6, 0.8), etas_stage2=(0.6, 0.8))
    assert g.shape == (2, 2) and g.notna().all().all()
    assert g.loc[0.8, 0.8] > g.loc[0.6, 0.6]
    e = cc.ejector_efficiency_grid("Toy", 263.0, 313.0, etas_nozzle=(0.7, 0.9), etas_diffuser=(0.6, 0.9))
    assert e.shape == (2, 2)
    assert e.loc[0.9, 0.9] >= e.loc[0.7, 0.6] - 1e-9


# ---- 0.23.0: Excel / PDF export, command-line export, live comparison view
import os
import tempfile
import coolprop_export as ex
import coolprop_app as app


def test_export_excel_has_cycle_report_and_sweep_sheets():
    import openpyxl
    c = cp.vapor_compression_cycle("Toy", t_evap=263.0, t_cond=313.0)
    df = cp.sweep("Toy", "t_cond", [305.0, 313.0], t_evap=263.0)
    path = os.path.join(tempfile.mkdtemp(), "out.xlsx")
    ex.export(path, cycle=c, sweeps={"sweep t_cond": df})
    wb = openpyxl.load_workbook(path)
    assert {"Cycle", "Report", "sweep t_cond"} <= set(wb.sheetnames)
    rows = {r[0].value: r[1].value for r in wb["Cycle"].iter_rows(min_row=2) if r[0].value}
    assert rows["COP"] == pytest.approx(c.COP)


def test_export_pdf_writes_a_pdf():
    c = cp.vapor_compression_cycle("Toy", t_evap=263.0, t_cond=313.0)
    df = cp.sweep("Toy", "t_cond", [305.0, 313.0], t_evap=263.0)
    path = os.path.join(tempfile.mkdtemp(), "out.pdf")
    ex.export(path, cycle=c, sweeps={"sweep t_cond": df})
    with open(path, "rb") as fh:
        head = fh.read(5)
    assert head == b"%PDF-" and os.path.getsize(path) > 1000


def test_export_rejects_unknown_suffix():
    c = cp.vapor_compression_cycle("Toy", t_evap=263.0, t_cond=313.0)
    with pytest.raises(ValueError):
        ex.export(os.path.join(tempfile.mkdtemp(), "out.csv"), cycle=c)


def test_export_cli_sweep_shows_celsius_index():
    import openpyxl
    path = os.path.join(tempfile.mkdtemp(), "sweep.xlsx")
    assert ex.main(["--fluid", "Toy", "--sweep", "t_cond", "--values", "30,35", "--out", path]) == 0
    ws = openpyxl.load_workbook(path)["sweep t_cond"]
    first = ws.cell(row=2, column=1).value
    assert first == pytest.approx(30.0)


def test_compare_view_table_and_figure():
    import matplotlib
    out = app.compare_view("Toy", -10.0, 40.0)
    tab = out["table"]
    assert "vapour compression" in tab.index
    assert tab.loc["vapour compression", "cop_vs_base"] == pytest.approx(0.0)
    assert "feasible" in out["title"]
    assert isinstance(out["figure"], matplotlib.figure.Figure)
    import matplotlib.pyplot as plt
    plt.close(out["figure"])


def test_compare_view_reports_infeasible_points_without_raising():
    import matplotlib.pyplot as plt
    out = app.compare_view("Toy", -10.0, 1.0e6)
    assert out["table"]["COP"].isna().all()
    plt.close(out["figure"])
