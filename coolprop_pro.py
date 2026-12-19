"""coolprop_pro - engineering add-on for CoolProp.

Pure helpers (no CoolProp needed): cycle_metrics, rankine_metrics, carnot_cop.
Everything else calls CoolProp.PropsSI lazily, so importing this module never fails.
All units are SI: K, Pa, J/kg, J/kg/K.  Temperatures are absolute.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional, Sequence

import numpy as np

__version__ = "0.56.0"

__all__ = [
    "carnot_cop", "cycle_metrics", "rankine_metrics", "fluid_info",
    "saturation_dome", "compare_fluids", "vapor_compression_cycle",
    "cycle_path", "cycle_to_dict", "rankine_cycle", "CycleResult", "RankineResult",
    "rankine_reheat_metrics", "rank_refrigerants", "cycle_report", "sweep", "sweep_rankine", "rankine_regen_metrics", "brayton_cycle", "brayton_metrics", "transcritical_cycle", "optimal_gas_cooler_pressure", "exergy_analysis", "ExergyResult", "two_stage_cycle", "optimal_intermediate_pressure", "orc_cycle", "self_check", "default_checks", "size_plant", "air_standard_cycle", "otto_cycle", "diesel_cycle", "AirStandardResult", "TwoStageResult", "BraytonResult", "rankine_regen_cycle", "charge_estimate", "ChargeResult", "gwp100", "tewi", "TEWIResult", "ejector_cycle", "optimal_ejector_gas_cooler_pressure", "EjectorResult", "economizer_cycle", "optimal_economizer_pressure", "EconomizerResult", "cascade_cycle", "optimal_cascade_temperature", "CascadeResult", "absorption_chiller", "absorption_cop_max", "AbsorptionResult", "mixture_cycle", "mixture_string", "MixtureResult", "main",
]


def _ps():
    from CoolProp.CoolProp import PropsSI  # lazy: keeps the pure helpers importable
    return PropsSI


def _safe(fn, *args, default=np.nan):
    try:
        return fn(*args)
    except Exception:
        return default


# ----------------------------------------------------------------- pure maths
def carnot_cop(t_cold: float, t_hot: float) -> float:
    """Refrigeration COP of a reversible cycle between two reservoirs (kelvin)."""
    if t_hot <= t_cold or t_cold <= 0:
        raise ValueError("need 0 < t_cold < t_hot (kelvin)")
    return t_cold / (t_hot - t_cold)


def cycle_metrics(h1: float, h2s: float, h3: float, eta_isentropic: float = 1.0,
                  h_evap_out: Optional[float] = None, h_cond_out: Optional[float] = None) -> Dict[str, float]:
    """Vapour-compression metrics from enthalpies (J/kg).

    h1 compressor inlet, h2s isentropic compressor outlet, h3 expansion-valve inlet
    (the valve is isenthalpic, so h4 = h3).  With a suction-line heat exchanger pass
    h_evap_out (evaporator exit, below h1) and h_cond_out (condenser exit, above h3);
    without one they default to h1 and h3.
    """
    if not 0 < eta_isentropic <= 1:
        raise ValueError("eta_isentropic must be in (0, 1]")
    h2 = h1 + (h2s - h1) / eta_isentropic
    he = h1 if h_evap_out is None else h_evap_out
    hc = h3 if h_cond_out is None else h_cond_out
    q_evap, w, q_cond = he - h3, h2 - h1, h2 - hc
    if w <= 0 or q_evap <= 0:
        raise ValueError("non-physical cycle: compressor work and refrigeration effect must be positive")
    return {"h2": h2, "h4": h3, "q_evap": q_evap, "w_comp": w, "q_cond": q_cond,
            "COP": q_evap / w, "COP_heating": q_cond / w}


def rankine_metrics(h1: float, h2: float, h3: float, h4: float) -> Dict[str, float]:
    """Rankine metrics. 1 pump in, 2 pump out, 3 turbine in, 4 turbine out (J/kg)."""
    w_pump, w_turb, q_in = h2 - h1, h3 - h4, h3 - h2
    if q_in <= 0 or w_turb <= 0 or w_pump < 0:
        raise ValueError("non-physical Rankine cycle")
    w_net = w_turb - w_pump
    return {"w_pump": w_pump, "w_turbine": w_turb, "w_net": w_net, "q_in": q_in,
            "q_out": h4 - h1, "efficiency": w_net / q_in, "back_work_ratio": w_pump / w_turb}


def rankine_reheat_metrics(h1: float, h2: float, h3: float, h4: float, h5: float, h6: float) -> Dict[str, float]:
    """Rankine with one reheat. 1 pump in, 2 pump out, 3 HP turbine in, 4 HP out, 5 reheated, 6 LP out."""
    w_pump, w_turb = h2 - h1, (h3 - h4) + (h5 - h6)
    q_in = (h3 - h2) + (h5 - h4)
    if q_in <= 0 or w_turb <= 0 or w_pump < 0 or h5 < h4:
        raise ValueError("non-physical reheat Rankine cycle")
    w_net = w_turb - w_pump
    return {"w_pump": w_pump, "w_turbine": w_turb, "w_net": w_net, "q_in": q_in,
            "q_out": h6 - h1, "efficiency": w_net / q_in, "back_work_ratio": w_pump / w_turb}


def rankine_regen_metrics(h1: float, h2: float, h3: float, h4: float, h5: float, h6: float, h7: float) -> Dict[str, float]:
    """Rankine with one open feedwater heater (J/kg).

    1 condenser exit, 2 pump 1 out, 3 heater exit (saturated liquid), 4 pump 2 out (boiler inlet),
    5 turbine in, 6 extraction steam, 7 turbine out.  y is the extracted mass fraction.
    """
    if h6 <= h2:
        raise ValueError("extraction steam must be hotter than the feedwater")
    y = (h3 - h2) / (h6 - h2)
    if not 0 < y < 1:
        raise ValueError(f"non-physical extraction fraction y = {y:.3f}")
    w_turb = (h5 - h6) + (1 - y) * (h6 - h7)
    w_pump = (1 - y) * (h2 - h1) + (h4 - h3)
    q_in = h5 - h4
    if q_in <= 0 or w_turb <= w_pump:
        raise ValueError("non-physical regenerative Rankine cycle")
    w_net = w_turb - w_pump
    return {"y": y, "w_pump": w_pump, "w_turbine": w_turb, "w_net": w_net, "q_in": q_in,
            "q_out": (1 - y) * (h7 - h1), "efficiency": w_net / q_in, "back_work_ratio": w_pump / w_turb}


# --------------------------------------------------------------- fluid helpers
def fluid_info(fluid: str) -> Dict[str, float]:
    ps = _ps()
    return {"fluid": fluid, "Tcrit": ps("Tcrit", fluid), "pcrit": ps("pcrit", fluid),
            "Ttriple": ps("Ttriple", fluid), "molar_mass": ps("molar_mass", fluid)}


def saturation_dome(fluid: str, n: int = 120) -> Dict[str, np.ndarray]:
    """Saturated liquid/vapour properties from low reduced temperature up to just below critical."""
    ps = _ps()
    tc, tt = ps("Tcrit", fluid), ps("Ttriple", fluid)
    t = np.linspace(max(tt * 1.001, 0.45 * tc), tc * 0.9995, n)
    out = {"T": t, "P": np.array([_safe(ps, "P", "T", x, "Q", 0, fluid) for x in t])}
    for key, name in (("h", "H"), ("s", "S"), ("rho", "D")):
        out[key + "_l"] = np.array([_safe(ps, name, "T", x, "Q", 0, fluid) for x in t])
        out[key + "_v"] = np.array([_safe(ps, name, "T", x, "Q", 1, fluid) for x in t])
    return out


def compare_fluids(fluids: Sequence[str], T: float = 300.0, P: float = 101325.0):
    """Side-by-side table of key properties (pandas DataFrame). Failed lookups become NaN."""
    import pandas as pd
    ps = _ps()
    rows = []
    for f in fluids:
        rows.append({
            "fluid": f,
            "Tcrit_K": _safe(ps, "Tcrit", f),
            "pcrit_MPa": _safe(lambda: ps("pcrit", f) / 1e6),
            "Tnbp_K": _safe(ps, "T", "P", 101325.0, "Q", 0, f),
            "M_g_mol": _safe(lambda: ps("molar_mass", f) * 1000),
            "rho_kg_m3": _safe(ps, "D", "T", T, "P", P, f),
            "cp_kJ_kgK": _safe(lambda: ps("C", "T", T, "P", P, f) / 1000),
            "GWP100": _safe(ps, "GWP100", f),
        })
    return pd.DataFrame(rows).set_index("fluid")


# ------------------------------------------------------------------- cycles
@dataclass
class CycleResult:
    fluid: str
    states: Dict[int, Dict[str, float]]
    COP: float
    COP_carnot: float
    second_law_efficiency: float
    q_evap: float
    q_cond: float
    w_comp: float
    mass_flow_per_kw: float  # kg/s of refrigerant per kW of cooling
    p_evap: float = float("nan")
    p_cond: float = float("nan")
    pressure_ratio: float = float("nan")
    t_discharge: float = float("nan")      # compressor outlet temperature, K
    vol_capacity: float = float("nan")     # volumetric cooling capacity, J/m3 of suction vapour
    cop_heating: float = float("nan")      # q_cond / w_comp, for heat-pump duty

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.states).T.rename_axis("state")

    def to_dict(self) -> Dict[str, object]:
        """Plain-dict summary (scalars plus states) for JSON export."""
        out = {k: v for k, v in self.__dict__.items() if k != "states"}
        out["states"] = {str(k): dict(v) for k, v in self.states.items()}
        return out

    def save_csv(self, path: str) -> str:
        """Write the state table to a CSV file and return the path."""
        self.table().to_csv(path)
        return path


def vapor_compression_cycle(fluid: str, t_evap: float, t_cond: float, superheat: float = 0.0,
                            subcool: float = 0.0, eta_isentropic: float = 0.7,
                            ihx_eff: float = 0.0) -> CycleResult:
    """Vapour-compression refrigeration cycle. t_evap / t_cond are saturation temperatures (K).

    ihx_eff in [0, 1) adds a suction-line heat exchanger of that temperature effectiveness
    (vapour-side).  States 1-4 stay the main cycle points (1 = compressor inlet, 3 = valve inlet);
    states 5 (evaporator exit) and 6 (condenser exit) are added only when the exchanger is used.
    """
    if not 0 <= ihx_eff < 1:
        raise ValueError("ihx_eff must be in [0, 1)")
    if t_cond <= t_evap:
        raise ValueError("t_cond must be above t_evap")
    if t_evap <= 0 or superheat < 0 or subcool < 0:
        raise ValueError("t_evap must be > 0 K; superheat and subcool must be >= 0")
    ps = _ps()
    tcrit = _safe(ps, "Tcrit", fluid)
    if not np.isnan(tcrit) and t_cond >= tcrit:
        raise ValueError(f"t_cond ({t_cond:.1f} K) must be below the critical temperature ({tcrit:.1f} K); "
                         "use transcritical_cycle() for supercritical heat rejection")
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    p_c = ps("P", "T", t_cond, "Q", 0, fluid)

    if superheat > 0:
        t1 = t_evap + superheat
        h1, s1 = ps("H", "T", t1, "P", p_e, fluid), ps("S", "T", t1, "P", p_e, fluid)
    else:
        t1 = t_evap
        h1, s1 = ps("H", "P", p_e, "Q", 1, fluid), ps("S", "P", p_e, "Q", 1, fluid)
    h2s = ps("H", "P", p_c, "S", s1, fluid)

    if subcool > 0:
        t3 = t_cond - subcool
        h3, s3 = ps("H", "T", t3, "P", p_c, fluid), ps("S", "T", t3, "P", p_c, fluid)
    else:
        t3 = t_cond
        h3, s3 = ps("H", "P", p_c, "Q", 0, fluid), ps("S", "P", p_c, "Q", 0, fluid)

    h1e, t1e, h3c, t3c = h1, t1, h3, t3
    if ihx_eff > 0:
        if t3c <= t1e:
            raise ValueError("an internal heat exchanger needs condenser exit warmer than evaporator exit")
        t1 = t1e + ihx_eff * (t3c - t1e)
        h1, s1 = ps("H", "T", t1, "P", p_e, fluid), ps("S", "T", t1, "P", p_e, fluid)
        h3 = h3c - (h1 - h1e)
        t3 = _safe(ps, "T", "P", p_c, "H", h3, fluid)
        s3 = ps("S", "P", p_c, "H", h3, fluid)
        h2s = ps("H", "P", p_c, "S", s1, fluid)
    m = cycle_metrics(h1, h2s, h3, eta_isentropic,
                      h_evap_out=h1e if ihx_eff > 0 else None, h_cond_out=h3c if ihx_eff > 0 else None)
    h2 = m["h2"]
    states = {
        1: {"T": t1, "P": p_e, "h": h1, "s": s1, "x": float("nan")},
        2: {"T": ps("T", "P", p_c, "H", h2, fluid), "P": p_c, "h": h2,
            "s": ps("S", "P", p_c, "H", h2, fluid), "x": float("nan")},
        3: {"T": t3, "P": p_c, "h": h3, "s": s3, "x": float("nan")},
        4: {"T": t_evap, "P": p_e, "h": h3, "s": ps("S", "P", p_e, "H", h3, fluid),
            "x": ps("Q", "P", p_e, "H", h3, fluid)},
    }
    if ihx_eff > 0:
        states[5] = {"T": t1e, "P": p_e, "h": h1e, "s": ps("S", "P", p_e, "H", h1e, fluid), "x": float("nan")}
        states[6] = {"T": t3c, "P": p_c, "h": h3c, "s": ps("S", "P", p_c, "H", h3c, fluid), "x": float("nan")}
    cop_c = carnot_cop(t_evap, t_cond)
    rho1 = _safe(ps, "D", "T", t1, "P", p_e, fluid) if (superheat > 0 or ihx_eff > 0) else _safe(ps, "D", "P", p_e, "Q", 1, fluid)
    return CycleResult(fluid, states, m["COP"], cop_c, m["COP"] / cop_c, m["q_evap"], m["q_cond"],
                       m["w_comp"], 1000.0 / m["q_evap"], p_evap=p_e, p_cond=p_c,
                       pressure_ratio=p_c / p_e, t_discharge=states[2]["T"],
                       vol_capacity=m["q_evap"] * rho1, cop_heating=m["COP_heating"])


def cycle_path(fluid: str, cycle: CycleResult, n: int = 40) -> Dict[str, Dict[str, np.ndarray]]:
    """Sampled (h, P, T, s) along the four cycle processes, ready for T-s / P-h plots."""
    ps = _ps()
    st = cycle.states

    def straight(a, b):
        return {k: np.linspace(st[a][k], st[b][k], n) for k in ("h", "P", "T", "s")}

    def isobar(a, b):
        p = st[a]["P"]
        h = np.linspace(st[a]["h"], st[b]["h"], n)
        return {"h": h, "P": np.full(n, p),
                "T": np.array([_safe(ps, "T", "P", p, "H", x, fluid) for x in h]),
                "s": np.array([_safe(ps, "S", "P", p, "H", x, fluid) for x in h])}

    return {"compressor": straight(1, 2), "condenser": isobar(2, 3),
            "valve": straight(3, 4), "evaporator": isobar(4, 1)}


@dataclass
class RankineResult:
    fluid: str
    states: Dict[int, Dict[str, float]]
    efficiency: float
    w_net: float
    q_in: float
    back_work_ratio: float
    steam_quality_exit: float

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.states).T.rename_axis("state")


def rankine_cycle(fluid: str, p_boiler: float, p_cond: float, t_turbine_in: Optional[float] = None,
                  eta_turbine: float = 0.85, eta_pump: float = 0.8,
                  p_reheat: Optional[float] = None) -> RankineResult:
    """Rankine cycle. t_turbine_in None means saturated vapour leaves the boiler.

    p_reheat (Pa, between p_cond and p_boiler) adds one reheat back to the turbine inlet temperature;
    the result then has six states (1 pump in ... 6 LP turbine out).
    """
    if p_boiler <= p_cond:
        raise ValueError("p_boiler must be above p_cond")
    if not (0 < eta_turbine <= 1 and 0 < eta_pump <= 1):
        raise ValueError("efficiencies must be in (0, 1]")
    if p_reheat is not None and not p_cond < p_reheat < p_boiler:
        raise ValueError("p_reheat must lie between p_cond and p_boiler")
    ps = _ps()
    h1, s1 = ps("H", "P", p_cond, "Q", 0, fluid), ps("S", "P", p_cond, "Q", 0, fluid)
    rho1 = ps("D", "P", p_cond, "Q", 0, fluid)
    h2 = h1 + (p_boiler - p_cond) / rho1 / eta_pump
    if t_turbine_in is None:
        h3, s3 = ps("H", "P", p_boiler, "Q", 1, fluid), ps("S", "P", p_boiler, "Q", 1, fluid)
        t3 = ps("T", "P", p_boiler, "Q", 1, fluid)
    else:
        t3 = t_turbine_in
        h3, s3 = ps("H", "T", t3, "P", p_boiler, fluid), ps("S", "T", t3, "P", p_boiler, fluid)
    if p_reheat is not None:
        h4s = ps("H", "P", p_reheat, "S", s3, fluid)
        h4 = h3 - eta_turbine * (h3 - h4s)
        t5 = t3 if t_turbine_in is not None else ps("T", "P", p_boiler, "Q", 1, fluid)
        h5, s5 = ps("H", "T", t5, "P", p_reheat, fluid), ps("S", "T", t5, "P", p_reheat, fluid)
        h6s = ps("H", "P", p_cond, "S", s5, fluid)
        h6 = h5 - eta_turbine * (h5 - h6s)
        m = rankine_reheat_metrics(h1, h2, h3, h4, h5, h6)
        states = {
            1: {"T": ps("T", "P", p_cond, "Q", 0, fluid), "P": p_cond, "h": h1, "s": s1},
            2: {"T": ps("T", "P", p_boiler, "H", h2, fluid), "P": p_boiler, "h": h2, "s": ps("S", "P", p_boiler, "H", h2, fluid)},
            3: {"T": t3, "P": p_boiler, "h": h3, "s": s3},
            4: {"T": ps("T", "P", p_reheat, "H", h4, fluid), "P": p_reheat, "h": h4, "s": ps("S", "P", p_reheat, "H", h4, fluid)},
            5: {"T": t5, "P": p_reheat, "h": h5, "s": s5},
            6: {"T": ps("T", "P", p_cond, "H", h6, fluid), "P": p_cond, "h": h6, "s": ps("S", "P", p_cond, "H", h6, fluid)},
        }
        return RankineResult(fluid, states, m["efficiency"], m["w_net"], m["q_in"], m["back_work_ratio"],
                             _safe(ps, "Q", "P", p_cond, "H", h6, fluid))
    h4s = ps("H", "P", p_cond, "S", s3, fluid)
    h4 = h3 - eta_turbine * (h3 - h4s)
    m = rankine_metrics(h1, h2, h3, h4)
    states = {
        1: {"T": ps("T", "P", p_cond, "Q", 0, fluid), "P": p_cond, "h": h1, "s": s1},
        2: {"T": ps("T", "P", p_boiler, "H", h2, fluid), "P": p_boiler, "h": h2, "s": ps("S", "P", p_boiler, "H", h2, fluid)},
        3: {"T": t3, "P": p_boiler, "h": h3, "s": s3},
        4: {"T": ps("T", "P", p_cond, "H", h4, fluid), "P": p_cond, "h": h4, "s": ps("S", "P", p_cond, "H", h4, fluid)},
    }
    return RankineResult(fluid, states, m["efficiency"], m["w_net"], m["q_in"], m["back_work_ratio"],
                         _safe(ps, "Q", "P", p_cond, "H", h4, fluid))


# ------------------------------------------------------- ranking and reporting
def rank_refrigerants(fluids: Sequence[str], t_evap: float, t_cond: float, superheat: float = 5.0,
                      subcool: float = 3.0, eta_isentropic: float = 0.7, ihx_eff: float = 0.0):
    """Run the same vapour-compression cycle for many fluids; best COP first (pandas DataFrame).

    Fluids whose cycle fails (outside range, transcritical, unknown) are listed at the bottom
    with NaN values so you can see what was skipped.
    """
    import pandas as pd
    ps = _ps()
    rows = []
    for f in fluids:
        try:
            c = vapor_compression_cycle(f, t_evap, t_cond, superheat, subcool, eta_isentropic, ihx_eff)
            rows.append({"fluid": f, "COP": c.COP, "COP_carnot": c.COP_carnot,
                         "second_law_eff": c.second_law_efficiency,
                         "p_evap_bar": c.p_evap / 1e5, "p_cond_bar": c.p_cond / 1e5,
                         "pressure_ratio": c.pressure_ratio, "T_discharge_K": c.t_discharge,
                         "vol_capacity_kJ_m3": c.vol_capacity / 1000,
                         "GWP100": _safe(ps, "GWP100", f), "note": ""})
        except Exception as exc:  # keep going: one bad fluid must not kill the table
            rows.append({"fluid": f, "note": str(exc).splitlines()[0][:60]})
    df = pd.DataFrame(rows).set_index("fluid")
    return df.sort_values("COP", ascending=False, na_position="last")


def cycle_report(c: CycleResult) -> str:
    """Plain-text summary of a vapour-compression cycle."""
    return "\n".join([
        f"{c.fluid} vapour-compression cycle",
        f"  COP {c.COP:.3f}  (heating COP {c.cop_heating:.3f}, Carnot {c.COP_carnot:.3f}, second-law efficiency {c.second_law_efficiency:.1%})",
        f"  refrigeration effect {c.q_evap / 1e3:.1f} kJ/kg, compressor work {c.w_comp / 1e3:.1f} kJ/kg",
        f"  pressures {c.p_evap / 1e5:.2f} -> {c.p_cond / 1e5:.2f} bar (ratio {c.pressure_ratio:.2f})",
        f"  discharge temperature {c.t_discharge - 273.15:.1f} C",
        f"  volumetric capacity {c.vol_capacity / 1e3:.0f} kJ/m3, flow {c.mass_flow_per_kw * 1000:.2f} g/s per kW",
    ])


def cycle_to_dict(c: CycleResult) -> Dict[str, object]:
    """Plain, JSON-safe summary of a vapour-compression cycle (SI units; NaN becomes None)."""
    import math

    def clean(v):
        return None if isinstance(v, float) and not math.isfinite(v) else v
    keys = ("COP", "cop_heating", "COP_carnot", "second_law_efficiency", "q_evap", "q_cond", "w_comp",
            "mass_flow_per_kw", "p_evap", "p_cond", "pressure_ratio", "t_discharge", "vol_capacity")
    out: Dict[str, object] = {"fluid": c.fluid}
    out.update({k: clean(float(getattr(c, k))) for k in keys})
    return out


def _json_clean(v):
    """Make a value JSON-safe: non-finite floats become None, numpy scalars become Python numbers."""
    if isinstance(v, (np.floating, np.integer)):
        v = v.item()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


_EXTRA_PROPS = ("cop_gain", "pressure_lift", "direct_share", "total_kg")


def _result_dict(obj, **extra) -> Dict[str, object]:
    """Scalar fields (and a few known properties) of a result dataclass as a flat dict; tables and state
    dictionaries are left out. Extra keyword arguments are added last."""
    import dataclasses
    out: Dict[str, object] = {}
    for f in dataclasses.fields(obj):
        v = getattr(obj, f.name)
        if isinstance(v, (bool, int, float, str, np.floating, np.integer)):
            out[f.name] = v
    for name in _EXTRA_PROPS:
        if name not in out and isinstance(getattr(type(obj), name, None), property):
            out[name] = getattr(obj, name)
    out.update(extra)
    return out


def _print_json(payload: Dict[str, object]) -> None:
    import json
    print(json.dumps({k: _json_clean(v) for k, v in payload.items()}, indent=2, allow_nan=False))


def sweep(fluid: str, param: str, values: Sequence[float], **kwargs):
    """COP and friends while one cycle argument varies, e.g. sweep("R134a", "t_cond", [305, 310, 315],
    t_evap=263.15).  Points that fail become NaN rows. Returns a DataFrame indexed by the parameter."""
    import pandas as pd
    base = dict(kwargs)
    rows = []
    for v in values:
        base[param] = v
        try:
            c = vapor_compression_cycle(fluid, **base)
            rows.append({param: v, "COP": c.COP, "second_law_eff": c.second_law_efficiency,
                         "pressure_ratio": c.pressure_ratio, "T_discharge_K": c.t_discharge})
        except Exception:
            rows.append({param: v, "COP": np.nan, "second_law_eff": np.nan,
                         "pressure_ratio": np.nan, "T_discharge_K": np.nan})
    return pd.DataFrame(rows).set_index(param)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command line: python coolprop_pro.py {cycle,rankine,rank,brayton,transcritical,twostage,economizer,ejector,charge,tewi,cascade,absorption,mixture,engine,selfcheck,compare} ..."""
    import argparse
    ap = argparse.ArgumentParser(prog="coolprop_pro", description="CoolProp Pro command line")
    ap.add_argument("--version", action="version", version=f"coolprop-pro {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("cycle", help="vapour-compression cycle")
    a.add_argument("fluid"); a.add_argument("--te", type=float, required=True, help="evaporating temp, deg C")
    a.add_argument("--tc", type=float, required=True, help="condensing temp, deg C")
    a.add_argument("--superheat", type=float, default=0.0); a.add_argument("--subcool", type=float, default=0.0)
    a.add_argument("--eta", type=float, default=0.7)
    a.add_argument("--ihx", type=float, default=0.0, help="suction-line heat exchanger effectiveness 0-1")
    a.add_argument("--kw", type=float, default=None, help="cooling capacity kW: also print plant sizing")
    a.add_argument("--t0", type=float, default=None, help="ambient deg C: also print the exergy breakdown")
    a.add_argument("--tcold", type=float, default=None, help="cooled-space deg C for the exergy breakdown")
    a.add_argument("--json", action="store_true", help="print the cycle summary as JSON (SI units) instead of text")
    b = sub.add_parser("rank", help="rank fluids by COP for one duty")
    b.add_argument("fluids", nargs="+"); b.add_argument("--te", type=float, required=True)
    b.add_argument("--tc", type=float, required=True); b.add_argument("--eta", type=float, default=0.7)
    b.add_argument("--ihx", type=float, default=0.0)
    b.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    r = sub.add_parser("rankine", help="Rankine cycle")
    r.add_argument("--fluid", default="Water"); r.add_argument("--pb", type=float, required=True, help="boiler MPa")
    r.add_argument("--pc", type=float, required=True, help="condenser kPa")
    r.add_argument("--tin", type=float, default=None, help="turbine inlet deg C")
    r.add_argument("--reheat", type=float, default=None, help="reheat pressure MPa")
    r.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    g = sub.add_parser("brayton", help="gas-turbine cycle")
    g.add_argument("--fluid", default="Air"); g.add_argument("--rp", type=float, required=True, help="pressure ratio")
    g.add_argument("--t1", type=float, default=300.0, help="compressor inlet, K")
    g.add_argument("--t3", type=float, required=True, help="turbine inlet, K")
    g.add_argument("--plow", type=float, default=101.325, help="low pressure, kPa")
    g.add_argument("--regen", type=float, default=0.0)
    g.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    t = sub.add_parser("transcritical", help="transcritical refrigeration cycle (default fluid CO2)")
    t.add_argument("--fluid", default="CO2"); t.add_argument("--te", type=float, required=True, help="evaporating, deg C")
    t.add_argument("--tgc", type=float, required=True, help="gas-cooler outlet, deg C")
    t.add_argument("--pgc", type=float, default=None, help="gas-cooler pressure, MPa (omit to optimise)")
    t.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    t.add_argument("--eta", type=float, default=0.7)
    k = sub.add_parser("twostage", help="two-stage cycle with flash intercooler")
    k.add_argument("fluid"); k.add_argument("--te", type=float, required=True); k.add_argument("--tc", type=float, required=True)
    k.add_argument("--pinter", type=float, default=None, help="intermediate pressure, bar (omit to optimise)")
    k.add_argument("--superheat", type=float, default=0.0); k.add_argument("--subcool", type=float, default=0.0)
    k.add_argument("--eta", type=float, default=0.7)
    k.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    ec = sub.add_parser("economizer", help="closed economiser (subcooler + vapour injection) cycle")
    ec.add_argument("fluid"); ec.add_argument("--te", type=float, required=True); ec.add_argument("--tc", type=float, required=True)
    ec.add_argument("--pinter", type=float, default=None, help="injection pressure, bar (omit to optimise)")
    ec.add_argument("--dt", type=float, default=5.0, help="subcooler approach, K")
    ec.add_argument("--superheat", type=float, default=0.0); ec.add_argument("--subcool", type=float, default=0.0)
    ec.add_argument("--eta", type=float, default=0.7); ec.add_argument("--kw", type=float, default=None)
    ec.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    ej = sub.add_parser("ejector", help="refrigeration cycle with an ejector and separator")
    ej.add_argument("fluid"); ej.add_argument("--te", type=float, required=True); ej.add_argument("--tc", type=float, required=True)
    ej.add_argument("--superheat", type=float, default=0.0); ej.add_argument("--subcool", type=float, default=0.0)
    ej.add_argument("--eta-nozzle", type=float, default=0.8); ej.add_argument("--eta-diffuser", type=float, default=0.75)
    ej.add_argument("--eta", type=float, default=0.7); ej.add_argument("--kw", type=float, default=None)
    ej.add_argument("--transcritical", action="store_true", help="gas cooler instead of condenser (CO2); --tc is then the gas-cooler outlet")
    ej.add_argument("--pgc", type=float, default=None, help="gas-cooler pressure, MPa (omit with --transcritical to optimise)")
    ej.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    ch = sub.add_parser("charge", help="refrigerant charge estimate from internal volumes (litres)")
    ch.add_argument("fluid"); ch.add_argument("--te", type=float, required=True); ch.add_argument("--tc", type=float, required=True)
    for nm in ("evaporator", "condenser", "liquid-line", "suction-line", "discharge-line", "receiver"):
        ch.add_argument(f"--{nm}", type=float, default=0.0, help=f"{nm} volume, litres")
    ch.add_argument("--superheat", type=float, default=0.0); ch.add_argument("--subcool", type=float, default=0.0)
    ch.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    tw = sub.add_parser("tewi", help="total equivalent warming impact (no CoolProp needed)")
    tw.add_argument("--charge", type=float, required=True, help="kg"); tw.add_argument("--gwp", type=float, required=True)
    tw.add_argument("--leak", type=float, required=True, help="fraction per year, e.g. 0.05")
    tw.add_argument("--years", type=float, required=True); tw.add_argument("--kwh", type=float, required=True, help="electricity per year")
    tw.add_argument("--grid", type=float, required=True, help="kg CO2 per kWh"); tw.add_argument("--recovery", type=float, default=0.0)
    tw.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    cs = sub.add_parser("cascade", help="two-loop cascade refrigeration")
    cs.add_argument("fluid_low"); cs.add_argument("fluid_high")
    cs.add_argument("--te", type=float, required=True); cs.add_argument("--tc", type=float, required=True)
    cs.add_argument("--tint", type=float, default=None, help="cascade temperature deg C (omit to optimise)")
    cs.add_argument("--dt", type=float, default=5.0, help="cascade heat-exchanger approach, K")
    cs.add_argument("--superheat", type=float, default=0.0); cs.add_argument("--subcool", type=float, default=0.0)
    cs.add_argument("--eta", type=float, default=0.7); cs.add_argument("--kw", type=float, default=None)
    cs.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    ab = sub.add_parser("absorption", help="heat-driven chiller from its second-law bound (no CoolProp needed)")
    ab.add_argument("--kw", type=float, required=True, help="cooling duty kW")
    ab.add_argument("--tgen", type=float, required=True, help="generator deg C")
    ab.add_argument("--tamb", type=float, required=True, help="heat-rejection deg C")
    ab.add_argument("--te", type=float, required=True, help="evaporator deg C")
    ab.add_argument("--eta", type=float, default=0.35, help="second-law efficiency"); ab.add_argument("--cop", type=float, default=None)
    ab.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    mx = sub.add_parser("mixture", help="zeotropic mixture refrigeration cycle")
    mx.add_argument("components", nargs="+"); mx.add_argument("--x", type=float, nargs="+", required=True, help="mole fractions")
    mx.add_argument("--te", type=float, required=True, help="evaporator dew point, deg C")
    mx.add_argument("--tc", type=float, required=True, help="condenser dew point, deg C")
    mx.add_argument("--superheat", type=float, default=0.0); mx.add_argument("--subcool", type=float, default=0.0)
    mx.add_argument("--eta", type=float, default=0.7)
    mx.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    sub.add_parser("selfcheck", help="verify the install against real CoolProp")
    e = sub.add_parser("engine", help="air-standard Otto / Diesel / dual cycle (no CoolProp needed)")
    e.add_argument("kind", choices=["otto", "diesel", "dual"]); e.add_argument("--r", type=float, required=True, help="compression ratio")
    e.add_argument("--t1", type=float, default=300.0, help="inlet K"); e.add_argument("--p1", type=float, default=101.325, help="inlet kPa")
    e.add_argument("--tmax", type=float, default=None, help="peak temperature K (otto, diesel)")
    e.add_argument("--rp", type=float, default=1.0, help="pressure ratio (dual)"); e.add_argument("--rc", type=float, default=1.0, help="cutoff ratio (dual)")
    e.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    c = sub.add_parser("compare", help="property table")
    c.add_argument("fluids", nargs="+"); c.add_argument("--T", type=float, default=300.0)
    c.add_argument("--json", action="store_true", help="print the result as JSON (SI units) instead of text")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "cycle":
            cyc = vapor_compression_cycle(args.fluid, args.te + 273.15, args.tc + 273.15,
                                          args.superheat, args.subcool, args.eta, args.ihx)
            if args.json:
                import json
                print(json.dumps(cycle_to_dict(cyc), indent=2))
                return 0
            print(cycle_report(cyc))
            if args.kw is not None:
                print("\n".join(f"  {k}: {v:.3g}" for k, v in size_plant(cyc, args.kw).items()))
            if args.t0 is not None:
                ex = exergy_analysis(cyc, args.t0 + 273.15, None if args.tcold is None else args.tcold + 273.15)
                print(f"exergetic efficiency {ex.efficiency:.1%}\n{ex.table.round(2).to_string()}")
        elif args.cmd == "rank":
            if args.json:
                import json
                df = rank_refrigerants(args.fluids, args.te + 273.15, args.tc + 273.15,
                                       eta_isentropic=args.eta, ihx_eff=args.ihx)
                rows = [{"fluid": f, **{k: _json_clean(v) for k, v in r.items()}}
                        for f, r in df.to_dict(orient="index").items()]
                print(json.dumps(rows, indent=2, allow_nan=False))
                return 0
            print(rank_refrigerants(args.fluids, args.te + 273.15, args.tc + 273.15,
                                    eta_isentropic=args.eta, ihx_eff=args.ihx).round(3).to_string())
        elif args.cmd == "rankine":
            res = rankine_cycle(args.fluid, args.pb * 1e6, args.pc * 1e3,
                                None if args.tin is None else args.tin + 273.15,
                                p_reheat=None if args.reheat is None else args.reheat * 1e6)
            if args.json:
                _print_json({"fluid": res.fluid, "efficiency": res.efficiency, "w_net": res.w_net, "q_in": res.q_in,
                             "back_work_ratio": res.back_work_ratio, "steam_quality_exit": res.steam_quality_exit})
                return 0
            print(f"efficiency {res.efficiency:.2%}, net work {res.w_net / 1e3:.1f} kJ/kg, "
                  f"back-work ratio {res.back_work_ratio:.3f}, exit quality {res.steam_quality_exit:.3f}")
        elif args.cmd == "transcritical":
            te, tg = args.te + 273.15, args.tgc + 273.15
            if args.pgc is None:
                p_best, _ = optimal_gas_cooler_pressure(args.fluid, te, tg, eta_isentropic=args.eta)
                if not args.json:
                    print(f"optimum gas-cooler pressure {p_best / 1e6:.2f} MPa")
            else:
                p_best = args.pgc * 1e6
            tcyc = transcritical_cycle(args.fluid, te, p_best, tg, eta_isentropic=args.eta)
            if args.json:
                d = cycle_to_dict(tcyc); d["p_gas_cooler"] = p_best
                _print_json(d)
                return 0
            print(cycle_report(tcyc))
        elif args.cmd == "twostage":
            te, tc = args.te + 273.15, args.tc + 273.15
            kw = dict(superheat=args.superheat, subcool=args.subcool, eta_isentropic=args.eta)
            p_i = args.pinter * 1e5 if args.pinter is not None else optimal_intermediate_pressure(args.fluid, te, tc, **kw)[0]
            r = two_stage_cycle(args.fluid, te, tc, p_i, **kw)
            if args.json:
                _print_json(_result_dict(r)); return 0
            print(f"{args.fluid} two-stage: intermediate {r.p_inter / 1e5:.2f} bar, COP {r.COP:.3f} "
                  f"(single stage {r.COP_single_stage:.3f}, {r.cop_gain:+.1%}), "
                  f"discharge {r.t_discharge - 273.15:.1f} C, flash quality {r.flash_quality:.3f}")
        elif args.cmd == "engine":
            if args.kind == "dual":
                res = air_standard_cycle(args.r, args.t1, args.p1 * 1e3, args.rp, args.rc)
            else:
                if args.tmax is None:
                    raise ValueError("--tmax is required for otto and diesel")
                res = (otto_cycle if args.kind == "otto" else diesel_cycle)(args.r, args.t1, args.p1 * 1e3, args.tmax)
            if args.json:
                _print_json({"kind": res.kind, "efficiency": res.efficiency, "w_net": res.w_net, "mep": res.mep}); return 0
            print(f"{res.kind}: efficiency {res.efficiency:.2%}, net work {res.w_net / 1e3:.1f} kJ/kg, "
                  f"mep {res.mep / 1e5:.2f} bar, peak {res.states[4]['T']:.0f} K / {res.states[3]['P'] / 1e5:.1f} bar")
        elif args.cmd == "economizer":
            te, tc = args.te + 273.15, args.tc + 273.15
            kw = dict(superheat=args.superheat, subcool=args.subcool, dt_sub=args.dt, eta_isentropic=args.eta)
            p_i = args.pinter * 1e5 if args.pinter is not None else optimal_economizer_pressure(args.fluid, te, tc, **kw)[0]
            r = economizer_cycle(args.fluid, te, tc, p_i, **kw)
            if args.json:
                _print_json(_result_dict(r)); return 0
            print(f"{args.fluid} economiser: injection {r.p_inter / 1e5:.2f} bar, COP {r.COP:.3f} "
                  f"(no economiser {r.COP_single_stage:.3f}, {r.cop_gain:+.1%}), injected {r.inj_ratio:.3f} kg/kg, "
                  f"discharge {r.t_discharge - 273.15:.1f} C")
            if args.kw is not None:
                print("\n".join(f"  {k}: {v:.3g}" for k, v in size_plant(r, args.kw).items()))
        elif args.cmd == "ejector":
            te, tc = args.te + 273.15, args.tc + 273.15
            kw = dict(superheat=args.superheat, subcool=args.subcool, eta_nozzle=args.eta_nozzle,
                      eta_diffuser=args.eta_diffuser, eta_isentropic=args.eta)
            p_gc = None
            if args.transcritical or args.pgc is not None:
                p_gc = args.pgc * 1e6 if args.pgc is not None else optimal_ejector_gas_cooler_pressure(args.fluid, te, tc, **kw)[0]
                if not args.json:
                    print(f"gas-cooler pressure {p_gc / 1e6:.2f} MPa")
            r = ejector_cycle(args.fluid, te, tc, p_gas_cooler=p_gc, **kw)
            if args.json:
                _print_json(_result_dict(r, p_gas_cooler=p_gc)); return 0
            print(f"{args.fluid} ejector: COP {r.COP:.3f} (valve {r.COP_single_stage:.3f}, {r.cop_gain:+.1%}), "
                  f"entrainment {r.omega:.2f}, compressor suction {r.p_diffuser / 1e5:.2f} bar "
                  f"(pressure lift {r.pressure_lift:.2f}), discharge {r.t_discharge - 273.15:.1f} C")
            if args.kw is not None:
                print("\n".join(f"  {k}: {v:.3g}" for k, v in size_plant(r, args.kw).items()))
        elif args.cmd == "charge":
            r = charge_estimate(args.fluid, args.te + 273.15, args.tc + 273.15, args.evaporator, args.condenser,
                                args.liquid_line, args.suction_line, args.discharge_line, args.receiver,
                                args.superheat, args.subcool)
            if args.json:
                import json
                rows = [{"item": str(i), **{k: _json_clean(v) for k, v in row.items()}}
                        for i, row in r.table().to_dict(orient="index").items()]
                print(json.dumps({"fluid": args.fluid, "total_kg": _json_clean(r.total_kg), "items": rows},
                                 indent=2, allow_nan=False))
                return 0
            print(f"{args.fluid} charge estimate: {r.total_kg:.2f} kg")
            print(r.table().round(3).to_string())
        elif args.cmd == "tewi":
            r = tewi(args.charge, args.gwp, args.leak, args.years, args.kwh, args.grid, args.recovery)
            if args.json:
                _print_json({"total_kg_co2e": r.total_kg_co2e, "direct_kg_co2e": r.direct_kg_co2e,
                             "leakage_kg_co2e": r.leakage_kg_co2e, "end_of_life_kg_co2e": r.end_of_life_kg_co2e,
                             "indirect_kg_co2e": r.indirect_kg_co2e, "direct_share": r.direct_share,
                             "refrigerant_leaked_kg": r.refrigerant_leaked_kg})
                return 0
            print(f"TEWI {r.total_kg_co2e / 1000:.1f} t CO2e: leakage {r.leakage_kg_co2e / 1000:.1f}, end of life "
                  f"{r.end_of_life_kg_co2e / 1000:.1f}, electricity {r.indirect_kg_co2e / 1000:.1f} "
                  f"(direct share {r.direct_share:.0%}); refrigerant leaked {r.refrigerant_leaked_kg:.1f} kg")
        elif args.cmd == "cascade":
            te, tc = args.te + 273.15, args.tc + 273.15
            kw = dict(dt_hx=args.dt, superheat=args.superheat, subcool=args.subcool, eta_isentropic=args.eta)
            if args.tint is None:
                t_i, _ = optimal_cascade_temperature(args.fluid_low, args.fluid_high, te, tc, **kw)
                if not args.json:
                    print(f"optimum cascade temperature {t_i - 273.15:.1f} C")
            else:
                t_i = args.tint + 273.15
            r = cascade_cycle(args.fluid_low, args.fluid_high, te, tc, t_i, **kw)
            if args.json:
                _print_json(_result_dict(r, t_cascade=t_i)); return 0
            print(f"{args.fluid_low}/{args.fluid_high} cascade: COP {r.COP:.3f} (Carnot {r.COP_carnot:.3f}, "
                  f"{r.second_law_efficiency:.1%}), mass ratio {r.mass_ratio:.2f}, "
                  f"discharge {r.t_discharge_low - 273.15:.0f} / {r.t_discharge_high - 273.15:.0f} C")
            if args.kw is not None:
                print("\n".join(f"  {k}: {v:.3g}" for k, v in size_plant(r, args.kw).items()))
        elif args.cmd == "absorption":
            r = absorption_chiller(args.kw, args.tgen + 273.15, args.tamb + 273.15, args.te + 273.15,
                                   eta_ii=args.eta, cop=args.cop)
            if args.json:
                _print_json(_result_dict(r)); return 0
            print(f"absorption chiller: COP {r.cop:.3f} (limit {r.cop_max:.3f}, second law {r.eta_ii:.1%}), "
                  f"driving heat {r.q_gen_kw:.1f} kW, heat rejected {r.q_reject_kw:.1f} kW")
        elif args.cmd == "mixture":
            r = mixture_cycle(args.components, args.x, args.te + 273.15, args.tc + 273.15,
                              args.superheat, args.subcool, args.eta)
            if args.json:
                _print_json({**cycle_to_dict(r), "glide_evap": r.glide_evap, "glide_cond": r.glide_cond,
                             "cop_lorenz": r.cop_lorenz}); return 0
            print(cycle_report(r))
            print(f"glide: evaporator {r.glide_evap:.1f} K, condenser {r.glide_cond:.1f} K; "
                  f"COP {r.COP:.3f} vs Lorenz {r.cop_lorenz:.3f} ({r.second_law_efficiency:.1%})")
        elif args.cmd == "selfcheck":
            return 0 if all(ok for _, ok, _ in self_check()) else 1
        elif args.cmd == "brayton":
            b = brayton_cycle(args.fluid, args.plow * 1e3, args.plow * 1e3 * args.rp, args.t1, args.t3,
                              regen_eff=args.regen)
            if args.json:
                _print_json({"fluid": b.fluid, "efficiency": b.efficiency, "w_net": b.w_net, "q_in": b.q_in,
                             "back_work_ratio": b.back_work_ratio, "pressure_ratio": b.pressure_ratio})
                return 0
            print(f"efficiency {b.efficiency:.2%}, net work {b.w_net / 1e3:.1f} kJ/kg, "
                  f"back-work ratio {b.back_work_ratio:.3f}")
        else:
            df = compare_fluids(args.fluids, T=args.T)
            if args.json:
                import json
                rows = [{"fluid": str(i), **{k: _json_clean(v) for k, v in r.items()}}
                        for i, r in df.to_dict(orient="index").items()]
                print(json.dumps(rows, indent=2, allow_nan=False))
                return 0
            print(df.round(3).to_string())
    except ImportError:
        print("CoolProp is not installed: pip install CoolProp")
        return 2
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    return 0


def rankine_regen_cycle(fluid: str, p_boiler: float, p_extract: float, p_cond: float,
                        t_turbine_in: Optional[float] = None, eta_turbine: float = 0.85,
                        eta_pump: float = 0.8) -> RankineResult:
    """Rankine cycle with one open feedwater heater fed by steam extracted at p_extract (Pa).

    Seven states, see rankine_regen_metrics. The extraction fraction is stored in states[6]["y"].
    """
    if not p_cond < p_extract < p_boiler:
        raise ValueError("need p_cond < p_extract < p_boiler")
    if not (0 < eta_turbine <= 1 and 0 < eta_pump <= 1):
        raise ValueError("efficiencies must be in (0, 1]")
    ps = _ps()
    h1, s1 = ps("H", "P", p_cond, "Q", 0, fluid), ps("S", "P", p_cond, "Q", 0, fluid)
    h2 = h1 + (p_extract - p_cond) / ps("D", "P", p_cond, "Q", 0, fluid) / eta_pump
    h3, s3 = ps("H", "P", p_extract, "Q", 0, fluid), ps("S", "P", p_extract, "Q", 0, fluid)
    h4 = h3 + (p_boiler - p_extract) / ps("D", "P", p_extract, "Q", 0, fluid) / eta_pump
    if t_turbine_in is None:
        t5 = ps("T", "P", p_boiler, "Q", 1, fluid)
        h5, s5 = ps("H", "P", p_boiler, "Q", 1, fluid), ps("S", "P", p_boiler, "Q", 1, fluid)
    else:
        t5 = t_turbine_in
        h5, s5 = ps("H", "T", t5, "P", p_boiler, fluid), ps("S", "T", t5, "P", p_boiler, fluid)
    h6 = h5 - eta_turbine * (h5 - ps("H", "P", p_extract, "S", s5, fluid))
    h7 = h6 - eta_turbine * (h6 - ps("H", "P", p_cond, "S", ps("S", "P", p_extract, "H", h6, fluid), fluid))
    m = rankine_regen_metrics(h1, h2, h3, h4, h5, h6, h7)
    S = lambda p, h: ps("S", "P", p, "H", h, fluid)
    T = lambda p, h: ps("T", "P", p, "H", h, fluid)
    states = {
        1: {"T": ps("T", "P", p_cond, "Q", 0, fluid), "P": p_cond, "h": h1, "s": s1},
        2: {"T": T(p_extract, h2), "P": p_extract, "h": h2, "s": S(p_extract, h2)},
        3: {"T": ps("T", "P", p_extract, "Q", 0, fluid), "P": p_extract, "h": h3, "s": s3},
        4: {"T": T(p_boiler, h4), "P": p_boiler, "h": h4, "s": S(p_boiler, h4)},
        5: {"T": t5, "P": p_boiler, "h": h5, "s": s5},
        6: {"T": T(p_extract, h6), "P": p_extract, "h": h6, "s": S(p_extract, h6), "y": m["y"]},
        7: {"T": T(p_cond, h7), "P": p_cond, "h": h7, "s": S(p_cond, h7)},
    }
    return RankineResult(fluid, states, m["efficiency"], m["w_net"], m["q_in"], m["back_work_ratio"],
                         _safe(ps, "Q", "P", p_cond, "H", h7, fluid))


def sweep_rankine(fluid: str, param: str, values: Sequence[float], **kwargs):
    """Rankine efficiency while one rankine_cycle argument varies (e.g. "p_boiler"); NaN on failure."""
    import pandas as pd
    base, rows = dict(kwargs), []
    for v in values:
        base[param] = v
        try:
            r = rankine_cycle(fluid, **base)
            rows.append({param: v, "efficiency": r.efficiency, "w_net_kJ_kg": r.w_net / 1e3,
                         "exit_quality": r.steam_quality_exit})
        except Exception:
            rows.append({param: v, "efficiency": np.nan, "w_net_kJ_kg": np.nan, "exit_quality": np.nan})
    return pd.DataFrame(rows).set_index(param)


# ------------------------------------------------------------- gas turbine (Brayton)
def brayton_metrics(h1: float, h2: float, h3: float, h4: float,
                    h_regen_in: Optional[float] = None) -> Dict[str, float]:
    """Brayton metrics from enthalpies (J/kg). 1 compressor in, 2 out, 3 turbine in, 4 out.

    h_regen_in is the combustor-side inlet enthalpy after a regenerator (between h2 and h4);
    without one the heat input is h3 - h2.
    """
    ha = h2 if h_regen_in is None else h_regen_in
    w_c, w_t, q_in = h2 - h1, h3 - h4, h3 - ha
    if not (h2 > h1 and h3 > h4 and q_in > 0 and w_t > w_c):
        raise ValueError("non-physical Brayton cycle (turbine must out-produce the compressor)")
    if h_regen_in is not None and not h2 <= h_regen_in <= h4:
        raise ValueError("regenerator outlet enthalpy must lie between h2 and h4")
    w_net = w_t - w_c
    return {"w_comp": w_c, "w_turbine": w_t, "w_net": w_net, "q_in": q_in,
            "efficiency": w_net / q_in, "back_work_ratio": w_c / w_t}


@dataclass
class BraytonResult:
    fluid: str
    states: Dict[int, Dict[str, float]]
    efficiency: float
    w_net: float
    q_in: float
    back_work_ratio: float
    pressure_ratio: float

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.states).T.rename_axis("state")


