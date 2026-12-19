"""Sweeps for the newer cycles and a side-by-side comparison of cycle types (0.21.0).

Everything here calls the cycle functions in coolprop_pro, so it needs the same backend (CoolProp, or the
toy fluid in the tests). Infeasible points become NaN rows instead of stopping the sweep.
"""
from typing import Dict, List, Optional, Sequence

import numpy as np

import coolprop_pro as cp

# kind -> (cycle function, name of the result's COP-at-baseline field, short label)
_KINDS = {
    "vapor": "vapour compression",
    "two_stage": "two-stage flash tank",
    "economizer": "closed economiser (EVI)",
    "ejector": "ejector expansion",
    "cascade": "cascade",
}


def _run(kind: str, fluid, **kwargs):
    """Run one cycle of the given kind. For 'cascade', fluid is a (low, high) pair."""
    if kind == "vapor":
        return cp.vapor_compression_cycle(fluid, **kwargs)
    if kind == "two_stage":
        return cp.two_stage_cycle(fluid, **kwargs)
    if kind == "economizer":
        return cp.economizer_cycle(fluid, **kwargs)
    if kind == "ejector":
        return cp.ejector_cycle(fluid, **kwargs)
    if kind == "cascade":
        low, high = fluid
        return cp.cascade_cycle(low, high, **kwargs)
    raise ValueError(f"unknown cycle kind {kind!r}; choose from {sorted(_KINDS)}")


def _metrics(kind: str, res) -> Dict[str, float]:
    """Common metrics for any cycle result. Fields a cycle does not have are NaN."""
    def get(name, default=np.nan):
        return getattr(res, name, default)

    t_dis = get("t_discharge", get("t_discharge_high"))
    return {
        "COP": float(get("COP")),
        "COP_carnot": float(get("COP_carnot")),
        "second_law_eff": float(get("second_law_efficiency")),
        "t_discharge_C": float(t_dis) - 273.15 if np.isfinite(t_dis) else np.nan,
        "cop_gain": float(get("cop_gain")) if kind in ("two_stage", "economizer", "ejector") else np.nan,
    }


def sweep_cycle(kind: str, fluid, param: str, values: Sequence[float], **kwargs):
    """COP and friends for one cycle type while a single argument varies.

    Example: sweep_cycle("ejector", "R134a", "t_cond", [305, 310, 315], t_evap=263.15)
    For kind="cascade", pass fluid as ("R23", "R134a") and t_evap / t_cond as usual.
    Returns a DataFrame indexed by the varied parameter; failed points are NaN rows.
    """
    import pandas as pd

    if kind not in _KINDS:
        raise ValueError(f"unknown cycle kind {kind!r}; choose from {sorted(_KINDS)}")
    if kind == "cascade" and (not isinstance(fluid, (tuple, list)) or len(fluid) != 2):
        raise ValueError("cascade needs fluid=(low, high)")

    base = dict(kwargs)
    rows: List[Dict[str, float]] = []
    for v in values:
        base[param] = v
        try:
            res = _run(kind, fluid, **base)
            row = _metrics(kind, res)
        except Exception:
            row = {k: np.nan for k in ("COP", "COP_carnot", "second_law_eff", "t_discharge_C", "cop_gain")}
        rows.append({param: v, **row})
    df = pd.DataFrame(rows).set_index(param)
    df.attrs["cycle"] = _KINDS[kind]
    return df


def compare_cycles(fluid: str, t_evap: float, t_cond: float, cascade_low: Optional[str] = None,
                   superheat: float = 0.0, subcool: float = 0.0, eta_isentropic: float = 0.7,
                   **extra):
    """Side-by-side table of the cycle types for one refrigerant and one operating point.

    Each row runs one cycle type with the same temperatures. cop_vs_base is COP relative to plain
    vapour compression. Cycle types that fail (for example an infeasible cascade) are NaN rows with
    the reason in 'note'. Pass cascade_low="R23" to include a cascade with that low-temperature fluid.
    Extra keyword arguments are passed to the vapour-compression reference only.
    """
    import pandas as pd

    common = dict(superheat=superheat, subcool=subcool, eta_isentropic=eta_isentropic)
    specs = [
        ("vapor", fluid, dict(t_evap=t_evap, t_cond=t_cond, **common, **extra)),
        ("two_stage", fluid, dict(t_evap=t_evap, t_cond=t_cond, **common)),
        ("economizer", fluid, dict(t_evap=t_evap, t_cond=t_cond, **common)),
        ("ejector", fluid, dict(t_evap=t_evap, t_cond=t_cond, superheat=superheat, subcool=subcool)),
    ]
    if cascade_low is not None:
        specs.append(("cascade", (cascade_low, fluid), dict(t_evap=t_evap, t_cond=t_cond,
                                                             superheat=superheat, subcool=subcool,
                                                             eta_isentropic=eta_isentropic)))

    rows = []
    base_cop = np.nan
    for kind, f, kw in specs:
        try:
            res = _run(kind, f, **kw)
            m = _metrics(kind, res)
            note = ""
        except Exception as exc:  # keep the table going; the reason is shown in the note column
            m = {k: np.nan for k in ("COP", "COP_carnot", "second_law_eff", "t_discharge_C", "cop_gain")}
            note = f"{type(exc).__name__}: {exc}"[:120]
        if kind == "vapor":
            base_cop = m["COP"]
        rows.append({"cycle": _KINDS[kind], **m, "note": note})

    df = pd.DataFrame(rows).set_index("cycle")
    df["cop_vs_base"] = df["COP"] / base_cop - 1.0 if np.isfinite(base_cop) else np.nan
    df.attrs["fluid"] = fluid
    df.attrs["t_evap"] = t_evap
    df.attrs["t_cond"] = t_cond
    return df


