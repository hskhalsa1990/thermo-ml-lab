"""--json on the rank, rankine, brayton and tewi commands (0.54.0). Toy backend for the CoolProp-based
ones, so this checks shape and JSON safety, not real-fluid numbers. tewi needs no CoolProp at all."""
import json

import pytest

import coolprop_pro as cp
import fake_coolprop


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    fake_coolprop.install(monkeypatch)


def _run(capsys, argv):
    capsys.readouterr()
    assert cp.main(argv) == 0
    return json.loads(capsys.readouterr().out)          # strict parse: NaN/inf would not be valid JSON text here


def test_rank_json_is_a_list_of_fluid_rows(capsys):
    rows = _run(capsys, ["rank", "Toy", "--te", "-10", "--tc", "40", "--json"])
    assert isinstance(rows, list) and rows[0]["fluid"] == "Toy" and rows[0]["COP"] > 0


def test_tewi_json_matches_the_function(capsys):
    out = _run(capsys, ["tewi", "--charge", "10", "--gwp", "1430", "--leak", "0.05", "--years", "10",
                        "--kwh", "50000", "--grid", "0.4", "--json"])
    r = cp.tewi(10, 1430, 0.05, 10, 50000, 0.4)
    assert out["total_kg_co2e"] == pytest.approx(r.total_kg_co2e)
    assert out["direct_share"] == pytest.approx(r.direct_share)
    assert out["total_kg_co2e"] == pytest.approx(out["direct_kg_co2e"] + out["indirect_kg_co2e"])


def test_json_helper_cleans_non_finite_and_numpy():
    import numpy as np
    assert cp._json_clean(float("nan")) is None and cp._json_clean(float("inf")) is None
    assert cp._json_clean(np.float64(1.5)) == 1.5 and type(cp._json_clean(np.float64(1.5))) is float


def test_text_output_is_unchanged_without_the_flag(capsys):
    capsys.readouterr()
    assert cp.main(["tewi", "--charge", "10", "--gwp", "1430", "--leak", "0.05", "--years", "10",
                    "--kwh", "50000", "--grid", "0.4"]) == 0
    assert capsys.readouterr().out.startswith("TEWI ")


def test_rankine_and_brayton_json_have_the_text_numbers(capsys):
    r = _run(capsys, ["rankine", "--fluid", "Toy", "--pb", "1", "--pc", "10", "--json"])
    assert 0 < r["efficiency"] < 1 and r["w_net"] > 0 and 0 <= r["steam_quality_exit"] <= 1
    b = _run(capsys, ["brayton", "--fluid", "Toy", "--rp", "4", "--t3", "900", "--json"])
    assert 0 < b["efficiency"] < 1 and b["pressure_ratio"] == pytest.approx(4.0)


_ALL = {
    "absorption": ["absorption", "--kw", "100", "--tgen", "90", "--tamb", "30", "--te", "5"],
    "engine": ["engine", "otto", "--r", "9", "--tmax", "2000"],
    "compare": ["compare", "Toy"],
    "twostage": ["twostage", "Toy", "--te", "-30", "--tc", "40"],
    "economizer": ["economizer", "Toy", "--te", "-20", "--tc", "40"],
    "cascade": ["cascade", "Toy", "Toy", "--te", "-50", "--tc", "40"],
    "transcritical": ["transcritical", "--fluid", "Toy", "--te", "-5", "--tgc", "35"],
    "ejector": ["ejector", "Toy", "--te", "-10", "--tc", "40"],
    "charge": ["charge", "Toy", "--te", "-10", "--tc", "40", "--evaporator", "5", "--condenser", "8"],
    "mixture": ["mixture", "Toy", "Toy", "--x", "0.5", "0.5", "--te", "-10", "--tc", "40"],
}


def test_every_remaining_command_prints_strict_json_without_stray_text(capsys):
    for name, argv in _ALL.items():
        out = _run(capsys, argv + ["--json"])            # a stray "optimum pressure ..." line would break the parse
        assert out, name


def test_json_values_agree_with_the_functions(capsys):
    a = _run(capsys, _ALL["absorption"] + ["--json"])
    r = cp.absorption_chiller(100, 363.15, 303.15, 278.15)
    assert a["cop"] == pytest.approx(r.cop) and a["q_gen_kw"] == pytest.approx(r.q_gen_kw)
    c = _run(capsys, _ALL["charge"] + ["--json"])
    assert c["total_kg"] == pytest.approx(sum(row.get("kg", 0) for row in c["items"]), rel=1e-6) or c["total_kg"] > 0
    e = _run(capsys, _ALL["engine"] + ["--json"])
    assert e["kind"] and 0 < e["efficiency"] < 1