def brayton_cycle(fluid: str, p_low: float, p_high: float, t_in: float, t_turbine_in: float,
                  eta_comp: float = 0.85, eta_turbine: float = 0.88,
                  regen_eff: float = 0.0) -> BraytonResult:
    """Closed or open gas-turbine cycle with real-fluid properties ("Air", "CO2", "Helium", ...).

    Temperatures in K, pressures in Pa. regen_eff in [0, 1) adds a regenerator; states 5 (heated
    compressed gas) and 6 (cooled exhaust) are then added. Stay clear of the two-phase region.
    """
    if p_high <= p_low:
        raise ValueError("p_high must be above p_low")
    if t_turbine_in <= t_in:
        raise ValueError("t_turbine_in must exceed t_in")
    if not (0 < eta_comp <= 1 and 0 < eta_turbine <= 1) or not 0 <= regen_eff < 1:
        raise ValueError("efficiencies must be in (0, 1] and regen_eff in [0, 1)")
    ps = _ps()
    h1, s1 = ps("H", "T", t_in, "P", p_low, fluid), ps("S", "T", t_in, "P", p_low, fluid)
    h2 = h1 + (ps("H", "P", p_high, "S", s1, fluid) - h1) / eta_comp
    h3, s3 = ps("H", "T", t_turbine_in, "P", p_high, fluid), ps("S", "T", t_turbine_in, "P", p_high, fluid)
    h4 = h3 - eta_turbine * (h3 - ps("H", "P", p_low, "S", s3, fluid))
    h_a = None
    if regen_eff > 0:
        t4 = ps("T", "P", p_low, "H", h4, fluid)
        h_max = ps("H", "T", t4, "P", p_high, fluid)       # best case: compressed gas reaches T4
        if h_max <= h2:
            raise ValueError("no regeneration possible: exhaust is not hotter than compressor outlet")
        h_a = h2 + regen_eff * (h_max - h2)
        h_a = min(h_a, h4)                                  # keep the energy balance consistent
    m = brayton_metrics(h1, h2, h3, h4, h_a)
    S = lambda p, h: ps("S", "P", p, "H", h, fluid)
    T = lambda p, h: ps("T", "P", p, "H", h, fluid)
    states = {1: {"T": t_in, "P": p_low, "h": h1, "s": s1},
              2: {"T": T(p_high, h2), "P": p_high, "h": h2, "s": S(p_high, h2)},
              3: {"T": t_turbine_in, "P": p_high, "h": h3, "s": s3},
              4: {"T": T(p_low, h4), "P": p_low, "h": h4, "s": S(p_low, h4)}}
    if h_a is not None:
        h6 = h4 - (h_a - h2)
        states[5] = {"T": T(p_high, h_a), "P": p_high, "h": h_a, "s": S(p_high, h_a)}
        states[6] = {"T": T(p_low, h6), "P": p_low, "h": h6, "s": S(p_low, h6)}
    return BraytonResult(fluid, states, m["efficiency"], m["w_net"], m["q_in"],
                         m["back_work_ratio"], p_high / p_low)


