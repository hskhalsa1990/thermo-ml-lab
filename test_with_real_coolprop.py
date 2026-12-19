"""Physics checks. Skipped automatically when CoolProp is not installed (pip install CoolProp)."""
import pytest

pytest.importorskip("CoolProp")
import coolprop_pro as cp  # noqa: E402


def test_water_critical_point():
    assert cp.fluid_info("Water")["Tcrit"] == pytest.approx(647.096, abs=0.01)


def test_r134a_cycle_is_plausible():
    c = cp.vapor_compression_cycle("R134a", 263.15, 313.15, superheat=5, subcool=5, eta_isentropic=0.7)
    assert 2.5 < c.COP < 6
    assert c.COP < c.COP_carnot
    assert c.q_cond == pytest.approx(c.q_evap + c.w_comp, rel=1e-9)


def test_rankine_steam_efficiency_is_plausible():
    r = cp.rankine_cycle("Water", 8e6, 10e3, t_turbine_in=773.15)
    assert 0.30 < r.efficiency < 0.45


def test_rank_refrigerants_real():
    df = cp.rank_refrigerants(["R134a", "R290", "Water"], 263.15, 313.15)
    assert df.loc["R134a", "COP"] > 2.5
    assert df.loc["R134a", "pressure_ratio"] > 1


def test_reheat_helps_steam_cycle():
    base = cp.rankine_cycle("Water", 8e6, 10e3, t_turbine_in=773.15)
    rh = cp.rankine_cycle("Water", 8e6, 10e3, t_turbine_in=773.15, p_reheat=1.5e6)
    assert rh.steam_quality_exit > base.steam_quality_exit  # drier exhaust is the main benefit


def test_ihx_raises_discharge_temperature_and_conserves_energy():
    kw = dict(superheat=5, subcool=3, eta_isentropic=0.7)
    base = cp.vapor_compression_cycle("R134a", 263.15, 313.15, **kw)
    ihx = cp.vapor_compression_cycle("R134a", 263.15, 313.15, ihx_eff=0.5, **kw)
    assert ihx.t_discharge > base.t_discharge
    assert ihx.q_cond == pytest.approx(ihx.q_evap + ihx.w_comp, rel=1e-9)


def test_regeneration_improves_steam_efficiency():
    base = cp.rankine_cycle("Water", 8e6, 10e3, t_turbine_in=773.15)
    reg = cp.rankine_regen_cycle("Water", 8e6, 8e5, 10e3, t_turbine_in=773.15)
    assert reg.efficiency > base.efficiency
    assert 0 < reg.states[6]["y"] < 0.4


def test_brayton_air_and_regeneration():
    b = cp.brayton_cycle("Air", 101325.0, 101325.0 * 8, 300.0, 1300.0)
    assert 0.35 < b.efficiency < 0.55 and 0.3 < b.back_work_ratio < 0.6
    g = cp.brayton_cycle("Air", 101325.0, 101325.0 * 4, 300.0, 1300.0, regen_eff=0.8)
    plain = cp.brayton_cycle("Air", 101325.0, 101325.0 * 4, 300.0, 1300.0)
    assert g.efficiency > plain.efficiency   # regeneration pays off at low pressure ratio


def test_co2_transcritical_has_pressure_optimum():
    p_best, df = cp.optimal_gas_cooler_pressure("CO2", 268.15, 308.15)
    assert 7.5e6 < p_best < 12e6          # textbook optimum for ~35 C gas-cooler exit
    c = cp.transcritical_cycle("CO2", 268.15, p_best, 308.15)
    assert 2.0 < c.COP < 5.0


def test_exergy_r134a_breakdown():
    c = cp.vapor_compression_cycle("R134a", 263.15, 313.15, superheat=5, subcool=3)
    ex = cp.exergy_analysis(c, t0=303.15, t_cold=268.15)
    assert 0.2 < ex.efficiency < 0.7
    assert (ex.table["destruction_kJ_kg"] > -1e-6).all()   # second law: no negative destruction
    assert ex.table["destruction_kJ_kg"].idxmax() in ("compressor", "expansion valve", "condenser / gas cooler")


def test_two_stage_beats_single_stage_at_high_lift():
    r = cp.two_stage_cycle("R134a", 243.15, 313.15)   # -30 C evaporating, 40 C condensing
    assert r.COP > r.COP_single_stage
    p_best, _ = cp.optimal_intermediate_pressure("R134a", 243.15, 313.15)
    assert r.states[1]["P"] < p_best < r.states[4]["P"]


def test_orc_r245fa_recuperator_helps_and_wet_fluid_refused():
    kw = dict(p_boiler=1.5e6, p_cond=2.0e5, t_turbine_in=400.0)
    plain = cp.orc_cycle("R245fa", **kw)
    rec = cp.orc_cycle("R245fa", recup_eff=0.8, **kw)
    assert 0.03 < plain.efficiency < 0.2 and rec.efficiency > plain.efficiency
    with pytest.raises(ValueError):
        cp.orc_cycle("Water", 8e6, 10e3, recup_eff=0.8)   # steam exhaust is wet: no recuperation


# ---- 0.16.0 (written without CoolProp available: run these first on your machine)
def test_real_cascade_beats_single_stage_at_minus_60():
    r = cp.cascade_cycle("R23", "R134a", 213.15, 313.15)
    assert 0 < r.COP < r.COP_carnot
    t_best, df = cp.optimal_cascade_temperature("R23", "R134a", 213.15, 313.15)
    assert df["COP"].max() >= r.COP - 1e-9


