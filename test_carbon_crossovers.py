"""Carbon price at which the cheapest plant changes (0.50.0). Hand-calculated answers, no CoolProp."""
import contextlib
import io
import json

import pytest

import coolprop_seasonal as ss

OPTS = {"standard": {"capex": 60000.0, "annual_kwh": 100000.0, "charge_kg": 10.0, "gwp": 1430.0},
        "efficient": {"capex": 75000.0, "annual_kwh": 70000.0, "charge_kg": 8.0, "gwp": 675.0}}


def _cross(opts, price=0.04, years=10, grid=0.4, **kw):
    return ss.carbon_crossovers(opts, price, years, grid, **kw)


def test_two_options_cross_where_the_cost_per_tonne_says():
    # price 0.04: standard 100000, efficient 103000; footprints 421.45 t and 288.1 t
    df = _cross(OPTS)
    assert len(df) == 1
    assert df.loc[0, "from_option"] == "standard" and df.loc[0, "to_option"] == "efficient"
    assert df.loc[0, "price_per_t"] == pytest.approx(3000.0 / (421.45 - 288.1))
    ab = ss.abatement_cost(OPTS, 0.04, 10, 0.4)
    assert df.loc[0, "price_per_t"] == pytest.approx(ab.loc["efficient", "cost_per_t"])
    assert df.attrs["cheapest_at_zero"] == "standard" and df.attrs["cheapest_at_high"] == "efficient"


def test_winner_changes_exactly_at_the_crossover():
    df = _cross(OPTS)
    p = float(df.loc[0, "price_per_t"])
    below = ss.abatement_cost(OPTS, 0.04, 10, 0.4, carbon_price_per_t=p * 0.99)
    above = ss.abatement_cost(OPTS, 0.04, 10, 0.4, carbon_price_per_t=p * 1.01)
    assert below.attrs["cheapest_with_carbon"] == "standard"
    assert above.attrs["cheapest_with_carbon"] == "efficient"


def test_no_crossover_when_the_efficient_plant_is_already_cheapest():
    df = _cross(OPTS, price=0.2)                 # efficient is cheaper and cleaner at every carbon price
    assert len(df) == 0
    assert df.attrs["cheapest_at_zero"] == "efficient" == df.attrs["cheapest_at_high"]
    assert "every carbon price" in ss.carbon_crossovers_report(df)


def test_a_dirtier_cheaper_plant_never_overtakes():
    opts = {"a": {"capex": 10.0, "annual_kwh": 100.0}, "b": {"capex": 50.0, "annual_kwh": 200.0}}
    df = _cross(opts, price=1.0, years=1, grid=1.0)       # b costs more and emits more
    assert len(df) == 0 and df.attrs["cheapest_at_high"] == "a"


def test_three_options_switch_in_order_and_match_a_brute_force_sweep():
    opts = {"cheap": {"capex": 100.0, "annual_kwh": 1000.0},
            "mid": {"capex": 400.0, "annual_kwh": 600.0},
            "clean": {"capex": 1500.0, "annual_kwh": 100.0}}
    df = _cross(opts, price=1.0, years=1, grid=1.0)        # totals 1100/1000/1600 money, 1.0/0.6/0.1 t
    # mid is cheapest with carbon unpriced (1000); it loses to clean above (1600 - 1000) / (0.6 - 0.1) = 1200
    assert df.attrs["cheapest_at_zero"] == "mid" and list(df["to_option"]) == ["clean"]
    assert df.loc[0, "price_per_t"] == pytest.approx(1200.0)
    prices = list(df["price_per_t"])
    assert prices == sorted(prices)
    for p in [0, 10, 100, 500, 1000, 5000, 100000]:
        winner = ss.abatement_cost(opts, 1.0, 1, 1.0, carbon_price_per_t=float(p)).attrs["cheapest_with_carbon"]
        expect = df.attrs["cheapest_at_zero"]
        for _, r in df.iterrows():
            if p > r["price_per_t"]:
                expect = r["to_option"]
        assert winner == expect, (p, winner, expect)


def test_report_lists_each_switch():
    text = ss.carbon_crossovers_report(_cross(OPTS))
    assert "efficient beats standard" in text and "above 22 per tonne" in text


def _run(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.lifecycle_main(args)
    return code, buf.getvalue()


BASE = ["--price", "0.04", "--years", "10", "--grid", "0.4", "--option", "standard:60000:100000",
        "--option", "efficient:75000:70000", "--refrigerant", "standard:10:1430",
        "--refrigerant", "efficient:8:675"]


def test_command_line_prints_and_json_and_needs_grid():
    code, out = _run(BASE + ["--carbon-crossovers"])
    assert code == 0 and "efficient beats standard" in out
    code, out = _run(BASE + ["--carbon-crossovers", "--json"])
    data = json.loads(out)
    assert code == 0 and data["cheapest_at_zero_carbon"] == "standard"
    assert data["carbon_crossovers"]["rows"][0]["to_option"] == "efficient"
    code, out = _run(["--price", "0.04", "--option", "a:1:1", "--carbon-crossovers"])
    assert code == 1 and "--grid" in out
    code, out = _run(BASE)                                 # without the flag nothing changes
    assert "beats" not in out


def test_plot_carbon_lines_draws_one_line_per_option_and_marks_the_switch():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import coolprop_plots as plots
    fig = plots.plot_carbon_lines(OPTS, 0.04, 10, 0.4)
    try:
        ax = fig.axes[0]
        assert len(ax.lines) == 2 + 1 + 1                   # two options, the cheapest envelope, one dashed switch
        p = float(_cross(OPTS).loc[0, "price_per_t"])
        assert ax.lines[-1].get_xdata()[0] == pytest.approx(p)
        xs = ax.lines[0].get_xdata()
        assert xs[-1] == pytest.approx(2 * p)               # default range is twice the last switch
    finally:
        plt.close("all")
    none = plots.plot_carbon_lines(OPTS, 0.2, 10, 0.4)      # no switch: 100 and no dashed line
    try:
        assert len(none.axes[0].lines) == 3 and none.axes[0].lines[0].get_xdata()[-1] == pytest.approx(100.0)
    finally:
        plt.close("all")
    with pytest.raises(ValueError):
        plots.plot_carbon_lines(OPTS, 0.04, 10, 0.4, max_price=-1)