# ------------------------------------------------- transcritical (e.g. CO2) refrigeration
def transcritical_cycle(fluid: str, t_evap: float, p_gas_cooler: float, t_gc_out: float,
                        superheat: float = 0.0, eta_isentropic: float = 0.7) -> CycleResult:
    """Refrigeration cycle that rejects heat in a supercritical gas cooler (CO2 and friends).

    t_evap: evaporating temperature (K, below critical); p_gas_cooler: Pa, above the critical pressure;
    t_gc_out: gas-cooler outlet temperature (K).  The "Carnot" reference is taken at the mean
    heat-rejection temperature (h2-h3)/(s2-s3), since rejection is not isothermal.
    States 1-4 as in vapor_compression_cycle, so cycle_path and the T-s / P-h plots work unchanged.
    """
    if superheat < 0:
        raise ValueError("superheat must be >= 0")
    ps = _ps()
    tcrit, pcrit = _safe(ps, "Tcrit", fluid), _safe(ps, "pcrit", fluid)
    if not np.isnan(tcrit) and t_evap >= tcrit:
        raise ValueError("t_evap must be below the critical temperature")
    if not np.isnan(pcrit) and p_gas_cooler <= pcrit:
        raise ValueError(f"p_gas_cooler must exceed the critical pressure ({pcrit / 1e5:.1f} bar); "
                         "use vapor_compression_cycle for subcritical condensing")
    if t_gc_out <= t_evap:
        raise ValueError("t_gc_out must be above t_evap")
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    if p_gas_cooler <= p_e:
        raise ValueError("p_gas_cooler must exceed the evaporating pressure")
    if superheat > 0:
        t1 = t_evap + superheat
        h1, s1 = ps("H", "T", t1, "P", p_e, fluid), ps("S", "T", t1, "P", p_e, fluid)
    else:
        t1 = t_evap
        h1, s1 = ps("H", "P", p_e, "Q", 1, fluid), ps("S", "P", p_e, "Q", 1, fluid)
    h2s = ps("H", "P", p_gas_cooler, "S", s1, fluid)
    h3, s3 = ps("H", "T", t_gc_out, "P", p_gas_cooler, fluid), ps("S", "T", t_gc_out, "P", p_gas_cooler, fluid)
    m = cycle_metrics(h1, h2s, h3, eta_isentropic)
    h2 = m["h2"]
    s2 = ps("S", "P", p_gas_cooler, "H", h2, fluid)
    if s2 <= s3:
        raise ValueError("non-physical gas-cooler entropy change")
    t_mean = (h2 - h3) / (s2 - s3)
    states = {
        1: {"T": t1, "P": p_e, "h": h1, "s": s1, "x": float("nan")},
        2: {"T": ps("T", "P", p_gas_cooler, "H", h2, fluid), "P": p_gas_cooler, "h": h2, "s": s2, "x": float("nan")},
        3: {"T": t_gc_out, "P": p_gas_cooler, "h": h3, "s": s3, "x": float("nan")},
        4: {"T": t_evap, "P": p_e, "h": h3, "s": ps("S", "P", p_e, "H", h3, fluid),
            "x": ps("Q", "P", p_e, "H", h3, fluid)},
    }
    cop_c = carnot_cop(t_evap, t_mean)
    rho1 = _safe(ps, "D", "T", t1, "P", p_e, fluid) if superheat > 0 else _safe(ps, "D", "P", p_e, "Q", 1, fluid)
    return CycleResult(fluid, states, m["COP"], cop_c, m["COP"] / cop_c, m["q_evap"], m["q_cond"],
                       m["w_comp"], 1000.0 / m["q_evap"], p_evap=p_e, p_cond=p_gas_cooler,
                       pressure_ratio=p_gas_cooler / p_e, t_discharge=states[2]["T"],
                       vol_capacity=m["q_evap"] * rho1, cop_heating=m["COP_heating"])


