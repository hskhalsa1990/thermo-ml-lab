import pytest

import coolprop_pro as cp


def test_carnot_cop():
    assert cp.carnot_cop(263.15, 313.15) == pytest.approx(5.263, abs=1e-3)
    with pytest.raises(ValueError):
        cp.carnot_cop(300, 290)


def test_cycle_metrics_arithmetic():
    m = cp.cycle_metrics(h1=400e3, h2s=440e3, h3=250e3, eta_isentropic=0.8)
    assert m["h2"] == pytest.approx(450e3)
    assert m["q_evap"] == pytest.approx(150e3)
    assert m["w_comp"] == pytest.approx(50e3)
    assert m["COP"] == pytest.approx(3.0)
    assert m["q_cond"] == pytest.approx(200e3)
    assert m["COP_heating"] == pytest.approx(m["COP"] + 1)  # energy balance


def test_cycle_metrics_rejects_bad_input():
    with pytest.raises(ValueError):
        cp.cycle_metrics(400e3, 440e3, 250e3, eta_isentropic=1.5)
    with pytest.raises(ValueError):
        cp.cycle_metrics(400e3, 390e3, 250e3)  # compressor would produce work


def test_rankine_metrics():
    m = cp.rankine_metrics(h1=200e3, h2=205e3, h3=3000e3, h4=2000e3)
    assert m["w_net"] == pytest.approx(995e3)
    assert m["efficiency"] == pytest.approx(995 / 2795)
    assert m["back_work_ratio"] == pytest.approx(0.005)
    with pytest.raises(ValueError):
        cp.rankine_metrics(200e3, 205e3, 3000e3, 3100e3)


def test_rankine_reheat_metrics():
    m = cp.rankine_reheat_metrics(h1=200e3, h2=205e3, h3=3300e3, h4=2900e3, h5=3400e3, h6=2300e3)
    assert m["w_turbine"] == pytest.approx(400e3 + 1100e3)
    assert m["q_in"] == pytest.approx(3095e3 + 500e3)
    assert m["w_net"] == pytest.approx(1500e3 - 5e3)
    assert m["efficiency"] == pytest.approx(m["w_net"] / m["q_in"])
    with pytest.raises(ValueError):
        cp.rankine_reheat_metrics(200e3, 205e3, 3300e3, 2900e3, 2800e3, 2300e3)  # "reheat" that cools


def test_version_string():
    assert cp.__version__.count(".") == 2


def test_cycle_metrics_with_internal_heat_exchanger():
    # IHX moves 10 kJ/kg from the liquid to the suction vapour: h1e=390 -> h1=400, h3c=260 -> h3=250
    m = cp.cycle_metrics(h1=400e3, h2s=440e3, h3=250e3, eta_isentropic=0.8, h_evap_out=390e3, h_cond_out=260e3)
    assert m["q_evap"] == pytest.approx(140e3)
    assert m["q_cond"] == pytest.approx(450e3 - 260e3)
    assert m["q_cond"] == pytest.approx(m["q_evap"] + m["w_comp"])  # first law holds with the IHX


def test_rankine_regen_metrics():
    m = cp.rankine_regen_metrics(h1=200e3, h2=205e3, h3=600e3, h4=610e3, h5=3300e3, h6=2800e3, h7=2200e3)
    y = (600 - 205) / (2800 - 205)
    assert m["y"] == pytest.approx(y)
    assert m["w_turbine"] == pytest.approx(500e3 + (1 - y) * 600e3)
    assert m["w_pump"] == pytest.approx((1 - y) * 5e3 + 10e3)
    assert m["q_in"] == pytest.approx(2690e3)
    assert m["efficiency"] == pytest.approx(m["w_net"] / m["q_in"])
    with pytest.raises(ValueError):
        cp.rankine_regen_metrics(200e3, 205e3, 3000e3, 3010e3, 3300e3, 2800e3, 2200e3)  # y > 1


def test_brayton_metrics():
    m = cp.brayton_metrics(h1=300e3, h2=600e3, h3=1500e3, h4=1000e3)
    assert m["w_net"] == pytest.approx(500e3 - 300e3)
    assert m["q_in"] == pytest.approx(900e3)
    assert m["efficiency"] == pytest.approx(200 / 900)
    assert m["back_work_ratio"] == pytest.approx(0.6)
    r = cp.brayton_metrics(300e3, 600e3, 1500e3, 1000e3, h_regen_in=800e3)
    assert r["q_in"] == pytest.approx(700e3) and r["efficiency"] > m["efficiency"]
    with pytest.raises(ValueError):
        cp.brayton_metrics(300e3, 600e3, 1500e3, 1000e3, h_regen_in=1100e3)  # beyond exhaust enthalpy
    with pytest.raises(ValueError):
        cp.brayton_metrics(300e3, 900e3, 1500e3, 1400e3)                       # compressor eats the turbine


def test_air_standard_otto_matches_textbook_formula():
    r, g = 9.0, 1.4
    res = cp.air_standard_cycle(r, 300.0, 101325.0, rp=3.0)
    assert res.kind == "otto" and res.efficiency == pytest.approx(1 - r ** (1 - g))
    assert res.q_in - res.q_out == pytest.approx(res.w_net)
    assert res.states[2]["T"] == pytest.approx(300.0 * r ** 0.4)
    assert res.states[5]["v"] == pytest.approx(res.states[1]["v"])
    o = cp.otto_cycle(r, 300.0, 101325.0, t_max=2000.0)
    assert o.states[3]["T"] == pytest.approx(2000.0) and o.efficiency == pytest.approx(res.efficiency)