def test_real_mixture_has_glide():
    m = cp.mixture_cycle(["R32", "R134a"], [0.3, 0.7], 273.15, 313.15)
    assert m.glide_evap > 0.3 and m.COP < m.cop_lorenz
    assert m.q_cond == pytest.approx(m.q_evap + m.w_comp)


# ---- 0.17.0 (written without CoolProp available: run these first on your machine)
def test_real_economizer_helps_at_high_pressure_ratio():
    p_best, df = cp.optimal_economizer_pressure("R134a", 243.15, 313.15)
    r = cp.economizer_cycle("R134a", 243.15, 313.15, p_best)
    assert 0 < r.inj_ratio < 1 and r.t_discharge > 313.15
    assert r.COP >= r.COP_single_stage * 0.99      # at a -30/40 C lift the economiser should not lose COP


# ---- 0.18.0 (written without CoolProp available: run these first on your machine)
def test_real_ejector_lifts_suction_pressure():
    r = cp.ejector_cycle("R134a", 263.15, 313.15, superheat=5, subcool=3)
    assert r.p_evap < r.p_diffuser < r.p_cond and r.omega > 0
    assert r.states[7]["x"] == pytest.approx(1.0 / (1.0 + r.omega), abs=1e-6)
    assert r.cop_gain > -0.02          # an ejector in place of the valve should not cost COP at -10/40 C


# ---- 0.19.0 (written without CoolProp available: run these first on your machine)
def test_real_co2_ejector_beats_valve():
    p_best, df = cp.optimal_ejector_gas_cooler_pressure("CO2", 268.15, 308.15)
    r = cp.ejector_cycle("CO2", 268.15, 308.15, p_gas_cooler=p_best)
    pcrit = cp.fluid_info("CO2")["pcrit"]
    assert r.p_evap < r.p_diffuser < pcrit < r.p_cond
    assert r.states[7]["x"] == pytest.approx(1.0 / (1.0 + r.omega), abs=1e-6)
    assert r.cop_gain > 0.0            # at 0 C evaporating and 35 C gas-cooler outlet an ejector should help CO2


# ---- 0.20.0 (written without CoolProp available: run these first on your machine)
def test_real_charge_estimate_is_plausible():
    r = cp.charge_estimate("R134a", 263.15, 313.15, evaporator_l=3.0, condenser_l=4.0, liquid_line_l=1.0,
                           suction_line_l=2.0, discharge_line_l=0.5, receiver_l=3.0, superheat=5, subcool=3)
    assert r.breakdown["liquid_line"] == pytest.approx(1.1, rel=0.1)   # 1 L of R134a liquid near 40 C is about 1.1 kg
    assert 1.0 < r.total_kg < 6.0 and cp.gwp100("R134a") == pytest.approx(1430, rel=0.2)


# ---- 0.27.1 (written without CoolProp available: run these first on your machine)
def test_real_seasonal_cop_is_bounded_by_bin_cops():
    import coolprop_seasonal as ss
    bins = [(288.15, 2000, 0.5), (298.15, 3000, 0.8), (308.15, 800, 1.0)]
    df = ss.seasonal_performance("R134a", bins, 263.15, 50.0, approach=8.0, cd=0.0, superheat=5, subcool=3)
    body = df.drop(index="TOTAL")
    assert list(body["COP_full_load"]) == sorted(body["COP_full_load"], reverse=True)   # hotter ambient, lower COP
    lo, hi = body["COP_full_load"].min() * 0.92, body["COP_full_load"].max() * 0.92      # 0.92 = default motor efficiency
    assert lo <= df.attrs["seasonal_cop"] <= hi
    assert 2.0 < df.attrs["seasonal_cop"] < 6.0
    worse = ss.seasonal_performance("R134a", bins, 263.15, 50.0, cd=0.3, superheat=5, subcool=3)
    assert worse.attrs["seasonal_cop"] < df.attrs["seasonal_cop"]


def test_real_compare_fluids_seasonal_and_failure_note():
    import numpy as np
    import coolprop_seasonal as ss
    bins = [(288.15, 2000, 0.5), (298.15, 3000, 0.8), (308.15, 800, 1.0)]
    tab = ss.compare_fluids_seasonal(["R134a", "R290", "R32", "CO2"], bins, 263.15, 50.0,
                                     charges={"R134a": 5.0, "R290": 5.0, "R32": 5.0, "CO2": 5.0},
                                     grid_kg_co2_per_kwh=0.0, years=15, superheat=5, subcool=3)
    # CO2 cannot condense at 35 to 45 C (critical point 31 C): it must be a NaN row with a reason, not a crash
    assert np.isnan(tab.loc["CO2", "seasonal_COP"]) and "critical" in tab.loc["CO2", "note"]
    ok = tab.drop(index="CO2")
    assert ok["seasonal_COP"].between(2.0, 6.0).all()
    assert list(ok["seasonal_COP"]) == sorted(ok["seasonal_COP"], reverse=True)
    # with a zero grid factor only leakage counts, so the low-GWP fluid must win
    assert tab.loc["R290", "TEWI_t_CO2e"] < tab.loc["R134a", "TEWI_t_CO2e"]
    assert tab.loc["R134a", "direct_share"] == pytest.approx(1.0)