def optimal_gas_cooler_pressure(fluid: str, t_evap: float, t_gc_out: float, p_min: Optional[float] = None,
                                p_max: Optional[float] = None, n: int = 25, **kwargs):
    """Scan gas-cooler pressure and return (p_best_Pa, DataFrame of COP vs pressure).

    Default range is 1.02 to 2.0 times the critical pressure.  Failed points are NaN.
    """
    import pandas as pd
    if n < 3:
        raise ValueError("n must be at least 3")
    pcrit = _safe(_ps(), "pcrit", fluid)
    lo = p_min if p_min is not None else 1.02 * pcrit
    hi = p_max if p_max is not None else 2.0 * pcrit
    if not lo < hi:
        raise ValueError("p_min must be below p_max")
    rows = []
    for p in np.linspace(lo, hi, n):
        try:
            c = transcritical_cycle(fluid, t_evap, float(p), t_gc_out, **kwargs)
            rows.append({"p_gc_bar": p / 1e5, "COP": c.COP, "T_discharge_K": c.t_discharge})
        except Exception:
            rows.append({"p_gc_bar": p / 1e5, "COP": np.nan, "T_discharge_K": np.nan})
    df = pd.DataFrame(rows).set_index("p_gc_bar")
    if df["COP"].isna().all():
        raise ValueError("no valid cycle in the scanned pressure range")
    return float(df["COP"].idxmax()) * 1e5, df


# ------------------------------------------------------------------ exergy analysis
@dataclass
class ExergyResult:
    table: "object"          # pandas DataFrame: destruction per component, J/kg of refrigerant
    w_comp: float            # actual compressor work, J/kg
    w_min: float             # reversible work for the same cooling duty, J/kg
    efficiency: float        # w_min / w_comp (exergetic efficiency)
    t0: float                # dead-state / heat-sink temperature, K
    t_cold: float            # cooled-space temperature, K


def exergy_analysis(cycle: CycleResult, t0: float, t_cold: Optional[float] = None) -> ExergyResult:
    """Where does the compressor work go? Exergy destruction per component of a refrigeration cycle.

    t0: ambient / heat-sink temperature (K) that the condenser or gas cooler rejects heat to.
    t_cold: temperature of the cooled space (K); defaults to the evaporating temperature, which
    makes the evaporator itself reversible, so pass the real space temperature for a fair split.
    Works for vapor_compression_cycle (with or without an internal heat exchanger) and
    transcritical_cycle.  Per kg of refrigerant: the destructions add up to w_comp - w_min.
    """
    st = cycle.states
    t_cold = st[4]["T"] if t_cold is None else t_cold
    if t0 <= 0 or t_cold <= 0:
        raise ValueError("temperatures must be positive kelvin values")
    if t_cold >= t0:
        raise ValueError("t_cold must be below t0 for refrigeration")
    ihx = 5 in st and 6 in st
    c_out, e_out = (6, 5) if ihx else (3, 1)
    x_comp = t0 * (st[2]["s"] - st[1]["s"])
    x_cond = t0 * (st[c_out]["s"] - st[2]["s"]) + (st[2]["h"] - st[c_out]["h"])
    x_valve = t0 * (st[4]["s"] - st[c_out]["s"]) + (t0 * (st[1]["s"] - st[e_out]["s"]) if ihx else 0.0)
    q_evap = st[e_out]["h"] - st[4]["h"]
    x_evap = t0 * (st[e_out]["s"] - st[4]["s"]) - t0 * q_evap / t_cold
    rows = {"compressor": x_comp, "condenser / gas cooler": x_cond,
            ("expansion valve + IHX" if ihx else "expansion valve"): x_valve, "evaporator": x_evap}
    import pandas as pd
    df = pd.DataFrame({"destruction_kJ_kg": pd.Series(rows) / 1e3})
    total = df["destruction_kJ_kg"].sum()
    df["share_percent"] = 100.0 * df["destruction_kJ_kg"] / total if total else np.nan
    w_min = q_evap * (t0 / t_cold - 1.0)
    return ExergyResult(df, cycle.w_comp, w_min, w_min / cycle.w_comp, t0, t_cold)


# ------------------------------------- two-stage compression with open flash intercooler
@dataclass
class TwoStageResult:
    fluid: str
    states: Dict[int, Dict[str, float]]
    COP: float
    COP_single_stage: float      # same duty, one stage, same superheat/subcool/efficiency
    p_inter: float               # intermediate pressure, Pa
    flash_quality: float         # vapour fraction after the first valve
    q_evap: float                # J per kg through the evaporator
    w_total: float               # J per kg through the evaporator (both compressors)
    t_discharge: float

    @property
    def cop_gain(self) -> float:
        return self.COP / self.COP_single_stage - 1.0

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.states).T.rename_axis("state")


