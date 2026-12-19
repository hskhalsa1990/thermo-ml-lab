"""Monte Carlo lifetime-cost simulation (0.44.0). Checks against the exact cost and its own statistics."""
import json
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pytest

import coolprop_plots as plots
import coolprop_seasonal as ss

OPTS = {"lean": {"capex": 1000.0, "annual_kwh": 10000.0, "maintenance_per_year": 20.0},
        "thrifty": {"capex": 3000.0, "annual_kwh": 6000.0, "maintenance_per_year": 50.0}}
ZERO = dict(price_spread=0.0, kwh_spread=0.0, capex_spread=0.0, rate_points=0.0)


def test_no_uncertainty_reproduces_the_exact_cost():
    s = ss.lifecycle_samples(OPTS, 0.2, 10, 0.05, 0.02, n=7, **ZERO)
    for name, o in OPTS.items():
        exact = ss.lifecycle_cost(o["capex"], o["annual_kwh"], 0.2, 10, 0.05, o["maintenance_per_year"], 0.02)["total_pv"]
        assert np.allclose(s[name], exact)
    d = ss.simulate_lifecycle(OPTS, 0.2, 10, 0.05, 0.02, n=7, **ZERO)
    assert d["prob_best"].sum() == pytest.approx(1.0) and d["p10"].iloc[0] == pytest.approx(d["p90"].iloc[0])


def test_seed_repeats_and_changes_the_draws():
    a = ss.lifecycle_samples(OPTS, 0.2, 10, n=200, seed=3)
    b = ss.lifecycle_samples(OPTS, 0.2, 10, n=200, seed=3)
    c = ss.lifecycle_samples(OPTS, 0.2, 10, n=200, seed=4)
    assert all(np.array_equal(a[k], b[k]) for k in a) and not np.array_equal(a["lean"], c["lean"])


def test_mean_stays_near_the_nominal_and_statistics_are_ordered():
    d = ss.simulate_lifecycle(OPTS, 0.2, 10, n=40000, seed=1)       # factors are independent with mean 1
    for name, o in OPTS.items():
        exact = ss.lifecycle_cost(o["capex"], o["annual_kwh"], 0.2, 10, 0.0, o["maintenance_per_year"])["total_pv"]
        assert d.loc[name, "mean"] == pytest.approx(exact, rel=0.01)
    assert (d["p10"] <= d["p50"]).all() and (d["p50"] <= d["p90"]).all()
    assert d["prob_best"].sum() == pytest.approx(1.0) and d.attrs["n"] == 40000 and d.attrs["seed"] == 1


def test_probability_follows_the_break_even_price():
    p_be = ss.breakeven_price(1000.0, 10000.0, 3000.0, 6000.0, 10, maintenance_a=20.0, maintenance_b=50.0)
    far_above = ss.simulate_lifecycle(OPTS, 2 * p_be, 10, n=4000, seed=2, price_spread=0.2)
    far_below = ss.simulate_lifecycle(OPTS, 0.4 * p_be, 10, n=4000, seed=2, price_spread=0.2)
    at = ss.simulate_lifecycle(OPTS, p_be, 10, n=4000, seed=2)
    assert far_above.loc["thrifty", "prob_best"] > 0.95 and far_below.loc["lean", "prob_best"] > 0.95
    assert 0.2 < at.loc["thrifty", "prob_best"] < 0.8              # a toss-up at the break-even price


def test_shared_market_price_moves_every_option_together():
    s = ss.lifecycle_samples(OPTS, 0.2, 10, n=3000, seed=5, kwh_spread=0.0, capex_spread=0.0, rate_points=0.0)
    assert np.corrcoef(s["lean"], s["thrifty"])[0, 1] > 0.99      # only the shared price varies


def test_bad_input_and_report():
    for kw in (dict(n=0), dict(price_spread=1.0), dict(kwh_spread=-0.1), dict(rate_points=-0.01)):
        with pytest.raises(ValueError):
            ss.lifecycle_samples(OPTS, 0.2, 10, **kw)
    with pytest.raises(ValueError):
        ss.lifecycle_samples({}, 0.2, 10)
    with pytest.raises(ValueError):
        ss.lifecycle_samples({"a": {"capex": 1.0}}, 0.2, 10)
    with pytest.raises(ValueError):
        ss.lifecycle_samples(OPTS, 0.2, 0)
    d = ss.simulate_lifecycle(OPTS, 0.2, 10, n=500, seed=1)
    text = ss.simulation_report(d)
    assert "500 trials, seed 1" in text and "cheapest in" in text


def test_discount_rate_floor_keeps_costs_finite():
    s = ss.lifecycle_samples(OPTS, 0.2, 5, discount_rate=0.0, price_escalation=0.0, n=500, rate_points=0.9)
    assert all(np.isfinite(v).all() for v in s.values())


def test_distribution_figure():
    fig = plots.plot_lifecycle_distribution(ss.lifecycle_samples(OPTS, 0.2, 10, n=300))
    try:
        assert [t.get_text() for t in fig.axes[0].get_legend().get_texts()] == ["lean", "thrifty"]
    finally:
        plt.close(fig)


def test_lifecycle_command_simulation(capsys):
    argv = ["--price", "0.2", "--years", "10", "--option", "lean:1000:10000", "--option", "thrifty:3000:6000",
            "--simulate", "300", "--seed", "2"]
    assert ss.lifecycle_main(argv) == 0
    assert "300 trials, seed 2" in capsys.readouterr().out
    assert ss.lifecycle_main(argv + ["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {r["option"] for r in data["simulation"]["rows"]} == {"lean", "thrifty"}
    assert ss.lifecycle_main(argv[:6] + ["--simulate", "10", "--price-spread", "1.5"]) == 1
