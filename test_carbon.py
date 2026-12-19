"""Carbon footprint and abatement cost of plant options (0.45.0). Hand-calculated answers, no CoolProp."""
import json
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import coolprop_plots as plots
import coolprop_seasonal as ss

OPTS = {"standard": {"capex": 60000.0, "annual_kwh": 100000.0, "charge_kg": 10.0, "gwp": 1430.0},
        "efficient": {"capex": 75000.0, "annual_kwh": 70000.0, "charge_kg": 8.0, "gwp": 675.0}}


def test_emissions_by_hand():
    df = ss.option_emissions(OPTS, 0.4, 10, leak_rate_year=0.05)
    # standard: electricity 100000*0.4*10/1000 = 400 t; refrigerant 1430*10*(0.05*10+1)/1000 = 21.45 t
    assert df.loc["standard", "electricity_t"] == pytest.approx(400.0)
    assert df.loc["standard", "refrigerant_t"] == pytest.approx(21.45)
    assert df.loc["efficient", "total_t"] == pytest.approx(280.0 + 675 * 8 * 1.5 / 1000)
    assert list(df.index)[0] == "efficient" and df.loc["standard", "vs_best_t"] > 0


def test_matches_tewi_and_recovery():
    import coolprop_pro as cp
    df = ss.option_emissions({"a": {"capex": 1, "annual_kwh": 5000.0, "charge_kg": 12.0, "gwp": 1430.0}},
                             0.35, 15, leak_rate_year=0.04, recovery_eff=0.7)
    t = cp.tewi(12.0, 1430.0, 0.04, 15, 5000.0, 0.35, 0.7)
    assert df.loc["a", "total_t"] == pytest.approx(t.total_kg_co2e / 1000.0)


def test_grid_decline_and_embodied_and_own_leak_rate():
    base = ss.option_emissions({"a": {"capex": 1, "annual_kwh": 1000.0}}, 0.5, 2)
    dec = ss.option_emissions({"a": {"capex": 1, "annual_kwh": 1000.0}}, 0.5, 2, grid_decline=0.1)
    assert base.loc["a", "electricity_t"] == pytest.approx(1.0)
    assert dec.loc["a", "electricity_t"] == pytest.approx(1000 * (0.5 + 0.45) / 1000)
    o = {"a": {"capex": 1, "annual_kwh": 0.0, "charge_kg": 10.0, "gwp": 1000.0, "leak_rate_year": 0.0, "embodied_t": 3.0}}
    d = ss.option_emissions(o, 0.4, 5, leak_rate_year=0.5)               # the option's own 0 % wins
    assert d.loc["a", "refrigerant_t"] == pytest.approx(10.0) and d.loc["a", "total_t"] == pytest.approx(13.0)


def test_abatement_cost_by_hand():
    df = ss.abatement_cost(OPTS, 0.2, 10, 0.4)
    cost = ss.compare_lifecycle(OPTS, 0.2, 10)
    extra = cost.loc["efficient", "total_pv"] - cost.loc["standard", "total_pv"]
    avoided = df.loc["standard", "total_t"] - df.loc["efficient", "total_t"]
    assert df.attrs["baseline"] == "standard"
    assert df.loc["efficient", "extra_cost"] == pytest.approx(extra) and df.loc["efficient", "avoided_t"] == pytest.approx(avoided)
    # 15000 more capital is repaid by 30000 kWh * 0.2 * 10 years = 60000 of energy: cheaper and cleaner
    assert extra < 0 and df.loc["efficient", "cost_per_t"] == 0.0
    assert math.isnan(df.loc["standard", "cost_per_t"])


def test_cost_per_tonne_when_dearer():
    df = ss.abatement_cost(OPTS, 0.01, 10, 0.4)                          # cheap power: the dearer plant costs more
    r = df.loc["efficient"]
    assert r["extra_cost"] > 0 and r["cost_per_t"] == pytest.approx(r["extra_cost"] / r["avoided_t"])


def test_carbon_price_can_change_the_winner():
    assert ss.abatement_cost(OPTS, 0.01, 10, 0.4).attrs["cheapest_with_carbon"] == "standard"
    df = ss.abatement_cost(OPTS, 0.01, 10, 0.4, carbon_price_per_t=1000.0)
    assert df.attrs["cheapest_with_carbon"] == "efficient"
    assert df.loc["standard", "carbon_cost"] == pytest.approx(1000.0 * df.loc["standard", "total_t"])


def test_no_carbon_avoided_is_nan():
    worse = {"a": {"capex": 1000.0, "annual_kwh": 100.0}, "b": {"capex": 2000.0, "annual_kwh": 200.0}}
    assert math.isnan(ss.abatement_cost(worse, 0.2, 5, 0.4).loc["b", "cost_per_t"])


