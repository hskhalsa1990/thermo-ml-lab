"""The cycle pages' download buttons (0.56.0): bytes only, so no Streamlit is needed. Toy backend."""
import json

import pytest

import coolprop_app as app
import fake_coolprop


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fake_coolprop.install(monkeypatch)


CASES = {
    "vapor": dict(t_evap=263.0, t_cond=313.0, superheat=3, subcool=2),
    "rankine": dict(p_boiler=2.0e6, p_cond=2.0e5, t_turbine_in=370.0),
    "brayton": dict(p_low=2.0e5, p_high=8.0e5, t_in=300.0, t_turbine_in=600.0),
    "engine": dict(r=9.0, variant="otto", t_max=2000.0),
    "rank": dict(fluids=["A", "B"], t_evap=263.0, t_cond=313.0),
    "cascade": dict(fluid_high="Toy", t_evap=255.0, t_cond=330.0, t_inter=290.0),
    "absorption": dict(q_evap_kw=100.0, t_gen=363.15, t_amb=303.15, t_evap=280.15),
}


def test_every_kind_gives_strict_json_and_csv_when_there_is_a_table():
    for kind, p in CASES.items():
        res = app.run_cycle(kind, "Toy", **p)
        files = app.result_downloads(res)
        doc = json.loads(files["json"].decode("utf-8"))
        assert doc["title"] == res["title"] and doc["metrics"] == res["metrics"], kind
        assert ("csv" in files) == (res["table"] is not None), kind
        if "csv" in files:
            assert files["csv"].decode("utf-8").count("\n") >= 2, kind


def test_vapor_numbers_sizing_and_exergy_are_included():
    res = app.run_cycle("vapor", "Toy", duty_kw=50.0, t0=303.15, t_cold=268.15, t_evap=263.0, t_cond=313.0)
    doc = json.loads(app.result_downloads(res)["json"])
    assert doc["numbers"]["COP"] > 0 and doc["sizing"] and 0 < doc["exergetic_efficiency"] < 1


def test_non_finite_numbers_become_null():
    res = app.run_cycle("vapor", "Toy", t_evap=263.0, t_cond=313.0)
    res["result"].t_discharge = float("nan")
    assert json.loads(app.result_downloads(res)["json"])["numbers"]["t_discharge"] is None
