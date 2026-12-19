"""Break-even price and lifetime-cost sensitivity (0.37.0). Plain arithmetic, hand-calculated, no CoolProp."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import coolprop_plots as plots
import coolprop_seasonal as ss


def test_breakeven_price_hand_calculation():
    # A: capital 1000, 10000 kWh/yr. B: capital 3000, 6000 kWh/yr. 10 years, no discounting.
    # Equal when 1000 + 100000 p = 3000 + 60000 p  ->  p = 2000 / 40000 = 0.05
    p = ss.breakeven_price(1000.0, 10000.0, 3000.0, 6000.0, 10)
    assert p == pytest.approx(0.05)
    a = ss.lifecycle_cost(1000.0, 10000.0, p, 10)["total_pv"]
    b = ss.lifecycle_cost(3000.0, 6000.0, p, 10)["total_pv"]
    assert a == pytest.approx(b)


def test_breakeven_price_with_discounting_escalation_and_maintenance():
    kw = dict(years=8, discount_rate=0.06, price_escalation=0.03)
    p = ss.breakeven_price(2000.0, 9000.0, 5000.0, 5000.0, maintenance_a=100.0, maintenance_b=250.0, **kw)
    a = ss.lifecycle_cost(2000.0, 9000.0, p, 8, 0.06, 100.0, 0.03)["total_pv"]
    b = ss.lifecycle_cost(5000.0, 5000.0, p, 8, 0.06, 250.0, 0.03)["total_pv"]
    assert a == pytest.approx(b)


def test_breakeven_price_edge_cases():
    assert ss.breakeven_price(1000.0, 5000.0, 2000.0, 5000.0, 10) != ss.breakeven_price(1000.0, 5000.0, 2000.0, 5000.0, 10)  # NaN
    assert ss.breakeven_price(3000.0, 10000.0, 1000.0, 6000.0, 10) < 0      # B cheaper and more efficient
    with pytest.raises(ValueError):
        ss.breakeven_price(1.0, -1.0, 1.0, 1.0, 5)


def test_sensitivity_values_and_order():
    rows = ss.lifecycle_sensitivity(1000.0, 2000.0, 0.2, 5, swing=0.1)
    by = {r["name"]: r for r in rows}
    # capital +-10 % moves the total by exactly +-100
    assert by["capex"]["low_pv"] == pytest.approx(ss.lifecycle_cost(900.0, 2000.0, 0.2, 5)["total_pv"])
    assert by["capex"]["span"] == pytest.approx(200.0)
    # energy cost is 2000 over 5 years, so +-10 % on price spans 2 * 0.1 * 2000 = 400
    assert by["price_per_kwh"]["span"] == pytest.approx(400.0)
    spans = [r["span"] for r in rows]
    assert spans == sorted(spans, reverse=True) and len(rows) == 6
    # a higher discount rate lowers the cost
    assert by["discount_rate"]["high_pv"] < by["discount_rate"]["low_pv"]


def test_sensitivity_rejects_negative_swing_and_floors_rates():
    with pytest.raises(ValueError):
        ss.lifecycle_sensitivity(1.0, 1.0, 1.0, 1, swing=-0.1)
    rows = ss.lifecycle_sensitivity(1.0, 1.0, 1.0, 3, discount_rate=0.0, rate_swing=5.0)
    assert min(r["low_input"] for r in rows if r["name"] == "discount_rate") > -1


def test_tornado_figure():
    fig = plots.plot_lifecycle_tornado(10000.0, 20000.0, 0.2, 15, discount_rate=0.05)
    try:
        assert len(fig.axes[0].get_yticklabels()) == 6
    finally:
        plt.close(fig)