def test_bad_inputs():
    for bad in (dict(grid_kg_co2_per_kwh=-1, years=5), dict(grid_kg_co2_per_kwh=0.4, years=0),
                dict(grid_kg_co2_per_kwh=0.4, years=5, grid_decline=1.0),
                dict(grid_kg_co2_per_kwh=0.4, years=5, leak_rate_year=2)):
        with pytest.raises(ValueError):
            ss.option_emissions(OPTS, **bad)
    with pytest.raises(ValueError):
        ss.option_emissions({}, 0.4, 5)
    with pytest.raises(ValueError):
        ss.abatement_cost(OPTS, 0.2, 5, 0.4, carbon_price_per_t=-1)


def test_parse_refrigerants():
    r = ss.parse_refrigerants(["standard:10:1430", "efficient:8:675:2.5"])
    assert r["standard"] == {"charge_kg": 10.0, "gwp": 1430.0}
    assert r["efficient"]["leak_rate_year"] == pytest.approx(0.025)
    for bad in (["x:1"], ["x:a:3"], ["x:1:2", "x:1:2"], ["x:-1:2"], ["x:1:2:150"]):
        with pytest.raises(ValueError):
            ss.parse_refrigerants(bad)


def test_reports_and_plot():
    em = ss.option_emissions(OPTS, 0.4, 10)
    text = ss.emissions_report(em)
    assert "efficient" in text and "t more than the best" in text
    ab = ss.abatement_report(ss.abatement_cost(OPTS, 0.2, 10, 0.4, carbon_price_per_t=50))
    assert "pays for itself" in ab and "cheapest option is efficient" in ab
    fig = plots.plot_emissions(em)
    assert len(fig.axes[0].patches) == 3 * len(OPTS)
    plt.close(fig)