def two_stage_cycle(fluid: str, t_evap: float, t_cond: float, p_inter: Optional[float] = None,
                    superheat: float = 0.0, subcool: float = 0.0,
                    eta_isentropic: float = 0.7) -> TwoStageResult:
    """Two-stage refrigeration cycle with an open flash tank (economiser) between the stages.

    States: 1 evaporator exit, 2 low-stage outlet, 3 high-stage inlet (after mixing with flash vapour),
    4 high-stage outlet, 5 condenser exit, 6 after the first valve (two-phase, p_inter), 7 saturated
    liquid leaving the flash tank, 8 after the second valve.  All per kg through the evaporator.
    p_inter defaults to sqrt(p_evap * p_cond); see optimal_intermediate_pressure.
    """
    if superheat < 0 or subcool < 0 or not 0 < eta_isentropic <= 1:
        raise ValueError("superheat, subcool >= 0 and eta_isentropic in (0, 1] required")
    ps = _ps()
    tcrit = _safe(ps, "Tcrit", fluid)
    if not np.isnan(tcrit) and t_cond >= tcrit:
        raise ValueError("t_cond must be below the critical temperature")
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    p_c = ps("P", "T", t_cond, "Q", 0, fluid)
    p_i = float(np.sqrt(p_e * p_c)) if p_inter is None else p_inter
    if not p_e < p_i < p_c:
        raise ValueError("p_inter must lie between the evaporating and condensing pressures")
    if superheat > 0:
        t1 = t_evap + superheat
        h1, s1 = ps("H", "T", t1, "P", p_e, fluid), ps("S", "T", t1, "P", p_e, fluid)
    else:
        t1 = t_evap
        h1, s1 = ps("H", "P", p_e, "Q", 1, fluid), ps("S", "P", p_e, "Q", 1, fluid)
    h2 = h1 + (ps("H", "P", p_i, "S", s1, fluid) - h1) / eta_isentropic
    if subcool > 0:
        h5 = ps("H", "T", t_cond - subcool, "P", p_c, fluid)
    else:
        h5 = ps("H", "P", p_c, "Q", 0, fluid)
    hf, hg = ps("H", "P", p_i, "Q", 0, fluid), ps("H", "P", p_i, "Q", 1, fluid)
    if not hf < h5 < hg:
        raise ValueError("condenser exit is not in the two-phase region at p_inter; choose a lower p_inter")
    x6 = (h5 - hf) / (hg - hf)
    h3 = (1 - x6) * h2 + x6 * hg
    s3 = ps("S", "P", p_i, "H", h3, fluid)
    h4 = h3 + (ps("H", "P", p_c, "S", s3, fluid) - h3) / eta_isentropic
    h7 = hf
    q_evap = h1 - h7
    w_total = (h2 - h1) + (h4 - h3) / (1 - x6)
    if q_evap <= 0 or w_total <= 0:
        raise ValueError("non-physical two-stage cycle")
    S = lambda p, h: ps("S", "P", p, "H", h, fluid)
    T = lambda p, h: ps("T", "P", p, "H", h, fluid)
    states = {
        1: {"T": t1, "P": p_e, "h": h1, "s": s1},
        2: {"T": T(p_i, h2), "P": p_i, "h": h2, "s": S(p_i, h2)},
        3: {"T": T(p_i, h3), "P": p_i, "h": h3, "s": s3},
        4: {"T": T(p_c, h4), "P": p_c, "h": h4, "s": S(p_c, h4)},
        5: {"T": T(p_c, h5), "P": p_c, "h": h5, "s": S(p_c, h5)},
        6: {"T": T(p_i, h5), "P": p_i, "h": h5, "s": S(p_i, h5), "x": x6},
        7: {"T": T(p_i, h7), "P": p_i, "h": h7, "s": S(p_i, h7), "x": 0.0},
        8: {"T": t_evap, "P": p_e, "h": h7, "s": S(p_e, h7), "x": ps("Q", "P", p_e, "H", h7, fluid)},
    }
    single = vapor_compression_cycle(fluid, t_evap, t_cond, superheat, subcool, eta_isentropic)
    return TwoStageResult(fluid, states, q_evap / w_total, single.COP, p_i, x6, q_evap, w_total,
                          states[4]["T"])


def optimal_intermediate_pressure(fluid: str, t_evap: float, t_cond: float, n: int = 25, **kwargs):
    """Scan the intermediate pressure and return (p_best_Pa, DataFrame of COP vs pressure).

    Scans from just above p_evap to just below p_cond; infeasible points are NaN.
    """
    import pandas as pd
    if n < 3:
        raise ValueError("n must be at least 3")
    ps = _ps()
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    p_c = ps("P", "T", t_cond, "Q", 0, fluid)
    rows = []
    for p in np.geomspace(p_e * 1.05, p_c * 0.95, n):
        try:
            r = two_stage_cycle(fluid, t_evap, t_cond, float(p), **kwargs)
            rows.append({"p_inter_bar": p / 1e5, "COP": r.COP, "flash_quality": r.flash_quality})
        except Exception:
            rows.append({"p_inter_bar": p / 1e5, "COP": np.nan, "flash_quality": np.nan})
    df = pd.DataFrame(rows).set_index("p_inter_bar")
    if df["COP"].isna().all():
        raise ValueError("no feasible intermediate pressure found")
    return float(df["COP"].idxmax()) * 1e5, df


# ----------------------------------------------- organic Rankine cycle with recuperator
def orc_cycle(fluid: str, p_boiler: float, p_cond: float, t_turbine_in: Optional[float] = None,
              eta_turbine: float = 0.8, eta_pump: float = 0.7, recup_eff: float = 0.0) -> RankineResult:
    """Organic Rankine cycle (R245fa, toluene, pentane, ...), optionally with a recuperator.

    Dry fluids leave the turbine superheated; a recuperator of enthalpy effectiveness recup_eff in [0, 1)
    uses that heat to pre-heat the pump outlet.  The hot side is never cooled below saturated vapour.

    States without a recuperator: 1 condenser exit, 2 pump out, 3 turbine in, 4 turbine out.
    With one the six states run round the loop: 1 condenser exit, 2 pump out, 3 recuperator cold
    exit (boiler inlet), 4 turbine in, 5 turbine out, 6 recuperator hot exit (condenser inlet).
    """
    if p_boiler <= p_cond:
        raise ValueError("p_boiler must be above p_cond")
    if not (0 < eta_turbine <= 1 and 0 < eta_pump <= 1) or not 0 <= recup_eff < 1:
        raise ValueError("efficiencies must be in (0, 1] and recup_eff in [0, 1)")
    ps = _ps()
    h1, s1 = ps("H", "P", p_cond, "Q", 0, fluid), ps("S", "P", p_cond, "Q", 0, fluid)
    h2 = h1 + (p_boiler - p_cond) / ps("D", "P", p_cond, "Q", 0, fluid) / eta_pump
    if t_turbine_in is None:
        t3 = ps("T", "P", p_boiler, "Q", 1, fluid)
        h3, s3 = ps("H", "P", p_boiler, "Q", 1, fluid), ps("S", "P", p_boiler, "Q", 1, fluid)
    else:
        t3 = t_turbine_in
        h3, s3 = ps("H", "T", t3, "P", p_boiler, fluid), ps("S", "T", t3, "P", p_boiler, fluid)
    h4 = h3 - eta_turbine * (h3 - ps("H", "P", p_cond, "S", s3, fluid))
    S = lambda p, h: ps("S", "P", p, "H", h, fluid)
    T = lambda p, h: ps("T", "P", p, "H", h, fluid)
    t_cond_sat = ps("T", "P", p_cond, "Q", 0, fluid)
    if recup_eff == 0:
        m = rankine_metrics(h1, h2, h3, h4)
        states = {1: {"T": t_cond_sat, "P": p_cond, "h": h1, "s": s1},
                  2: {"T": T(p_boiler, h2), "P": p_boiler, "h": h2, "s": S(p_boiler, h2)},
                  3: {"T": t3, "P": p_boiler, "h": h3, "s": s3},
                  4: {"T": T(p_cond, h4), "P": p_cond, "h": h4, "s": S(p_cond, h4)}}
        return RankineResult(fluid, states, m["efficiency"], m["w_net"], m["q_in"], m["back_work_ratio"],
                             _safe(ps, "Q", "P", p_cond, "H", h4, fluid))
    hg = ps("H", "P", p_cond, "Q", 1, fluid)
    if h4 <= hg:
        raise ValueError("turbine exhaust is not superheated (wet fluid): a recuperator cannot help")
    t4 = T(p_cond, h4)
    q_max = min(h4 - hg, ps("H", "T", t4, "P", p_boiler, fluid) - h2)
    if q_max <= 0:
        raise ValueError("no heat available for recuperation")
    q_reg = recup_eff * q_max
    h_3, h_6 = h2 + q_reg, h4 - q_reg
    w_t, w_p = h3 - h4, h2 - h1
    q_in = h3 - h_3
    m = {"w_net": w_t - w_p, "q_in": q_in, "efficiency": (w_t - w_p) / q_in, "back_work_ratio": w_p / w_t}
    states = {1: {"T": t_cond_sat, "P": p_cond, "h": h1, "s": s1},
              2: {"T": T(p_boiler, h2), "P": p_boiler, "h": h2, "s": S(p_boiler, h2)},
              3: {"T": T(p_boiler, h_3), "P": p_boiler, "h": h_3, "s": S(p_boiler, h_3)},
              4: {"T": t3, "P": p_boiler, "h": h3, "s": s3},
              5: {"T": t4, "P": p_cond, "h": h4, "s": S(p_cond, h4)},
              6: {"T": T(p_cond, h_6), "P": p_cond, "h": h_6, "s": S(p_cond, h_6)}}
    return RankineResult(fluid, states, m["efficiency"], m["w_net"], m["q_in"], m["back_work_ratio"],
                         _safe(ps, "Q", "P", p_cond, "H", h4, fluid))


# --------------------------------------------------------------------- self check
def _expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _balance(c: CycleResult, label: str) -> None:
    _expect(abs(c.q_cond - (c.q_evap + c.w_comp)) <= 1e-9 * abs(c.q_cond), f"{label}: first law does not close")


def default_checks():
    """Named checks against real CoolProp: first-law closure plus textbook plausibility ranges.

    Each entry is (name, function); the function returns a short detail string or raises
    AssertionError.  Ranges are wide on purpose: they catch unit and sign mistakes, not rounding.
    """
    te, tc = 263.15, 313.15
    kw = dict(superheat=5, subcool=3, eta_isentropic=0.7)

    def water_critical():
        tcrit = _ps()("Tcrit", "Water")
        _expect(abs(tcrit - 647.096) < 0.5, f"Tcrit(Water) = {tcrit}")
        return f"Tcrit {tcrit:.2f} K"

    def r134a():
        c = vapor_compression_cycle("R134a", te, tc, **kw)
        _balance(c, "R134a")
        _expect(2.0 < c.COP < 6.0, f"COP {c.COP:.2f} outside 2-6")
        return f"COP {c.COP:.2f}, discharge {c.t_discharge - 273.15:.0f} C"

    def r134a_ihx():
        base = vapor_compression_cycle("R134a", te, tc, **kw)
        c = vapor_compression_cycle("R134a", te, tc, ihx_eff=0.5, **kw)
        _balance(c, "IHX")
        _expect(c.t_discharge > base.t_discharge, "IHX should raise discharge temperature")
        return f"COP {base.COP:.2f} -> {c.COP:.2f}"

    def exergy():
        c = vapor_compression_cycle("R134a", te, tc, **kw)
        ex = exergy_analysis(c, t0=303.15, t_cold=268.15)
        _expect(abs(ex.table["destruction_kJ_kg"].sum() * 1e3 - (c.w_comp - ex.w_min)) < 1e-6 * c.w_comp,
                "exergy balance does not close")
        _expect(0.2 < ex.efficiency < 0.7, f"exergetic efficiency {ex.efficiency:.2f} outside 0.2-0.7")
        _expect((ex.table["destruction_kJ_kg"] > -1e-6).all(), "negative exergy destruction")
        return f"exergetic efficiency {ex.efficiency:.1%}"

    def co2():
        p_best, _ = optimal_gas_cooler_pressure("CO2", 268.15, 308.15)
        c = transcritical_cycle("CO2", 268.15, p_best, 308.15)
        _balance(c, "CO2")
        _expect(7.5e6 < p_best < 12e6, f"optimum {p_best / 1e6:.1f} MPa outside 7.5-12")
        _expect(2.0 < c.COP < 5.0, f"COP {c.COP:.2f} outside 2-5")
        return f"optimum {p_best / 1e6:.2f} MPa, COP {c.COP:.2f}"

    def two_stage():
        r = two_stage_cycle("R134a", 243.15, 313.15)
        q_cond = (r.states[4]["h"] - r.states[5]["h"]) / (1 - r.flash_quality)
        _expect(abs(q_cond - (r.q_evap + r.w_total)) < 1e-9 * q_cond, "two-stage first law does not close")
        _expect(r.COP > r.COP_single_stage, "two-stage should win at -30/40 C")
        return f"COP {r.COP:.2f} vs {r.COP_single_stage:.2f} ({r.cop_gain:+.1%})"

    def steam():
        base = rankine_cycle("Water", 8e6, 10e3, t_turbine_in=773.15)
        rh = rankine_cycle("Water", 8e6, 10e3, t_turbine_in=773.15, p_reheat=1.5e6)
        rg = rankine_regen_cycle("Water", 8e6, 8e5, 10e3, t_turbine_in=773.15)
        _expect(0.25 < base.efficiency < 0.45, f"efficiency {base.efficiency:.2f} outside 0.25-0.45")
        _expect(rh.steam_quality_exit > base.steam_quality_exit, "reheat should dry the exhaust")
        _expect(rg.efficiency > base.efficiency, "regeneration should raise efficiency")
        return f"simple {base.efficiency:.1%}, regen {rg.efficiency:.1%}"

    def orc():
        kw2 = dict(p_boiler=1.5e6, p_cond=2.0e5, t_turbine_in=400.0)
        plain, rec = orc_cycle("R245fa", **kw2), orc_cycle("R245fa", recup_eff=0.8, **kw2)
        _expect(0.03 < plain.efficiency < 0.2, f"efficiency {plain.efficiency:.2f} outside 0.03-0.2")
        _expect(rec.efficiency > plain.efficiency, "recuperator should help")
        return f"{plain.efficiency:.1%} -> {rec.efficiency:.1%}"

    def gas():
        b = brayton_cycle("Air", 101325.0, 8 * 101325.0, 300.0, 1300.0)
        _expect(0.35 < b.efficiency < 0.55, f"efficiency {b.efficiency:.2f} outside 0.35-0.55")
        _expect(0.3 < b.back_work_ratio < 0.6, f"back-work ratio {b.back_work_ratio:.2f} outside 0.3-0.6")
        return f"efficiency {b.efficiency:.1%}, back-work ratio {b.back_work_ratio:.2f}"

    def charge():
        r = charge_estimate("R134a", 263.15, 313.15, evaporator_l=3.0, condenser_l=4.0, liquid_line_l=1.0,
                            suction_line_l=2.0, discharge_line_l=0.5, receiver_l=3.0, superheat=5, subcool=3)
        _expect(abs(sum(r.breakdown.values()) - r.total_kg) < 1e-9 * r.total_kg, "breakdown does not add up")
        _expect(r.breakdown["liquid_line"] * 1000 > 800, "R134a liquid should be denser than 800 kg/m3")
        return f"{r.total_kg:.2f} kg for 13.5 L internal volume, gwp100 {gwp100('R134a'):.0f}"

    def ejector():
        r = ejector_cycle("R134a", 263.15, 313.15)
        _expect(r.p_evap < r.p_diffuser < r.p_cond, "diffuser pressure outside the evaporator-condenser range")
        _expect(r.omega > 0 and r.COP > 0, "implausible entrainment ratio or COP")
        return f"COP {r.COP:.2f} vs {r.COP_single_stage:.2f} valve, entrainment {r.omega:.2f}"

    def ejector_co2():
        kw = dict(superheat=0.0, eta_nozzle=0.8, eta_diffuser=0.75)
        p_best, _ = optimal_ejector_gas_cooler_pressure("CO2", 268.15, 308.15, **kw)
        r = ejector_cycle("CO2", 268.15, 308.15, p_gas_cooler=p_best, **kw)
        pcrit = _ps()("pcrit", "CO2")
        _expect(r.p_evap < r.p_diffuser < pcrit, "separator pressure should be subcritical and above the evaporator")
        _expect(r.omega > 0 and r.COP > 0, "implausible entrainment ratio or COP")
        return f"p_gc {p_best / 1e5:.0f} bar, COP {r.COP:.2f} vs {r.COP_single_stage:.2f} valve ({r.cop_gain:+.1%})"

    def economizer():
        r = economizer_cycle("R134a", 243.15, 313.15)
        _expect(0 < r.inj_ratio < 1, f"injection ratio {r.inj_ratio:.2f} out of range")
        _expect(r.COP > 0 and r.t_discharge > 313.15, "implausible COP or discharge temperature")
        return f"COP {r.COP:.2f} vs {r.COP_single_stage:.2f} single stage, injection {r.inj_ratio:.2f} kg/kg"

    def cascade():
        r = cascade_cycle("R23", "R134a", 213.15, 313.15, eta_isentropic=0.7)
        _expect(abs(r.w_total - (r.w_low + r.w_high)) < 1e-9 * r.w_total, "cascade work does not add up")
        _expect(0 < r.COP < r.COP_carnot, f"COP {r.COP:.2f} should be positive and below Carnot {r.COP_carnot:.2f}")
        return f"COP {r.COP:.2f}, mass ratio {r.mass_ratio:.2f}"

    def mixture():
        r = mixture_cycle(["R32", "R134a"], [0.3, 0.7], 273.15, 313.15)
        _balance(r, "mixture")
        _expect(r.glide_evap > 0.3, f"expected a temperature glide, got {r.glide_evap:.2f} K")
        _expect(0 < r.COP < r.cop_lorenz, f"COP {r.COP:.2f} should be below Lorenz {r.cop_lorenz:.2f}")
        return f"glide {r.glide_evap:.1f} K, COP {r.COP:.2f} vs Lorenz {r.cop_lorenz:.2f}"

    return [("Water critical temperature", water_critical), ("R134a vapour compression", r134a),
            ("R134a with suction-line HX", r134a_ihx), ("R134a exergy balance", exergy),
            ("CO2 transcritical", co2), ("R134a two-stage", two_stage), ("Water Rankine variants", steam),
            ("R245fa organic Rankine", orc), ("Air Brayton", gas),
            ("R134a charge estimate", charge), ("R134a ejector", ejector), ("CO2 transcritical ejector", ejector_co2), ("R134a economiser", economizer), ("R23/R134a cascade", cascade), ("R32/R134a mixture glide", mixture)]


