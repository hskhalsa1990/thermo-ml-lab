"""Option-vs-option investment table and the coolprop-lifecycle command (0.42.0). No CoolProp needed."""
import json
import math

import pytest

import coolprop_seasonal as ss

BASE = {"capex": 1000.0, "annual_kwh": 10000.0}
BETTER = {"capex": 3000.0, "annual_kwh": 6000.0, "maintenance_per_year": 100.0}


def test_investment_hand_calculation_without_discount():
    t = ss.compare_investments({"base": BASE, "better": BETTER}, 0.2, 10)
    r = t.loc["better"]
    assert t.attrs["baseline"] == "base" and list(t.index) == ["better"]
    assert r["extra_capex"] == pytest.approx(2000.0)
    assert r["year1_saving"] == pytest.approx(4000 * 0.2 - 100)          # 700
    assert r["total_saving"] == pytest.approx(7000.0) and r["npv"] == pytest.approx(5000.0)
    assert r["payback_years"] == pytest.approx(2000 / 700)
    assert sum(700.0 / (1 + r["irr"]) ** k for k in range(1, 11)) == pytest.approx(2000.0)


def test_investment_energy_escalates_but_maintenance_does_not():
    base = {"capex": 0.0, "annual_kwh": 1000.0, "maintenance_per_year": 50.0}
    opt = {"capex": 1200.0, "annual_kwh": 0.0, "maintenance_per_year": 50.0}
    t = ss.compare_investments({"b": base, "o": opt}, 1.0, 2, 0.0, 0.5)
    assert t.loc["o", "total_saving"] == pytest.approx(1000 + 1500)       # 1000 then 1500
    assert t.loc["o", "payback_years"] == pytest.approx(1 + 200 / 1500)
    # the extra maintenance saving (zero here) is flat: add 20 a year and the totals shift by 20 per year
    t2 = ss.compare_investments({"b": base, "o": dict(opt, maintenance_per_year=30.0)}, 1.0, 2, 0.0, 0.5)
    assert t2.loc["o", "total_saving"] == pytest.approx(2500 + 40)


def test_investment_agrees_with_the_single_saving_functions():
    t = ss.compare_investments({"b": BASE, "o": {"capex": 4000.0, "annual_kwh": 6000.0}}, 0.25, 12, 0.06, 0.03)
    r = t.loc["o"]
    assert r["payback_years"] == pytest.approx(ss.discounted_payback_years(3000.0, 1000.0, 0.06, 12, 0.03))
    assert r["irr"] == pytest.approx(ss.irr_of_saving(3000.0, 1000.0, 12, 0.03), abs=1e-9)


def test_investment_edge_cases():
    worse = {"capex": 2000.0, "annual_kwh": 12000.0}                         # dearer and thirstier
    t = ss.compare_investments({"b": BASE, "w": worse}, 0.2, 10)
    assert math.isinf(t.loc["w", "payback_years"]) and math.isnan(t.loc["w", "irr"]) and t.loc["w", "npv"] < 0
    assert "does not pay" in ss.investment_report(t) and "never" in ss.investment_report(t)
    same = {"capex": 1000.0, "annual_kwh": 8000.0}                           # equal capital, saves energy
    t = ss.compare_investments({"a": BASE, "b": same}, 0.2, 10)
    assert t.attrs["baseline"] == "a" and t.loc["b", "payback_years"] == 0.0 and math.isinf(t.loc["b", "irr"])
    assert ss.compare_investments({"only": BASE}, 0.2, 10).empty
    assert "nothing to compare" in ss.investment_report(ss.compare_investments({"only": BASE}, 0.2, 10))
    for bad in ({}, {"a": {"capex": 1.0}}):
        with pytest.raises(ValueError):
            ss.compare_investments(bad, 0.2, 10)
    with pytest.raises(ValueError):
        ss.compare_investments({"a": BASE}, 0.2, 0)


def test_parse_options():
    o = ss.parse_options(["std:60000:88919:1500", "eff:75000:62243"])
    assert o["std"] == {"capex": 60000.0, "annual_kwh": 88919.0, "maintenance_per_year": 1500.0}
    assert o["eff"]["maintenance_per_year"] == 0.0
    for bad in (["x:1"], ["x:1:2:3:4"], [":1:2"], ["x:a:2"], ["x:1:2", "x:3:4"]):
        with pytest.raises(ValueError):
            ss.parse_options(bad)


def test_lifecycle_command_text_and_json(capsys):
    argv = ["--price", "0.2", "--years", "10", "--discount", "5", "--option", "std:1000:10000",
            "--option", "eff:3000:6000:100"]
    assert ss.lifecycle_main(argv) == 0
    out = capsys.readouterr().out
    assert "Lifetime cost, present value" in out and "Against std (the least capital)" in out
    assert ss.lifecycle_main(argv + ["--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["baseline"] == "std" and data["lifecycle"]["rows"][0]["rank"] == 1
    assert data["investment"]["rows"][0]["option"] == "eff"


def test_lifecycle_command_reports_bad_input(capsys):
    assert ss.lifecycle_main(["--price", "0.2", "--option", "bad"]) == 1
    assert "must look like" in capsys.readouterr().out
    assert ss.lifecycle_main(["--price", "0.2", "--years", "0", "--option", "a:1:2"]) == 1
    with pytest.raises(SystemExit):
        ss.lifecycle_main(["--price", "0.2"])                                # --option is required