def test_command_line(capsys):
    args = ["--option", "standard:60000:100000", "--option", "efficient:75000:70000", "--price", "0.2",
            "--grid", "0.4", "--refrigerant", "standard:10:1430", "--refrigerant", "efficient:8:675",
            "--embodied", "standard:5", "--carbon-price", "50"]
    assert ss.lifecycle_main(args) == 0
    out = capsys.readouterr().out
    assert "carbon footprint" in out and "abatement" in out and "cheapest option is" in out
    assert ss.lifecycle_main(args + ["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["emissions"]["rows"][0]["option"] == "efficient" and "abatement" in data
    assert ss.lifecycle_main(args[:6] + ["--carbon-price", "5"]) == 1       # needs --grid
    assert "need --grid" in capsys.readouterr().out
    assert ss.lifecycle_main(args + ["--refrigerant", "ghost:1:1"]) == 1
    assert "not an --option" in capsys.readouterr().out
    assert ss.lifecycle_main(args[:6]) == 0                                 # without --grid: unchanged output
    assert "carbon" not in capsys.readouterr().out


# ---- carbon inside the Monte Carlo (0.47.0) -------------------------------------------------------------------
import numpy as np

MC = {"lean": {"capex": 1000.0, "annual_kwh": 10000.0, "charge_kg": 10.0, "gwp": 1000.0, "embodied_t": 2.0},
      "thrifty": {"capex": 3000.0, "annual_kwh": 6000.0, "charge_kg": 5.0, "gwp": 500.0}}
ZERO = dict(price_spread=0.0, kwh_spread=0.0, capex_spread=0.0, rate_points=0.0)


def test_carbon_cost_by_hand_with_no_uncertainty():
    s = ss.lifecycle_samples(MC, 0.2, 10, n=5, carbon_spread=0.0, grid_kg_co2_per_kwh=0.4, carbon_price_per_t=100.0,
                             leak_rate_year=0.05, **ZERO)
    em = ss.option_emissions(MC, 0.4, 10, leak_rate_year=0.05)
    for name, o in MC.items():
        base = ss.lifecycle_cost(o["capex"], o["annual_kwh"], 0.2, 10)["total_pv"]
        assert np.allclose(s[name], base + 100.0 * em.loc[name, "total_t"])


def test_runs_without_carbon_are_unchanged_and_seeds_repeat():
    plain = ss.lifecycle_samples(MC, 0.2, 10, n=300, seed=7)
    off = ss.lifecycle_samples(MC, 0.2, 10, n=300, seed=7, grid_kg_co2_per_kwh=0.4, carbon_price_per_t=0.0)
    on = ss.lifecycle_samples(MC, 0.2, 10, n=300, seed=7, grid_kg_co2_per_kwh=0.4, carbon_price_per_t=100.0)
    on2 = ss.lifecycle_samples(MC, 0.2, 10, n=300, seed=7, grid_kg_co2_per_kwh=0.4, carbon_price_per_t=100.0)
    assert all(np.array_equal(plain[k], off[k]) for k in plain)           # carbon draws come last
    assert all(np.array_equal(on[k], on2[k]) for k in on) and all((on[k] > plain[k]).all() for k in on)


def test_carbon_price_shifts_the_probability_of_winning():
    no = ss.simulate_lifecycle(MC, 0.02, 10, n=4000, seed=2)
    yes = ss.simulate_lifecycle(MC, 0.02, 10, n=4000, seed=2, grid_kg_co2_per_kwh=0.5, carbon_price_per_t=2000.0)
    assert no.loc["lean", "prob_best"] > 0.9                              # cheap power: the cheap plant wins
    assert yes.loc["thrifty", "prob_best"] > no.loc["thrifty", "prob_best"]


def test_carbon_spread_is_validated_and_cli_simulates_with_carbon(capsys):
    with pytest.raises(ValueError):
        ss.lifecycle_samples(MC, 0.2, 10, n=5, grid_kg_co2_per_kwh=0.4, carbon_price_per_t=1.0, carbon_spread=1.0)
    args = ["--option", "standard:60000:100000", "--option", "efficient:75000:70000", "--price", "0.2",
            "--grid", "0.4", "--carbon-price", "50", "--simulate", "200", "--seed", "1"]
    assert ss.lifecycle_main(args) == 0 and "cheapest in" in capsys.readouterr().out
    assert ss.lifecycle_main(args + ["--carbon-spread", "0"]) == 0


# ---- what moves the cost per tonne avoided (0.48.0) ----------------------------------------------------------
SENS = {"standard": {"capex": 60000.0, "annual_kwh": 100000.0, "charge_kg": 10.0, "gwp": 1430.0},
        "efficient": {"capex": 75000.0, "annual_kwh": 70000.0, "charge_kg": 8.0, "gwp": 675.0}}


def _signed(opts, price, years, grid):
    cost = ss.compare_lifecycle(opts, price, years)
    em = ss.option_emissions(opts, grid, years)
    return (cost.loc["efficient", "total_pv"] - cost.loc["standard", "total_pv"]) / \
        (em.loc["standard", "total_t"] - em.loc["efficient", "total_t"])


def test_sensitivity_electricity_price_by_hand():
    rows = {r["name"]: r for r in ss.abatement_sensitivity(SENS, "efficient", 0.2, 10, 0.4)}
    r = rows["electricity price"]
    assert r["low_input"] == pytest.approx(0.16) and r["high_input"] == pytest.approx(0.24)
    assert r["low_value"] == pytest.approx(_signed(SENS, 0.16, 10, 0.4))
    assert r["high_value"] == pytest.approx(_signed(SENS, 0.24, 10, 0.4))
    assert r["span"] == pytest.approx(abs(r["high_value"] - r["low_value"])) and not r["avoids_nothing"]


def test_sensitivity_is_sorted_complete_and_a_cleaner_grid_matters():
    rows = ss.abatement_sensitivity(SENS, "efficient", 0.2, 10, 0.4, 0.05, 0.02, 0.03)
    spans = [r["span"] for r in rows]
    assert spans == sorted(spans, reverse=True) and len(rows) == 11
    assert {"electricity price", "grid factor", "grid decline", "discount rate", "price escalation",
            "efficient capital", "standard energy use", "refrigerant GWP", "leak rate"} <= {r["name"] for r in rows}
    by = {r["name"]: r for r in rows}
    assert by["grid decline"]["low_input"] == pytest.approx(0.01) and by["grid decline"]["high_input"] == pytest.approx(0.05)


def test_sensitivity_flags_swings_that_avoid_nothing():
    close = {"standard": {"capex": 1000.0, "annual_kwh": 1000.0},
             "efficient": {"capex": 2000.0, "annual_kwh": 950.0}}
    rows = ss.abatement_sensitivity(close, "efficient", 0.2, 10, 0.4, swing=0.2)
    assert any(r["avoids_nothing"] for r in rows) and rows[0]["avoids_nothing"]      # flagged rows sort first
    assert "avoids no carbon" in ss.abatement_sensitivity_report(rows, "efficient")


def test_sensitivity_validation_and_plot():
    with pytest.raises(ValueError):
        ss.abatement_sensitivity(SENS, "standard", 0.2, 10, 0.4)       # the baseline
    with pytest.raises(ValueError):
        ss.abatement_sensitivity(SENS, "ghost", 0.2, 10, 0.4)
    with pytest.raises(ValueError):
        ss.abatement_sensitivity(SENS, "efficient", 0.2, 10, 0.4, swing=-1)
    rows = ss.abatement_sensitivity(SENS, "efficient", 0.2, 10, 0.4)
    fig = plots.plot_abatement_tornado(rows, "efficient")
    assert len(fig.axes[0].patches) == len(rows)
    plt.close(fig)


def test_cli_sensitivity(capsys):
    args = ["--option", "standard:60000:100000", "--option", "efficient:75000:70000", "--price", "0.2",
            "--grid", "0.4", "--sensitivity"]
    assert ss.lifecycle_main(args) == 0
    assert "What moves the cost per tonne avoided by efficient" in capsys.readouterr().out
    assert ss.lifecycle_main(args + ["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert list(data["abatement_sensitivity"]) == ["efficient"]
    assert ss.lifecycle_main(args[:6] + ["--sensitivity"]) == 1                # needs --grid
    assert "need --grid" in capsys.readouterr().out