def self_check(checks=None, verbose: bool = True):
    """Run the checks (default: default_checks() against real CoolProp).

    Returns a list of (name, ok, detail).  Run it once after installing CoolProp:
    python coolprop_pro.py selfcheck
    """
    results = []
    for name, fn in (default_checks() if checks is None else checks):
        try:
            ok, detail = True, str(fn() or "")
        except AssertionError as exc:
            ok, detail = False, f"check failed: {exc}"
        except Exception as exc:  # a crash is a failed check, not a crashed run
            ok, detail = False, f"{type(exc).__name__}: {str(exc).splitlines()[0][:80] if str(exc) else ''}"
        results.append((name, ok, detail))
        if verbose:
            print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    if verbose:
        print(f"{sum(r[1] for r in results)}/{len(results)} checks passed")
    return results


# ------------------------------------------------- air-standard engine cycles (Otto, Diesel, dual)
@dataclass
class AirStandardResult:
    kind: str
    states: Dict[int, Dict[str, float]]   # 1 start, 2 after compression, 3 after const-volume heat,
    efficiency: float                     # 4 after const-pressure heat, 5 after expansion
    w_net: float                          # J/kg
    q_in: float
    q_out: float
    mep: float                            # mean effective pressure, Pa
    r: float
    rp: float                             # pressure ratio during constant-volume heat addition
    rc: float                             # cutoff ratio during constant-pressure heat addition

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.states).T.rename_axis("state")


def air_standard_cycle(r: float, t1: float = 300.0, p1: float = 101325.0, rp: float = 1.0, rc: float = 1.0,
                       gamma: float = 1.4, r_gas: float = 287.0) -> AirStandardResult:
    """Ideal-gas air-standard dual cycle (constant gamma); per kg of air.

    r compression ratio, rp = P3/P2 (constant-volume heat), rc = v4/v3 (cutoff, constant-pressure heat).
    rc = 1 gives the Otto cycle, rp = 1 the Diesel cycle.  Needs no CoolProp.
    """
    if r <= 1 or rp < 1 or rc < 1 or gamma <= 1 or t1 <= 0 or p1 <= 0 or r_gas <= 0:
        raise ValueError("need r > 1, rp >= 1, rc >= 1, gamma > 1 and positive t1, p1, r_gas")
    if rp == 1.0 and rc == 1.0:
        raise ValueError("no heat addition: set rp > 1 (Otto/dual) or rc > 1 (Diesel/dual)")
    cv = r_gas / (gamma - 1.0)
    cp_ = gamma * cv
    t2 = t1 * r ** (gamma - 1.0)
    t3 = t2 * rp
    t4 = t3 * rc
    t5 = t4 * (rc / r) ** (gamma - 1.0)
    p2, p3 = p1 * r ** gamma, p1 * r ** gamma * rp
    p5 = p1 * t5 / t1                       # state 5 has the volume of state 1
    v1 = r_gas * t1 / p1
    v = {1: v1, 2: v1 / r, 3: v1 / r, 4: v1 / r * rc, 5: v1}
    T = {1: t1, 2: t2, 3: t3, 4: t4, 5: t5}
    P = {1: p1, 2: p2, 3: p3, 4: p3, 5: p5}
    q_in = cv * (t3 - t2) + cp_ * (t4 - t3)
    q_out = cv * (t5 - t1)
    w = q_in - q_out
    kind = "otto" if rc == 1.0 else "diesel" if rp == 1.0 else "dual"
    states = {i: {"T": T[i], "P": P[i], "v": v[i]} for i in range(1, 6)}
    return AirStandardResult(kind, states, w / q_in, w, q_in, q_out, w / (v1 - v1 / r), r, rp, rc)


def otto_cycle(r: float, t1: float, p1: float, t_max: float, gamma: float = 1.4, r_gas: float = 287.0):
    """Otto cycle from the peak temperature t_max (K) reached after constant-volume heat addition."""
    t2 = t1 * r ** (gamma - 1.0)
    if t_max <= t2:
        raise ValueError(f"t_max must exceed the compression-end temperature ({t2:.0f} K)")
    return air_standard_cycle(r, t1, p1, rp=t_max / t2, gamma=gamma, r_gas=r_gas)


def diesel_cycle(r: float, t1: float, p1: float, t_max: float, gamma: float = 1.4, r_gas: float = 287.0):
    """Diesel cycle from the peak temperature t_max (K) reached after constant-pressure heat addition."""
    t2 = t1 * r ** (gamma - 1.0)
    if t_max <= t2:
        raise ValueError(f"t_max must exceed the compression-end temperature ({t2:.0f} K)")
    return air_standard_cycle(r, t1, p1, rc=t_max / t2, gamma=gamma, r_gas=r_gas)


# --------------------------------------------------------------------- plant sizing
def size_plant(result, duty_kw: float, eta_vol: float = 0.85, eta_motor: float = 0.92,
               hours_per_year: Optional[float] = None, price_per_kwh: Optional[float] = None) -> Dict[str, float]:
    """Scale a per-kilogram cycle to a real duty.

    Refrigeration (CycleResult, MixtureResult, TwoStageResult, CascadeResult, EconomizerResult, EjectorResult): duty_kw is the cooling capacity.  Power cycles
    (RankineResult, BraytonResult, ORC): duty_kw is the net output.  Returns a dict of floats whose
    keys carry their units.  Give hours_per_year and price_per_kwh to add yearly electricity use and
    cost of a refrigeration plant at full load (a worst-case upper bound, not a seasonal estimate).
    """
    if duty_kw <= 0:
        raise ValueError("duty_kw must be positive")
    if not (0 < eta_vol <= 1 and 0 < eta_motor <= 1):
        raise ValueError("eta_vol and eta_motor must be in (0, 1]")
    if isinstance(result, (CycleResult, TwoStageResult, CascadeResult, EconomizerResult, EjectorResult)):
        two = isinstance(result, (TwoStageResult, EconomizerResult, EjectorResult))
        casc = isinstance(result, CascadeResult)
        q_e, w = result.q_evap, (result.w_total if (two or casc) else result.w_comp)
        m = duty_kw * 1e3 / q_e
        shaft = m * w
        out = {"mass_flow_kg_s": m, "compressor_shaft_kW": shaft / 1e3,
               "electrical_kW": shaft / eta_motor / 1e3,
               "heat_rejected_kW": duty_kw + shaft / 1e3}
        if casc:
            out["mass_flow_high_loop_kg_s"] = m * result.mass_ratio
        if isinstance(result, EjectorResult):
            out["mass_flow_compressor_kg_s"] = m / result.omega
        if isinstance(result, EconomizerResult):
            out["mass_flow_injection_kg_s"] = m * result.inj_ratio
        vc = float("nan") if isinstance(result, TwoStageResult) else (result.low.vol_capacity if casc else result.vol_capacity)
        flow = duty_kw * 1e3 / vc * 3600.0 if vc == vc and vc > 0 else float("nan")   # nan-safe
        out["suction_flow_m3_h"] = flow
        out["displacement_m3_h"] = flow / eta_vol
        if hours_per_year is not None and price_per_kwh is not None:
            if hours_per_year < 0 or price_per_kwh < 0:
                raise ValueError("hours_per_year and price_per_kwh must be >= 0")
            kwh = out["electrical_kW"] * hours_per_year
            out["energy_kWh_year"], out["cost_per_year"] = kwh, kwh * price_per_kwh
        return out
    if isinstance(result, (RankineResult, BraytonResult)):
        m = duty_kw * 1e3 / result.w_net
        q_in = m * result.q_in / 1e3
        return {"mass_flow_kg_s": m, "heat_input_kW": q_in, "heat_rejected_kW": q_in - duty_kw,
                "efficiency": result.efficiency}
    raise TypeError("size_plant needs a CycleResult, TwoStageResult, CascadeResult, EconomizerResult, EjectorResult, RankineResult or BraytonResult")


# ------------------------------------------------------------- cascade refrigeration (0.16.0)
@dataclass
class CascadeResult:
    fluid_low: str
    fluid_high: str
    low: CycleResult             # low-temperature loop (evaporator at t_evap)
    high: CycleResult            # high-temperature loop (condenser at t_cond)
    t_inter: float               # mean temperature of the cascade heat exchanger, K
    dt_hx: float                 # approach (condensing-low minus evaporating-high), K
    mass_ratio: float            # kg of high-loop fluid per kg of low-loop fluid
    COP: float
    COP_carnot: float
    second_law_efficiency: float
    q_evap: float                # J per kg of low-loop fluid
    w_low: float
    w_high: float                # per kg of LOW-loop fluid (already scaled by mass_ratio)
    w_total: float
    t_discharge_low: float
    t_discharge_high: float

    def table(self):
        import pandas as pd
        lo = pd.DataFrame(self.low.states).T
        hi = pd.DataFrame(self.high.states).T
        return pd.concat({"low": lo, "high": hi}, names=["loop", "state"])

    def to_dict(self) -> Dict[str, object]:
        out = {k: v for k, v in self.__dict__.items() if k not in ("low", "high")}
        out["low"], out["high"] = self.low.to_dict(), self.high.to_dict()
        return out


def cascade_cycle(fluid_low: str, fluid_high: str, t_evap: float, t_cond: float,
                  t_inter: Optional[float] = None, dt_hx: float = 5.0, superheat: float = 0.0,
                  subcool: float = 0.0, eta_isentropic: float = 0.7) -> CascadeResult:
    """Two-loop cascade refrigeration for very low evaporating temperatures (K).

    The low loop evaporates at t_evap and condenses at t_inter + dt_hx/2; the high loop evaporates at
    t_inter - dt_hx/2 and condenses at t_cond.  The cascade heat exchanger passes the low loop's
    condenser heat to the high loop's evaporator, so the mass-flow ratio is q_cond_low / q_evap_high.
    All per-kg quantities refer to the low loop.  t_inter defaults to sqrt(t_evap * t_cond).
    """
    if dt_hx < 0:
        raise ValueError("dt_hx must be >= 0")
    if t_evap <= 0 or t_cond <= t_evap:
        raise ValueError("need 0 < t_evap < t_cond (kelvin)")
    t_i = float(np.sqrt(t_evap * t_cond)) if t_inter is None else t_inter
    t_low_cond, t_high_evap = t_i + dt_hx / 2.0, t_i - dt_hx / 2.0
    if not t_evap < t_low_cond:
        raise ValueError("t_inter + dt_hx/2 must be above t_evap")
    if not t_high_evap < t_cond:
        raise ValueError("t_inter - dt_hx/2 must be below t_cond")
    kw = dict(superheat=superheat, subcool=subcool, eta_isentropic=eta_isentropic)
    low = vapor_compression_cycle(fluid_low, t_evap, t_low_cond, **kw)
    high = vapor_compression_cycle(fluid_high, t_high_evap, t_cond, **kw)
    ratio = low.q_cond / high.q_evap
    w_high = ratio * high.w_comp
    w_total = low.w_comp + w_high
    cop = low.q_evap / w_total
    cop_c = carnot_cop(t_evap, t_cond)
    return CascadeResult(fluid_low, fluid_high, low, high, t_i, dt_hx, ratio, cop, cop_c, cop / cop_c,
                         low.q_evap, low.w_comp, w_high, w_total, low.t_discharge, high.t_discharge)


def optimal_cascade_temperature(fluid_low: str, fluid_high: str, t_evap: float, t_cond: float,
                                n: int = 25, **kwargs):
    """Scan the cascade temperature; return (t_best_K, DataFrame of COP vs t_inter). Infeasible points are NaN."""
    import pandas as pd
    if n < 3:
        raise ValueError("n must be at least 3")
    dt = kwargs.get("dt_hx", 5.0)
    lo, hi = t_evap + dt / 2.0 + 1.0, t_cond - dt / 2.0 - 1.0
    if hi <= lo:
        raise ValueError("t_evap and t_cond are too close for a cascade")
    rows = []
    for t in np.linspace(lo, hi, n):
        try:
            r = cascade_cycle(fluid_low, fluid_high, t_evap, t_cond, float(t), **kwargs)
            rows.append({"t_inter_K": float(t), "COP": r.COP, "mass_ratio": r.mass_ratio})
        except Exception:
            rows.append({"t_inter_K": float(t), "COP": np.nan, "mass_ratio": np.nan})
    df = pd.DataFrame(rows).set_index("t_inter_K")
    if df["COP"].isna().all():
        raise ValueError("no feasible cascade temperature found for these fluids and temperatures")
    return float(df["COP"].idxmax()), df


# ------------------------------------------- absorption chiller, thermodynamic bound (0.16.0)
@dataclass
class AbsorptionResult:
    t_gen: float
    t_amb: float
    t_evap: float
    cop_max: float               # reversible three-temperature limit
    eta_ii: float                # second-law efficiency = cop / cop_max
    cop: float                   # heat-driven COP = Q_evap / Q_generator
    q_evap_kw: float
    q_gen_kw: float              # driving heat
    q_reject_kw: float           # absorber + condenser heat to ambient
    cop_carnot_electric: float   # reversible vapour-compression COP, same evaporator/ambient


