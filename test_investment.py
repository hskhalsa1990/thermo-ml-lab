"""Discounted payback, IRR and multi-option lifetime comparison (0.41.0). Hand-calculated, no CoolProp."""
import matplotlib
matplotlib.use("Agg")
import math

import matplotlib.pyplot as plt
import pytest

import coolprop_plots as plots
import coolprop_seasonal as ss


def test_discounted_payback_without_discount_matches_simple_payback():
    assert ss.discounted_payback_years(1000.0, 500.0, 0.0, 5) == pytest.approx(2.0)
    assert ss.discounted_payback_years(1000.0, 500.0, 0.0, 5) == pytest.approx(ss.payback_years(1000.0, 500.0))


def test_discounted_payback_with_discount_hand_calculation():
    # PVs at 10 %: 454.545, 413.223, 375.657 -> after 2 years 867.769; (1000 - 867.769) / 375.657 = 0.352
    assert ss.discounted_payback_years(1000.0, 500.0, 0.10, 5) == pytest.approx(2 + 132.231 / 375.657, rel=1e-4)


def test_discounted_payback_escalation_and_edges():
    # savings 100 then 200, no discount: 100 + 0.75 * 200 reaches 250 at year 1.75
    assert ss.discounted_payback_years(250.0, 100.0, 0.0, 5, saving_escalation=1.0) == pytest.approx(1.75)
    assert ss.discounted_payback_years(0.0, 100.0) == 0.0
    assert ss.discounted_payback_years(1000.0, 0.0) == math.inf
    assert ss.discounted_payback_years(1000.0, 100.0, 0.0, 5) == math.inf        # only 500 in 5 years
    assert ss.discounted_payback_years(1000.0, 400.0, 0.5, 30) == math.inf       # discounting makes it never pay back
    for bad in (dict(extra_capex=-1.0, annual_saving=1.0), dict(extra_capex=1.0, annual_saving=1.0, years=0),
                dict(extra_capex=1.0, annual_saving=1.0, discount_rate=-1.0)):
        with pytest.raises(ValueError):
            ss.discounted_payback_years(**bad)


def test_irr_known_answers():
    assert ss.irr_of_saving(1000.0, 1100.0, 1) == pytest.approx(0.10, abs=1e-9)
    # the rate must satisfy 550/(1+r) + 550/(1+r)^2 = 1000 (a little above zero, since 2 x 550 > 1000)
    r = ss.irr_of_saving(1000.0, 550.0, 2)
    assert sum(550.0 / (1 + r) ** t for t in (1, 2)) == pytest.approx(1000.0)
    assert ss.irr_of_saving(1000.0, 400.0, 2) < 0                   # savings never repay the capital
    assert ss.irr_of_saving(0.0, 100.0, 5) == math.inf
    assert math.isnan(ss.irr_of_saving(1000.0, 0.0, 5))
    with pytest.raises(ValueError):
        ss.irr_of_saving(-1.0, 1.0, 5)


def test_irr_is_the_rate_at_which_payback_is_exactly_the_horizon():
    r = ss.irr_of_saving(3000.0, 700.0, 6, saving_escalation=0.02)
    assert ss.discounted_payback_years(3000.0, 700.0, r, 6, 0.02) == pytest.approx(6.0, abs=1e-6)


def test_compare_lifecycle_ranks_and_matches_lifecycle_cost():
    opts = {"standard": {"capex": 1000.0, "annual_kwh": 5000.0, "maintenance_per_year": 50.0},
            "efficient": {"capex": 3000.0, "annual_kwh": 3000.0},
            "cheap": {"capex": 500.0, "annual_kwh": 9000.0}}
    t = ss.compare_lifecycle(opts, 0.2, 10, discount_rate=0.05)
    for name, o in opts.items():
        want = ss.lifecycle_cost(o["capex"], o["annual_kwh"], 0.2, 10, 0.05, o.get("maintenance_per_year", 0.0))
        assert t.loc[name, "total_pv"] == pytest.approx(want["total_pv"])
    assert list(t["rank"]) == [1, 2, 3] and t["vs_best"].iloc[0] == 0.0
    assert t["total_pv"].is_monotonic_increasing and t.index.name == "option"
    assert t.index[0] == "efficient"                                 # at 0.2 per kWh the thrifty plant wins
    assert "1. efficient" in ss.lifecycle_compare_report(t) and "more than the best" in ss.lifecycle_compare_report(t)


def test_compare_lifecycle_rejects_bad_options():
    with pytest.raises(ValueError):
        ss.compare_lifecycle({}, 0.2, 10)
    with pytest.raises(ValueError):
        ss.compare_lifecycle({"a": {"capex": 1.0}}, 0.2, 10)


def test_compare_figure():
    t = ss.compare_lifecycle({"a": {"capex": 1.0, "annual_kwh": 10.0}, "b": {"capex": 5.0, "annual_kwh": 2.0}}, 0.2, 5)
    fig = plots.plot_lifecycle_compare(t)
    try:
        assert [x.get_text() for x in fig.axes[0].get_xticklabels()] == list(t.index)
    finally:
        plt.close(fig)