def comparison_report(df) -> str:
    """Plain-text version of compare_cycles for the command line."""
    lines = [
        f"{df.attrs.get('fluid', '?')}: t_evap {df.attrs.get('t_evap', float('nan')) - 273.15:.1f} C, "
        f"t_cond {df.attrs.get('t_cond', float('nan')) - 273.15:.1f} C",
    ]
    for name, r in df.iterrows():
        if np.isnan(r["COP"]):
            lines.append(f"  {name:<28} not feasible ({r['note']})")
            continue
        vs = "" if np.isnan(r["cop_vs_base"]) else f"  ({r['cop_vs_base']:+.1%} vs vapour compression)"
        lines.append(f"  {name:<28} COP {r['COP']:.3f}{vs}")
    return "\n".join(lines)


# ---- 0.21.0: efficiency sensitivity for the economiser and the ejector

def economizer_efficiency_grid(fluid: str, t_evap: float, t_cond: float, p_inter: Optional[float] = None,
                               etas_stage1: Sequence[float] = (0.6, 0.7, 0.8),
                               etas_stage2: Sequence[float] = (0.6, 0.7, 0.8), **kwargs):
    """COP of the economiser for a grid of stage-1 and stage-2 isentropic efficiencies.

    Rows are the first-stage efficiency, columns the second-stage one. Infeasible points are NaN.
    kwargs go to economizer_cycle (superheat, subcool, dt_sub, ...). Use it to see how much the answer
    depends on the efficiency assumptions before trusting one number.
    """
    import pandas as pd
    grid = np.full((len(etas_stage1), len(etas_stage2)), np.nan)
    for i, e1 in enumerate(etas_stage1):
        for j, e2 in enumerate(etas_stage2):
            try:
                grid[i, j] = cp.economizer_cycle(fluid, t_evap, t_cond, p_inter, eta_stage1=e1,
                                                 eta_stage2=e2, **kwargs).COP
            except Exception:
                pass
    return pd.DataFrame(grid, index=pd.Index(list(etas_stage1), name="eta_stage1"),
                        columns=pd.Index(list(etas_stage2), name="eta_stage2"))


def ejector_efficiency_grid(fluid: str, t_evap: float, t_cond: float,
                            etas_nozzle: Sequence[float] = (0.7, 0.8, 0.9),
                            etas_diffuser: Sequence[float] = (0.6, 0.75, 0.9), **kwargs):
    """Ejector COP gain over a valve for a grid of nozzle and diffuser efficiencies.

    Rows are the nozzle efficiency, columns the diffuser efficiency; values are cop_gain (fractional,
    e.g. 0.03 = 3 %). Infeasible points are NaN, which is common at low diffuser efficiency.
    kwargs go to ejector_cycle (superheat, subcool, eta_isentropic, p_gas_cooler, ...).
    """
    import pandas as pd
    grid = np.full((len(etas_nozzle), len(etas_diffuser)), np.nan)
    for i, en in enumerate(etas_nozzle):
        for j, ed in enumerate(etas_diffuser):
            try:
                grid[i, j] = cp.ejector_cycle(fluid, t_evap, t_cond, eta_nozzle=en, eta_diffuser=ed,
                                              **kwargs).cop_gain
            except Exception:
                pass
    return pd.DataFrame(grid, index=pd.Index(list(etas_nozzle), name="eta_nozzle"),
                        columns=pd.Index(list(etas_diffuser), name="eta_diffuser"))


def ejector_loss_table(res) -> "pd.DataFrame":
    """Energy losses of an ejector result, per kg of motive (compressor-side) flow and as a share of the
    work the nozzle would give isentropically.  The nozzle loss is the extra enthalpy at the nozzle exit,
    the diffuser loss the kinetic energy of the mixed stream that the diffuser fails to convert."""
    import pandas as pd
    total = res.nozzle_loss + res.diffuser_loss
    return pd.DataFrame(
        {"kJ_per_kg_motive": [res.nozzle_loss / 1e3, res.diffuser_loss / 1e3, total / 1e3]},
        index=["nozzle", "diffuser", "total"],
    )