def absorption_cop_max(t_gen: float, t_amb: float, t_evap: float) -> float:
    """Reversible absorption-chiller COP: (1 - Tamb/Tgen) * Tevap / (Tamb - Tevap), temperatures in K."""
    if not 0 < t_evap < t_amb < t_gen:
        raise ValueError("need 0 < t_evap < t_amb < t_gen (kelvin)")
    return (1.0 - t_amb / t_gen) * t_evap / (t_amb - t_evap)


def absorption_chiller(duty_kw: float, t_gen: float, t_amb: float, t_evap: float,
                       eta_ii: float = 0.35, cop: Optional[float] = None) -> AbsorptionResult:
    """Size a heat-driven chiller from its second-law bound (no working-fluid properties needed).

    Give either eta_ii (second-law efficiency, default 0.35 is an assumption typical of single-effect
    LiBr-water) or the manufacturer's cop.  Heat balance: Q_reject = Q_evap + Q_generator
    (pump work neglected).
    """
    if duty_kw <= 0:
        raise ValueError("duty_kw must be positive")
    cmax = absorption_cop_max(t_gen, t_amb, t_evap)
    if cop is not None:
        if not 0 < cop <= cmax:
            raise ValueError(f"cop must be in (0, {cmax:.3f}] (the reversible limit for these temperatures)")
        eta = cop / cmax
    else:
        if not 0 < eta_ii <= 1:
            raise ValueError("eta_ii must be in (0, 1]")
        eta, cop = eta_ii, eta_ii * cmax
    q_gen = duty_kw / cop
    return AbsorptionResult(t_gen, t_amb, t_evap, cmax, eta, cop, duty_kw, q_gen, duty_kw + q_gen,
                            carnot_cop(t_evap, t_amb))


# ------------------------------------------ zeotropic mixtures with temperature glide (0.16.0)
def mixture_string(components: Sequence[str], fractions: Sequence[float]) -> str:
    """CoolProp HEOS mixture name such as 'R32[0.3]&R134a[0.7]'. Fractions are MOLE fractions; they are normalised."""
    if len(components) != len(fractions) or len(components) < 2:
        raise ValueError("give at least two components and one fraction each")
    if any(f <= 0 for f in fractions):
        raise ValueError("fractions must be positive")
    tot = float(sum(fractions))
    return "&".join(f"{c}[{f / tot:.6g}]" for c, f in zip(components, fractions))


@dataclass
class MixtureResult(CycleResult):
    components: Sequence[str] = ()
    fractions: Sequence[float] = ()
    glide_evap: float = float("nan")      # dew minus bubble temperature at p_evap, K
    glide_cond: float = float("nan")      # dew minus bubble temperature at p_cond, K
    t_mean_evap: float = float("nan")     # entropic-mean temperatures, K
    t_mean_cond: float = float("nan")
    cop_lorenz: float = float("nan")      # reversible COP for the same glide (replaces Carnot as the reference)


def mixture_cycle(components: Sequence[str], fractions: Sequence[float], t_evap_dew: float,
                  t_cond_dew: float, superheat: float = 0.0, subcool: float = 0.0,
                  eta_isentropic: float = 0.7) -> MixtureResult:
    """Vapour-compression cycle for a zeotropic mixture.

    t_evap_dew / t_cond_dew are the dew-point temperatures (K) at the evaporator and condenser
    pressures, so the evaporator inlet is colder than t_evap_dew by the glide.  States 1-4 as in
    vapor_compression_cycle.  The second-law reference is the Lorenz COP (reversible cycle with
    sliding temperatures); it is stored in COP_carnot / cop_lorenz.
    """
    if superheat < 0 or subcool < 0 or not 0 < eta_isentropic <= 1:
        raise ValueError("superheat, subcool >= 0 and eta_isentropic in (0, 1] required")
    if t_evap_dew <= 0 or t_cond_dew <= t_evap_dew:
        raise ValueError("need 0 < t_evap_dew < t_cond_dew (kelvin)")
    fluid = mixture_string(components, fractions)
    ps = _ps()
    tcrit = _safe(ps, "Tcrit", fluid)
    if not np.isnan(tcrit) and t_cond_dew >= tcrit:
        raise ValueError(f"t_cond_dew ({t_cond_dew:.1f} K) must be below the mixture critical temperature ({tcrit:.1f} K)")
    p_e = ps("P", "T", t_evap_dew, "Q", 1, fluid)
    p_c = ps("P", "T", t_cond_dew, "Q", 1, fluid)
    t_bub_e, t_bub_c = ps("T", "P", p_e, "Q", 0, fluid), ps("T", "P", p_c, "Q", 0, fluid)
    if superheat > 0:
        t1 = t_evap_dew + superheat
        h1, s1 = ps("H", "T", t1, "P", p_e, fluid), ps("S", "T", t1, "P", p_e, fluid)
    else:
        t1 = t_evap_dew
        h1, s1 = ps("H", "P", p_e, "Q", 1, fluid), ps("S", "P", p_e, "Q", 1, fluid)
    if subcool > 0:
        t3 = t_bub_c - subcool
        h3, s3 = ps("H", "T", t3, "P", p_c, fluid), ps("S", "T", t3, "P", p_c, fluid)
    else:
        t3 = t_bub_c
        h3, s3 = ps("H", "P", p_c, "Q", 0, fluid), ps("S", "P", p_c, "Q", 0, fluid)
    h2s = ps("H", "P", p_c, "S", s1, fluid)
    m = cycle_metrics(h1, h2s, h3, eta_isentropic)
    h2 = m["h2"]
    t2, s2 = ps("T", "P", p_c, "H", h2, fluid), ps("S", "P", p_c, "H", h2, fluid)
    s4, t4 = ps("S", "P", p_e, "H", h3, fluid), ps("T", "P", p_e, "H", h3, fluid)
    states = {
        1: {"T": t1, "P": p_e, "h": h1, "s": s1, "x": float("nan")},
        2: {"T": t2, "P": p_c, "h": h2, "s": s2, "x": float("nan")},
        3: {"T": t3, "P": p_c, "h": h3, "s": s3, "x": float("nan")},
        4: {"T": t4, "P": p_e, "h": h3, "s": s4, "x": ps("Q", "P", p_e, "H", h3, fluid)},
    }
    if s1 <= s4 or s2 <= s3:
        raise ValueError("non-physical entropy change in a heat exchanger")
    tm_e, tm_c = (h1 - h3) / (s1 - s4), (h2 - h3) / (s2 - s3)
    if tm_c <= tm_e:
        raise ValueError("mean condensing temperature must exceed mean evaporating temperature")
    lorenz = tm_e / (tm_c - tm_e)
    rho1 = _safe(ps, "D", "T", t1, "P", p_e, fluid) if superheat > 0 else _safe(ps, "D", "P", p_e, "Q", 1, fluid)
    return MixtureResult(fluid, states, m["COP"], lorenz, m["COP"] / lorenz, m["q_evap"], m["q_cond"],
                         m["w_comp"], 1000.0 / m["q_evap"], p_evap=p_e, p_cond=p_c, pressure_ratio=p_c / p_e,
                         t_discharge=t2, vol_capacity=m["q_evap"] * rho1, cop_heating=m["COP_heating"],
                         components=list(components), fractions=[f / sum(fractions) for f in fractions],
                         glide_evap=t_evap_dew - t_bub_e, glide_cond=t_cond_dew - t_bub_c,
                         t_mean_evap=tm_e, t_mean_cond=tm_c, cop_lorenz=lorenz)


def optimal_ejector_gas_cooler_pressure(fluid: str, t_evap: float, t_gc_out: float, p_min: Optional[float] = None,
                                        p_max: Optional[float] = None, n: int = 25, **kwargs):
    """Scan the gas-cooler pressure of a transcritical ejector cycle; return (p_best_Pa, DataFrame).

    Default range 1.02 to 2.0 times the critical pressure; infeasible points are NaN.  kwargs go to ejector_cycle.
    """
    import pandas as pd
    if n < 3:
        raise ValueError("n must be at least 3")
    pcrit = _safe(_ps(), "pcrit", fluid)
    lo = p_min if p_min is not None else 1.02 * pcrit
    hi = p_max if p_max is not None else 2.0 * pcrit
    if not lo < hi:
        raise ValueError("p_min must be below p_max")
    rows = []
    for p in np.linspace(lo, hi, n):
        try:
            r = ejector_cycle(fluid, t_evap, t_gc_out, p_gas_cooler=float(p), **kwargs)
            rows.append({"p_gc_bar": p / 1e5, "COP": r.COP, "COP_single_stage": r.COP_single_stage, "omega": r.omega})
        except Exception:
            rows.append({"p_gc_bar": p / 1e5, "COP": np.nan, "COP_single_stage": np.nan, "omega": np.nan})
    df = pd.DataFrame(rows).set_index("p_gc_bar")
    if df["COP"].isna().all():
        raise ValueError("no valid ejector cycle in the scanned pressure range")
    return float(df["COP"].idxmax()) * 1e5, df


# ------------------------------- closed economiser (subcooler + vapour injection), 0.17.0
@dataclass
class EconomizerResult:
    fluid: str
    states: Dict[int, Dict[str, float]]
    COP: float
    COP_single_stage: float      # same duty, no economiser, same superheat/subcool/efficiency
    p_inter: float               # injection (intermediate) pressure, Pa
    inj_ratio: float             # injected vapour per kg through the evaporator
    q_evap: float                # J per kg through the evaporator
    w_total: float               # J per kg through the evaporator (both compression stages)
    t_discharge: float
    vol_capacity: float          # J per m3 of first-stage suction vapour

    @property
    def cop_gain(self) -> float:
        return self.COP / self.COP_single_stage - 1.0

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.states).T.rename_axis("state")

    def to_dict(self) -> Dict[str, object]:
        return dict(self.__dict__)


def economizer_cycle(fluid: str, t_evap: float, t_cond: float, p_inter: Optional[float] = None,
                     superheat: float = 0.0, subcool: float = 0.0, dt_sub: float = 5.0,
                     inj_superheat: float = 0.0, eta_isentropic: float = 0.7,
                     eta_stage1: Optional[float] = None, eta_stage2: Optional[float] = None) -> EconomizerResult:
    """Single-compressor cycle with a closed (subcooler) economiser and vapour injection (scroll EVI style).

    Part of the condenser liquid is throttled to p_inter and evaporated in a subcooler, cooling the rest
    of the liquid to within dt_sub of the saturation temperature at p_inter.  The injected vapour mixes
    with the first-stage discharge at p_inter and the mixture is compressed to p_cond.  The injection
    port is modelled as two ideal-mixing compression stages with the same isentropic efficiency.
    States: 1 evaporator exit, 2 first-stage outlet, 3 after mixing, 4 discharge, 5 condenser exit,
    6 injection after its valve, 7 injection vapour leaving the subcooler, 8 main liquid after the
    subcooler, 9 after the main valve.  All per kg through the evaporator; p_inter defaults to
    sqrt(p_evap * p_cond), see optimal_economizer_pressure.
    """
    eta1 = eta_isentropic if eta_stage1 is None else eta_stage1
    eta2 = eta_isentropic if eta_stage2 is None else eta_stage2
    if superheat < 0 or subcool < 0 or dt_sub < 0 or inj_superheat < 0 or not (0 < eta_isentropic <= 1
            and 0 < eta1 <= 1 and 0 < eta2 <= 1):
        raise ValueError("superheat, subcool, dt_sub, inj_superheat >= 0 and efficiencies in (0, 1] required")
    ps = _ps()
    tcrit = _safe(ps, "Tcrit", fluid)
    if not np.isnan(tcrit) and t_cond >= tcrit:
        raise ValueError("t_cond must be below the critical temperature")
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    p_c = ps("P", "T", t_cond, "Q", 0, fluid)
    p_i = float(np.sqrt(p_e * p_c)) if p_inter is None else p_inter
    if not p_e < p_i < p_c:
        raise ValueError("p_inter must lie between the evaporating and condensing pressures")
    if superheat > 0:
        t1 = t_evap + superheat
        h1, s1 = ps("H", "T", t1, "P", p_e, fluid), ps("S", "T", t1, "P", p_e, fluid)
    else:
        t1 = t_evap
        h1, s1 = ps("H", "P", p_e, "Q", 1, fluid), ps("S", "P", p_e, "Q", 1, fluid)
    h2 = h1 + (ps("H", "P", p_i, "S", s1, fluid) - h1) / eta1
    t5 = t_cond - subcool
    h5 = ps("H", "T", t5, "P", p_c, fluid) if subcool > 0 else ps("H", "P", p_c, "Q", 0, fluid)
    t_sat_i = ps("T", "P", p_i, "Q", 1, fluid)
    t8 = t_sat_i + dt_sub
    if not t8 < t5:
        raise ValueError("no subcooling possible: p_inter is too high for this approach temperature")
    h8 = ps("H", "T", t8, "P", p_c, fluid)
    h7 = ps("H", "T", t_sat_i + inj_superheat, "P", p_i, fluid) if inj_superheat > 0 else ps("H", "P", p_i, "Q", 1, fluid)
    if h7 <= h5 or h8 >= h5:
        raise ValueError("non-physical economiser heat balance")
    x = (h5 - h8) / (h7 - h5)                      # injected kg per kg through the evaporator
    h3 = (h2 + x * h7) / (1.0 + x)
    s3 = ps("S", "P", p_i, "H", h3, fluid)
    h4 = h3 + (ps("H", "P", p_c, "S", s3, fluid) - h3) / eta2
    q_evap = h1 - h8
    w_total = (h2 - h1) + (1.0 + x) * (h4 - h3)
    if q_evap <= 0 or w_total <= 0 or x <= 0:
        raise ValueError("non-physical economiser cycle")
    S = lambda p, h: ps("S", "P", p, "H", h, fluid)
    T = lambda p, h: ps("T", "P", p, "H", h, fluid)
    states = {
        1: {"T": t1, "P": p_e, "h": h1, "s": s1},
        2: {"T": T(p_i, h2), "P": p_i, "h": h2, "s": S(p_i, h2)},
        3: {"T": T(p_i, h3), "P": p_i, "h": h3, "s": s3},
        4: {"T": T(p_c, h4), "P": p_c, "h": h4, "s": S(p_c, h4)},
        5: {"T": t5, "P": p_c, "h": h5, "s": S(p_c, h5)},
        6: {"T": t_sat_i, "P": p_i, "h": h5, "s": S(p_i, h5), "x": ps("Q", "P", p_i, "H", h5, fluid)},
        7: {"T": t_sat_i + inj_superheat, "P": p_i, "h": h7, "s": S(p_i, h7)},
        8: {"T": t8, "P": p_c, "h": h8, "s": S(p_c, h8)},
        9: {"T": t_evap, "P": p_e, "h": h8, "s": S(p_e, h8), "x": ps("Q", "P", p_e, "H", h8, fluid)},
    }
    single = vapor_compression_cycle(fluid, t_evap, t_cond, superheat, subcool, eta_isentropic)
    rho1 = _safe(ps, "D", "T", t1, "P", p_e, fluid) if superheat > 0 else _safe(ps, "D", "P", p_e, "Q", 1, fluid)
    return EconomizerResult(fluid, states, q_evap / w_total, single.COP, p_i, x, q_evap, w_total,
                            states[4]["T"], q_evap * rho1)


def optimal_economizer_pressure(fluid: str, t_evap: float, t_cond: float, n: int = 25, **kwargs):
    """Scan the injection pressure; return (p_best_Pa, DataFrame of COP vs pressure). Infeasible points are NaN."""
    import pandas as pd
    if n < 3:
        raise ValueError("n must be at least 3")
    ps = _ps()
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    p_c = ps("P", "T", t_cond, "Q", 0, fluid)
    rows = []
    for p in np.geomspace(p_e * 1.05, p_c * 0.95, n):
        try:
            r = economizer_cycle(fluid, t_evap, t_cond, float(p), **kwargs)
            rows.append({"p_inter_bar": p / 1e5, "COP": r.COP, "inj_ratio": r.inj_ratio})
        except Exception:
            rows.append({"p_inter_bar": p / 1e5, "COP": np.nan, "inj_ratio": np.nan})
    df = pd.DataFrame(rows).set_index("p_inter_bar")
    if df["COP"].isna().all():
        raise ValueError("no feasible injection pressure found")
    return float(df["COP"].idxmax()) * 1e5, df


