"""Lifetime-cost maths, the 3D surface and the app's download/lifecycle helpers (0.36.0; break-even and sensitivity are in test_breakeven.py).

The cost maths is plain arithmetic, so these tests check hand-calculated answers and need no CoolProp.
The app helpers run on the toy backend.
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import coolprop_app as app
import coolprop_plots as plots
import coolprop_seasonal as ss
import fake_coolprop


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fake_coolprop.install(monkeypatch)


def test_lifecycle_cost_matches_hand_calculation():
    # one year, 10 % discount: energy 1000 kWh * 0.2 = 200, maintenance 10, both divided by 1.1
    r = ss.lifecycle_cost(100.0, 1000.0, 0.2, 1, discount_rate=0.10, maintenance_per_year=10.0)
    assert r["energy_pv"] == pytest.approx(200 / 1.1)
    assert r["maintenance_pv"] == pytest.approx(10 / 1.1)
    assert r["total_pv"] == pytest.approx(100 + 210 / 1.1)
    assert r["year1_energy_cost"] == pytest.approx(200.0)


def test_lifecycle_cost_without_discount_or_escalation_is_a_plain_sum():
    r = ss.lifecycle_cost(500.0, 2000.0, 0.15, 10, maintenance_per_year=20.0)
    assert r["total_pv"] == pytest.approx(500 + 10 * (2000 * 0.15 + 20))


def test_price_escalation_raises_later_years():
    # two years, no discounting, price rises 50 % in year 2: 200 + 300
    r = ss.lifecycle_cost(0.0, 1000.0, 0.2, 2, price_escalation=0.5)
    assert r["energy_pv"] == pytest.approx(500.0)


def test_lifecycle_cost_rejects_bad_input():
    for kwargs in ({"capex": -1}, {"annual_kwh": -1}, {"price_per_kwh": -0.1}, {"years": 0}, {"years": 2.5},
                   {"discount_rate": -1.0}, {"price_escalation": -1.0}, {"maintenance_per_year": -5}):
        base = dict(capex=1.0, annual_kwh=1.0, price_per_kwh=1.0, years=1)
        base.update(kwargs)
        with pytest.raises(ValueError):
            ss.lifecycle_cost(**base)


def test_payback_years():
    assert ss.payback_years(3000.0, 1000.0) == pytest.approx(3.0)
    assert ss.payback_years(0.0, 500.0) == 0.0
    assert ss.payback_years(1000.0, 0.0) == float("inf")
    assert ss.payback_years(1000.0, -50.0) == float("inf")
    with pytest.raises(ValueError):
        ss.payback_years(-1.0, 10.0)


def test_lifecycle_surface_is_a_3d_figure_and_grows_with_price():
    fig = plots.plot_lifecycle_surface(10000.0, 20000.0, 15, n=8)
    try:
        assert fig.axes[0].name == "3d"
    finally:
        plt.close(fig)
    low = ss.lifecycle_cost(10000.0, 20000.0, 0.05, 15, 0.05)["total_pv"]
    high = ss.lifecycle_cost(10000.0, 20000.0, 0.40, 15, 0.05)["total_pv"]
    assert high > low


def test_app_download_bytes_and_lifecycle_view():
    out = app.seasonal_view("Toy", -10.0, 20.0, "17:2000:0.5,27:3000:0.8", price_per_kwh=0.2)
    plt.close(out["figure"])
    files = app.table_downloads(out["table"])
    assert files["csv"].decode("utf-8").splitlines()[0].count(",") >= 3
    assert json.loads(files["json"].decode("utf-8"))["summary"]["seasonal_cop"] > 0
    life = app.lifecycle_view(out["table"], 5000.0, 0.2, 10, discount_pct=5.0)
    expected = ss.lifecycle_cost(5000.0, out["table"].attrs["electric_kwh"], 0.2, 10, 0.05)["total_pv"]
    assert life["total_pv"] == pytest.approx(expected) and "Lifetime cost over 10 years" in life["title"]
    two = app.seasonal_view("Toy, Toy2", -10.0, 20.0, "17:2000:0.5,27:3000:0.8")
    plt.close(two["figure"])
    with pytest.raises(ValueError):
        app.lifecycle_view(two["table"], 5000.0, 0.2, 10)
