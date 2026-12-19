"""Lifetime-cost report, command-line flags and the app's tornado helper (0.38.0). No CoolProp needed."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import pytest

import coolprop_app as app
import coolprop_seasonal as ss


def _table(kwh=20000.0):
    df = pd.DataFrame({"x": [1.0]})
    df.attrs["electric_kwh"] = kwh
    return df


def test_lifecycle_report_matches_hand_numbers():
    text = ss.lifecycle_report(_table(1000.0), 100.0, 0.2, 1, 0.10, 10.0)
    assert f"{100 + 210 / 1.1:,.0f}" in text and "capital 100" in text
    assert text.count("\n    ") == 3            # three driver lines


def test_lifecycle_report_needs_single_fluid_table():
    with pytest.raises(ValueError):
        ss.lifecycle_report(pd.DataFrame({"x": [1.0]}), 1.0, 1.0, 1)


def test_cli_rejects_capex_without_price_and_with_several_fluids(capsys):
    argv = ["R134a", "--te", "-10", "--kw", "20", "--bins", "20:1000:0.5", "--capex", "5000"]
    assert ss.main(argv) == 1 and "--price" in capsys.readouterr().out
    assert ss.main(["R134a", "R32"] + argv[1:] + ["--price", "0.2"]) == 1
    assert "single fluid" in capsys.readouterr().out


def test_app_tornado_helper():
    fig = app.lifecycle_tornado_view(_table(), 5000.0, 0.2, 10, discount_pct=5.0)
    try:
        assert len(fig.axes[0].get_yticklabels()) == 6
    finally:
        plt.close(fig)
    with pytest.raises(ValueError):
        app.lifecycle_tornado_view(pd.DataFrame({"x": [1.0]}), 1.0, 1.0, 1)