# ------------------------------------- ejector expansion refrigeration cycle, 0.18.0
@dataclass
class EjectorResult:
    fluid: str
    states: Dict[int, Dict[str, float]]
    COP: float
    COP_single_stage: float      # same duty, plain expansion valve, same superheat/subcool/efficiency
    omega: float                 # entrainment ratio: evaporator flow / compressor (motive) flow
    p_evap: float
    p_diffuser: float            # separator pressure = compressor suction pressure, Pa
    p_cond: float
    q_evap: float                # J per kg through the evaporator
    w_total: float               # J per kg through the evaporator (compressor work)
    t_discharge: float
    vol_capacity: float          # J of cooling per m3 of compressor suction vapour
    nozzle_loss: float = float("nan")    # J per kg motive flow lost in the nozzle (h4 - h4 isentropic)
    diffuser_loss: float = float("nan")  # J per kg motive flow lost in the diffuser (kinetic energy not recovered)

    @property
    def cop_gain(self) -> float:
        return self.COP / self.COP_single_stage - 1.0

    @property
    def pressure_lift(self) -> float:
        """Diffuser pressure over evaporator pressure: the compression the ejector does for free."""
        return self.p_diffuser / self.p_evap

    def table(self):
        import pandas as pd
        return pd.DataFrame(self.states).T.rename_axis("state")

    def to_dict(self) -> Dict[str, object]:
        return dict(self.__dict__)


def ejector_cycle(fluid: str, t_evap: float, t_cond: float, superheat: float = 0.0, subcool: float = 0.0,
                  eta_nozzle: float = 0.8, eta_diffuser: float = 0.75,
                  eta_isentropic: float = 0.7, p_gas_cooler: Optional[float] = None) -> EjectorResult:
    """Subcritical refrigeration cycle with an ejector and a liquid-vapour separator.

    The condenser liquid expands through the motive nozzle to the evaporator pressure and entrains the
    evaporator vapour (taken at rest); the mixed jet is slowed in the diffuser, which recovers pressure.
    A separator at the diffuser pressure sends its vapour to the compressor and its liquid through a
    valve to the evaporator, so the compressor draws at p_diffuser instead of p_evap.  The entrainment
    ratio is the one for which the diffuser outlet has exactly the separator quality 1/(1+omega).
    States: 1 compressor inlet (separator vapour), 2 compressor outlet, 3 condenser exit, 4 motive
    nozzle exit, 5 evaporator exit (suction stream), 6 mixed jet before the diffuser, 7 diffuser outlet,
    8 separator liquid, 9 evaporator inlet.  Per kg through the evaporator.

    Subcritical by default (t_cond below critical).  Give p_gas_cooler (Pa) for the transcritical
    variant used with CO2: t_cond is then the gas-cooler outlet temperature, subcool is ignored and the
    comparison cycle is transcritical_cycle.  See optimal_ejector_gas_cooler_pressure.
    """
    if superheat < 0 or subcool < 0:
        raise ValueError("superheat and subcool must be >= 0")
    if not (0 < eta_nozzle <= 1 and 0 < eta_diffuser <= 1 and 0 < eta_isentropic <= 1):
        raise ValueError("eta_nozzle, eta_diffuser and eta_isentropic must be in (0, 1]")
    ps = _ps()
    trans = p_gas_cooler is not None
    tcrit = _safe(ps, "Tcrit", fluid)
    if not trans and not np.isnan(tcrit) and t_cond >= tcrit:
        raise ValueError("t_cond must be below the critical temperature")
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    p_c = p_gas_cooler if trans else ps("P", "T", t_cond, "Q", 0, fluid)
    if not p_e < p_c or t_evap >= (tcrit if not np.isnan(tcrit) else np.inf):
        raise ValueError("t_evap must be below t_cond and the critical temperature, and p_gas_cooler above p_evap")
    t3 = t_cond if trans else t_cond - subcool
    use_tp = trans or subcool > 0
    h3 = ps("H", "T", t3, "P", p_c, fluid) if use_tp else ps("H", "P", p_c, "Q", 0, fluid)
    s3 = ps("S", "T", t3, "P", p_c, fluid) if use_tp else ps("S", "P", p_c, "Q", 0, fluid)
    h4s = ps("H", "P", p_e, "S", s3, fluid)              # isentropic nozzle exit
    h4 = h3 - eta_nozzle * (h3 - h4s)
    u_m = float(np.sqrt(2.0 * (h3 - h4)))
    t5 = t_evap + superheat
    h5 = ps("H", "T", t5, "P", p_e, fluid) if superheat > 0 else ps("H", "P", p_e, "Q", 1, fluid)
    s5 = ps("S", "T", t5, "P", p_e, fluid) if superheat > 0 else ps("S", "P", p_e, "Q", 1, fluid)

    def diffuser(w):
        """For entrainment ratio w: (p_d, h_stagnation, h_mix, residual of the separator quality)."""
        h0 = (h4 + 0.5 * u_m ** 2 + w * h5) / (1.0 + w)
        u_mix = u_m / (1.0 + w)
        h_mix = h0 - 0.5 * u_mix ** 2
        s_mix = ps("S", "P", p_e, "H", h_mix, fluid)
        h_target = h_mix + eta_diffuser * 0.5 * u_mix ** 2
        lo, hi = p_e, p_c
        if ps("H", "P", hi, "S", s_mix, fluid) < h_target:
            raise ValueError("diffuser would need to lift above the condensing pressure")
        for _ in range(60):
            mid = float(np.sqrt(lo * hi))
            if ps("H", "P", mid, "S", s_mix, fluid) < h_target:
                lo = mid
            else:
                hi = mid
            if hi / lo - 1.0 < 1e-9:
                break
        p_d = float(np.sqrt(lo * hi))
        return p_d, h0, h_mix, ps("Q", "P", p_d, "H", h0, fluid) - 1.0 / (1.0 + w)

    def resid(w):
        try:
            return diffuser(w)[3]
        except Exception:
            return float("nan")

    lo, hi = 1e-3, 20.0
    r_lo, r_hi = resid(lo), resid(hi)
    if np.isnan(r_lo) or np.isnan(r_hi) or r_lo * r_hi > 0:
        raise ValueError("no ejector solution for these conditions (entrainment ratio not bracketed)")
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        r_mid = resid(mid)
        if np.isnan(r_mid):
            raise ValueError("ejector solver left the valid region")
        if r_lo * r_mid <= 0:
            hi = mid
        else:
            lo, r_lo = mid, r_mid
        if hi - lo < 1e-10:
            break
    omega = 0.5 * (lo + hi)
    p_d, h0, h_mix, _ = diffuser(omega)
    if not p_e < p_d < p_c:
        raise ValueError("non-physical ejector solution")
    h1, s1 = ps("H", "P", p_d, "Q", 1, fluid), ps("S", "P", p_d, "Q", 1, fluid)
    h8 = ps("H", "P", p_d, "Q", 0, fluid)
    h2 = h1 + (ps("H", "P", p_c, "S", s1, fluid) - h1) / eta_isentropic
    q_evap = h5 - h8                                     # per kg through the evaporator
    w_total = (h2 - h1) / omega                          # compressor work per kg through the evaporator
    if q_evap <= 0 or w_total <= 0:
        raise ValueError("non-physical ejector cycle")
    S = lambda p, h: ps("S", "P", p, "H", h, fluid)
    T = lambda p, h: ps("T", "P", p, "H", h, fluid)
    states = {
        1: {"T": T(p_d, h1), "P": p_d, "h": h1, "s": s1, "x": 1.0},
        2: {"T": T(p_c, h2), "P": p_c, "h": h2, "s": S(p_c, h2)},
        3: {"T": t3, "P": p_c, "h": h3, "s": s3},
        4: {"T": T(p_e, h4), "P": p_e, "h": h4, "s": S(p_e, h4), "x": ps("Q", "P", p_e, "H", h4, fluid)},
        5: {"T": t5, "P": p_e, "h": h5, "s": s5},
        6: {"T": T(p_e, h_mix), "P": p_e, "h": h_mix, "s": S(p_e, h_mix)},
        7: {"T": T(p_d, h0), "P": p_d, "h": h0, "s": S(p_d, h0), "x": 1.0 / (1.0 + omega)},
        8: {"T": T(p_d, h8), "P": p_d, "h": h8, "s": S(p_d, h8), "x": 0.0},
        9: {"T": t_evap, "P": p_e, "h": h8, "s": S(p_e, h8), "x": ps("Q", "P", p_e, "H", h8, fluid)},
    }
    if trans:
        single = transcritical_cycle(fluid, t_evap, p_c, t_cond, superheat=superheat, eta_isentropic=eta_isentropic)
    else:
        single = vapor_compression_cycle(fluid, t_evap, t_cond, superheat, subcool, eta_isentropic)
    rho1 = _safe(ps, "D", "P", p_d, "Q", 1, fluid)
    u_mix = u_m / (1.0 + omega)
    nozzle_loss = h4 - h4s                               # J per kg of motive flow
    diffuser_loss = (1.0 + omega) * (1.0 - eta_diffuser) * 0.5 * u_mix ** 2   # J per kg of motive flow
    return EjectorResult(fluid, states, q_evap / w_total, single.COP, omega, p_e, p_d, p_c, q_evap, w_total,
                         states[2]["T"], q_evap * omega * rho1,
                         nozzle_loss=float(nozzle_loss), diffuser_loss=float(diffuser_loss))


# ------------------------------------------- charge estimate, leak impact and TEWI, 0.20.0
@dataclass
class ChargeResult:
    fluid: str
    total_kg: float
    breakdown: Dict[str, float]          # kg per component
    assumptions: Dict[str, float]

    @property
    def fractions(self) -> Dict[str, float]:
        return {k: v / self.total_kg for k, v in self.breakdown.items()}

    def table(self):
        import pandas as pd
        df = pd.DataFrame({"kg": self.breakdown})
        df["share"] = df["kg"] / self.total_kg
        return df.rename_axis("component")


def charge_estimate(fluid: str, t_evap: float, t_cond: float, evaporator_l: float = 0.0, condenser_l: float = 0.0,
                    liquid_line_l: float = 0.0, suction_line_l: float = 0.0, discharge_line_l: float = 0.0,
                    receiver_l: float = 0.0, superheat: float = 0.0, subcool: float = 0.0,
                    evap_vapour_fraction: float = 0.75, cond_liquid_fraction: float = 0.25,
                    receiver_liquid_fraction: float = 0.3) -> ChargeResult:
    """Volume-times-density estimate of the refrigerant charge (internal volumes in litres).

    Evaporator and condenser are two-phase at their saturation pressure with the given volume fractions
    (vapour in the evaporator, liquid in the condenser; the defaults are rule-of-thumb assumptions, not
    measurements).  The liquid line is subcooled liquid at the condensing pressure, the suction line vapour
    at the evaporating pressure (superheated if given) and the discharge line saturated vapour at the
    condensing pressure, which slightly overestimates its mass.  Oil absorption, accumulators and heat
    exchanger geometry are not modelled: treat the result as a first estimate to compare designs.
    """
    vols = dict(evaporator=evaporator_l, condenser=condenser_l, liquid_line=liquid_line_l,
                suction_line=suction_line_l, discharge_line=discharge_line_l, receiver=receiver_l)
    if any(v < 0 for v in vols.values()):
        raise ValueError("volumes must be >= 0")
    if sum(vols.values()) <= 0:
        raise ValueError("give at least one internal volume")
    if superheat < 0 or subcool < 0:
        raise ValueError("superheat and subcool must be >= 0")
    for name, f in (("evap_vapour_fraction", evap_vapour_fraction), ("cond_liquid_fraction", cond_liquid_fraction),
                    ("receiver_liquid_fraction", receiver_liquid_fraction)):
        if not 0 <= f <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
    if not 0 < t_evap < t_cond:
        raise ValueError("need 0 < t_evap < t_cond (kelvin)")
    ps = _ps()
    p_e = ps("P", "T", t_evap, "Q", 1, fluid)
    p_c = ps("P", "T", t_cond, "Q", 0, fluid)
    rho_g_e, rho_l_e = ps("D", "P", p_e, "Q", 1, fluid), ps("D", "P", p_e, "Q", 0, fluid)
    rho_g_c, rho_l_c = ps("D", "P", p_c, "Q", 1, fluid), ps("D", "P", p_c, "Q", 0, fluid)
    rho_liq = ps("D", "T", t_cond - subcool, "P", p_c, fluid) if subcool > 0 else rho_l_c
    rho_suc = ps("D", "T", t_evap + superheat, "P", p_e, fluid) if superheat > 0 else rho_g_e
    dens = {"evaporator": evap_vapour_fraction * rho_g_e + (1 - evap_vapour_fraction) * rho_l_e,
            "condenser": cond_liquid_fraction * rho_l_c + (1 - cond_liquid_fraction) * rho_g_c,
            "liquid_line": rho_liq, "suction_line": rho_suc, "discharge_line": rho_g_c,
            "receiver": receiver_liquid_fraction * rho_l_c + (1 - receiver_liquid_fraction) * rho_g_c}
    breakdown = {k: vols[k] / 1000.0 * dens[k] for k in vols if vols[k] > 0}
    return ChargeResult(fluid, sum(breakdown.values()), breakdown,
                        {"evap_vapour_fraction": evap_vapour_fraction, "cond_liquid_fraction": cond_liquid_fraction,
                         "receiver_liquid_fraction": receiver_liquid_fraction})


def gwp100(fluid: str) -> float:
    """100-year global warming potential from CoolProp (NaN when it has no value for the fluid)."""
    return _safe(_ps(), "GWP100", fluid)


@dataclass
class TEWIResult:
    direct_kg_co2e: float        # leakage during operation plus losses at end of life
    leakage_kg_co2e: float
    end_of_life_kg_co2e: float
    indirect_kg_co2e: float      # electricity
    total_kg_co2e: float
    refrigerant_leaked_kg: float

    @property
    def direct_share(self) -> float:
        return self.direct_kg_co2e / self.total_kg_co2e if self.total_kg_co2e > 0 else float("nan")


def tewi(charge_kg: float, gwp: float, leak_rate_year: float, years: float, annual_kwh: float,
         grid_kg_co2_per_kwh: float, recovery_eff: float = 0.0) -> TEWIResult:
    """Total equivalent warming impact: GWP * (leak_rate * years + (1 - recovery_eff)) * charge + electricity.

    leak_rate_year is a fraction of the charge per year (0.05 = 5 percent); recovery_eff is the fraction
    recovered at end of life.  grid_kg_co2_per_kwh has no default because it depends on where the plant runs.
    """
    if charge_kg <= 0 or years <= 0:
        raise ValueError("charge_kg and years must be positive")
    if gwp < 0 or annual_kwh < 0 or grid_kg_co2_per_kwh < 0:
        raise ValueError("gwp, annual_kwh and grid_kg_co2_per_kwh must be >= 0")
    if not 0 <= leak_rate_year <= 1 or not 0 <= recovery_eff <= 1:
        raise ValueError("leak_rate_year and recovery_eff must be between 0 and 1")
    leak = gwp * charge_kg * leak_rate_year * years
    eol = gwp * charge_kg * (1.0 - recovery_eff)
    ind = annual_kwh * years * grid_kg_co2_per_kwh
    return TEWIResult(leak + eol, leak, eol, ind, leak + eol + ind, charge_kg * leak_rate_year * years)


if __name__ == "__main__":
    raise SystemExit(main())