def test_air_standard_diesel_and_dual():
    r, g, rc = 18.0, 1.4, 2.0
    d = cp.air_standard_cycle(r, 300.0, 101325.0, rc=rc)
    expected = 1 - (rc ** g - 1) / (g * r ** (g - 1) * (rc - 1))
    assert d.kind == "diesel" and d.efficiency == pytest.approx(expected)
    otto = cp.air_standard_cycle(r, 300.0, 101325.0, rp=2.0)
    assert d.efficiency < otto.efficiency                      # same r: Otto is more efficient
    dual = cp.air_standard_cycle(r, 300.0, 101325.0, rp=1.5, rc=1.3)
    assert dual.kind == "dual" and d.efficiency < dual.efficiency < otto.efficiency
    di = cp.diesel_cycle(r, 300.0, 101325.0, t_max=1800.0)
    assert di.states[4]["T"] == pytest.approx(1800.0) and di.states[4]["P"] == pytest.approx(di.states[3]["P"])
    assert dual.mep > 0 and dual.states[3]["P"] == pytest.approx(dual.states[2]["P"] * 1.5)


def test_air_standard_rejects_bad_input():
    for kw in (dict(r=1.0, rp=2.0), dict(r=9.0), dict(r=9.0, rp=0.5), dict(r=9.0, rc=0.9, rp=2.0),
               dict(r=9.0, rp=2.0, gamma=1.0)):
        with pytest.raises(ValueError):
            cp.air_standard_cycle(**kw)
    with pytest.raises(ValueError):
        cp.otto_cycle(9.0, 300.0, 101325.0, t_max=500.0)       # below end-of-compression temperature


# ---- 0.16.0: absorption chiller and mixture naming (no CoolProp needed)
def test_absorption_cop_max_formula():
    # (1 - 303.15/363.15) * 280.15 / (303.15 - 280.15)
    assert cp.absorption_cop_max(363.15, 303.15, 280.15) == pytest.approx(2.0124, abs=1e-3)
    with pytest.raises(ValueError):
        cp.absorption_cop_max(300, 310, 280)     # generator colder than ambient
    with pytest.raises(ValueError):
        cp.absorption_cop_max(363, 303, 310)     # evaporator warmer than ambient


def test_absorption_chiller_balance():
    r = cp.absorption_chiller(100.0, 363.15, 303.15, 280.15, eta_ii=0.35)
    assert r.cop == pytest.approx(0.35 * r.cop_max)
    assert r.q_gen_kw == pytest.approx(100.0 / r.cop)
    assert r.q_reject_kw == pytest.approx(r.q_evap_kw + r.q_gen_kw)       # first law
    assert cp.absorption_chiller(100.0, 363.15, 303.15, 280.15, cop=0.7).eta_ii == pytest.approx(0.7 / r.cop_max)
    with pytest.raises(ValueError):
        cp.absorption_chiller(100.0, 363.15, 303.15, 280.15, cop=5.0)     # above the reversible limit
    with pytest.raises(ValueError):
        cp.absorption_chiller(-1.0, 363.15, 303.15, 280.15)


def test_mixture_string():
    assert cp.mixture_string(["R32", "R134a"], [0.3, 0.7]) == "R32[0.3]&R134a[0.7]"
    assert cp.mixture_string(["A", "B"], [1, 3]) == "A[0.25]&B[0.75]"     # normalised
    with pytest.raises(ValueError):
        cp.mixture_string(["A"], [1.0])
    with pytest.raises(ValueError):
        cp.mixture_string(["A", "B"], [0.5, 0.0])


# ---- 0.20.0: TEWI (no CoolProp needed)
def test_tewi_arithmetic():
    r = cp.tewi(10.0, 1430.0, 0.05, 15, 40000.0, 0.4, recovery_eff=0.9)
    assert r.leakage_kg_co2e == pytest.approx(1430 * 10 * 0.05 * 15)               # 10725 kg CO2e
    assert r.end_of_life_kg_co2e == pytest.approx(1430 * 10 * 0.1)                 # 1430 kg CO2e
    assert r.indirect_kg_co2e == pytest.approx(40000 * 15 * 0.4)                   # 240000 kg CO2e
    assert r.total_kg_co2e == pytest.approx(r.direct_kg_co2e + r.indirect_kg_co2e)
    assert r.direct_kg_co2e == pytest.approx(r.leakage_kg_co2e + r.end_of_life_kg_co2e)
    assert r.refrigerant_leaked_kg == pytest.approx(7.5)
    assert r.direct_share == pytest.approx(r.direct_kg_co2e / r.total_kg_co2e)


def test_tewi_low_gwp_and_validation():
    hfc = cp.tewi(5.0, 1430.0, 0.1, 10, 1000.0, 0.3)
    co2 = cp.tewi(5.0, 1.0, 0.1, 10, 1000.0, 0.3)
    assert co2.direct_kg_co2e < 0.001 * hfc.direct_kg_co2e and co2.indirect_kg_co2e == hfc.indirect_kg_co2e
    assert cp.tewi(5.0, 1430.0, 0.0, 10, 0.0, 0.3, recovery_eff=1.0).total_kg_co2e == 0.0   # sealed, fully recovered, no power
    for bad in (dict(charge_kg=0.0), dict(years=0.0), dict(leak_rate_year=1.5), dict(recovery_eff=-0.1),
                dict(gwp=-1.0), dict(annual_kwh=-5.0), dict(grid_kg_co2_per_kwh=-0.1)):
        kw = dict(charge_kg=5.0, gwp=1430.0, leak_rate_year=0.05, years=10, annual_kwh=1000.0, grid_kg_co2_per_kwh=0.3)
        kw.update(bad)
        with pytest.raises(ValueError):
            cp.tewi(**kw)
