"""Streamlit front end for CoolProp Pro.

    pip install streamlit CoolProp
    streamlit run coolprop_app.py

All the logic lives in run_cycle(), which is plain Python (SI units in, figure and numbers out) and
is covered by the tests; main() only draws the widgets.
"""
from __future__ import annotations

from typing import Optional

import coolprop_compare as compare
import coolprop_plots as plots
import coolprop_pro as cp

KINDS = {
    "vapor": "Vapour-compression refrigeration",
    "transcritical": "Transcritical refrigeration (CO2)",
    "two_stage": "Two-stage refrigeration (flash intercooler)",
    "rankine": "Rankine (simple / reheat / regenerative)",
    "orc": "Organic Rankine (optional recuperator)",
    "brayton": "Gas turbine (Brayton)",
    "ejector": "Ejector expansion (separator, subcritical)",
    "economizer": "Economiser (subcooler + vapour injection)",
    "cascade": "Cascade refrigeration (two loops)",
    "mixture": "Zeotropic mixture refrigeration (glide)",
    "absorption": "Absorption chiller (heat-driven, second-law bound)",
    "engine": "Engine cycle (Otto / Diesel / dual, air-standard)",
    "rank": "Compare refrigerants (ranking)",
    "compare": "Compare cycle types at one operating point (live)",
    "seasonal": "Seasonal performance (ambient bins, part load)",
    "options": "Compare plant options (lifetime cost, payback, return)",
}


def compare_view(fluid: str, t_evap_c: float, t_cond_c: float, cascade_low: str = "") -> dict:
    """Plain-Python core of the 'Compare cycle types' page: table and bar chart, SI-free inputs in C.
    Infeasible cycle types are NaN rows in the table with the reason in 'note'."""
    import matplotlib.pyplot as plt
    tab = compare.compare_cycles(fluid, _kelvin(t_evap_c), _kelvin(t_cond_c),
                                 cascade_low=cascade_low or None)
    ok = tab[tab["COP"].notna()]
    fig, ax = plt.subplots(figsize=(7, 3.5))
    if len(ok):
        ax.barh(list(ok.index), ok["COP"].to_numpy())
    ax.set_xlabel("COP")
    ax.set_title(f"{fluid}: COP by cycle type")
    fig.tight_layout()
    title = f"{fluid}: {len(ok)} of {len(tab)} cycle types feasible"
    return {"title": title, "table": tab, "figure": fig}



def parse_bins(text: str) -> list:
    """Parse lines or commas of 'ambientC:hours:load' into (ambient K, hours, load) tuples."""
    bins = []
    for item in text.replace("\n", ",").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            t, h, l = (float(x) for x in item.split(":"))
        except ValueError:
            raise ValueError(f"bad bin {item!r}: use ambientC:hours:load, e.g. 30:3000:0.9") from None
        bins.append((t + 273.15, h, l))
    if not bins:
        raise ValueError("enter at least one bin")
    return bins


def seasonal_view(fluid: str, t_evap_c: float, design_kw: float, bins_text: str, approach: float = 8.0,
                  t_cond_min_c: float = None, cd: float = 0.25, price_per_kwh: float = None,
                  charges_text: str = "", grid: float = None, bins: list = None) -> dict:
    """Plain-Python core of the 'Seasonal performance' page: table, chart and headline numbers."""
    import coolprop_seasonal as seasonal
    names = [f.strip() for f in fluid.split(",") if f.strip()]
    if len(names) > 1:           # several fluids: ranking table (and TEWI when a grid factor is given)
        import matplotlib.pyplot as plt
        tab = seasonal.compare_fluids_seasonal(
            names, (bins if bins is not None else parse_bins(bins_text)), _kelvin(t_evap_c), design_kw, approach=approach,
            t_cond_min=_kelvin(t_cond_min_c), cd=cd,
            charges=seasonal.parse_charges(charges_text) if charges_text else None,
            grid_kg_co2_per_kwh=grid)
        ok = tab[tab["seasonal_COP"].notna()]
        fig, ax = plt.subplots(figsize=(7, 3.5))
        if len(ok):
            ax.barh(list(ok.index), ok["seasonal_COP"].to_numpy())
        ax.set_xlabel("seasonal COP")
        fig.tight_layout()
        return {"title": f"{len(ok)} of {len(tab)} fluids feasible", "table": tab, "figure": fig,
                "report": seasonal.comparison_report(tab)}
    df = seasonal.seasonal_performance(fluid, (bins if bins is not None else parse_bins(bins_text)), _kelvin(t_evap_c), design_kw,
                                       approach=approach, t_cond_min=_kelvin(t_cond_min_c), cd=cd,
                                       price_per_kwh=price_per_kwh)
    title = f"{fluid}: seasonal COP {df.attrs['seasonal_cop']:.2f}, {df.attrs['electric_kwh']:.0f} kWh/year"
    return {"title": title, "table": df, "figure": seasonal.plot_seasonal(df), "report": seasonal.seasonal_report(df)}


def table_downloads(table) -> dict:
    """Bytes for the Seasonal page's download buttons: {"csv": ..., "json": ...} (NaN is null in the JSON)."""
    import coolprop_seasonal as seasonal
    return {"csv": table.to_csv().encode("utf-8"), "json": seasonal.table_to_json(table).encode("utf-8")}


def result_downloads(res: dict) -> dict:
    """Bytes for the cycle pages' download buttons, from a run_cycle() result: {"json": ..., "csv": ...}.

    The JSON holds the title, the metrics as shown, the result's numbers in SI units (non-finite values are
    null), and, when present, the plant sizing and the exergetic efficiency. "csv" is the state table and is
    left out when the page has none.
    """
    import dataclasses
    import json
    result = res.get("result")
    if isinstance(result, cp.CycleResult):
        numbers = cp.cycle_to_dict(result)
    elif dataclasses.is_dataclass(result) and not isinstance(result, type):
        numbers = cp._result_dict(result)
    else:
        numbers = {}
    payload = {"title": res.get("title"), "metrics": res.get("metrics", {}),
               "numbers": {k: cp._json_clean(v) for k, v in numbers.items()}}
    if "sizing" in res:
        payload["sizing"] = {k: cp._json_clean(v) for k, v in res["sizing"].items()}
    if "exergy" in res:
        payload["exergetic_efficiency"] = cp._json_clean(res["exergy"].efficiency)
    out = {"json": json.dumps(payload, indent=2, allow_nan=False).encode("utf-8")}
    if res.get("table") is not None:
        out["csv"] = res["table"].to_csv().encode("utf-8")
    return out


def lifecycle_view(table, capex: float, price_per_kwh: float, years: int, discount_pct: float = 0.0,
                   maintenance_per_year: float = 0.0, escalation_pct: float = 0.0) -> dict:
    """Plain-Python core of the lifetime-cost box on the Seasonal page (single-fluid tables only)."""
    import coolprop_seasonal as seasonal
    if "electric_kwh" not in table.attrs:
        raise ValueError("lifetime cost needs a single-fluid seasonal table")
    res = seasonal.lifecycle_cost(capex, table.attrs["electric_kwh"], price_per_kwh, int(years),
                                  discount_pct / 100.0, maintenance_per_year, escalation_pct / 100.0)
    res["title"] = f"Lifetime cost over {int(years)} years (present value): {res['total_pv']:,.0f}"
    return res


def lifecycle_tornado_view(table, capex: float, price_per_kwh: float, years: int, discount_pct: float = 0.0,
                           maintenance_per_year: float = 0.0, escalation_pct: float = 0.0):
    """Tornado figure for the Seasonal page's lifetime-cost box (single-fluid tables only). Caller closes it."""
    import coolprop_plots as plots
    if "electric_kwh" not in table.attrs:
        raise ValueError("lifetime cost needs a single-fluid seasonal table")
    return plots.plot_lifecycle_tornado(capex, table.attrs["electric_kwh"], price_per_kwh, int(years),
                                        discount_pct / 100.0, maintenance_per_year, escalation_pct / 100.0)


def options_view(options_text: str, price_per_kwh: float, years: int, discount_pct: float = 0.0,
                 escalation_pct: float = 0.0, simulate: int = 0, seed: int = 0, grid: Optional[float] = None,
                 grid_decline_pct: float = 0.0, carbon_price: float = 0.0, refrigerants_text: str = "",
                 leak_pct: float = 5.0, sensitivity: bool = False, crossovers: bool = False) -> dict:
    """Plain-Python core of the 'Compare plant options' page. One plant per line, ``name:capex:kwh_per_year``
    with an optional ``:maintenance_per_year``. Returns title, the lifetime-cost table, the investment table
    (each option against the one with the least capital), a figure (caller closes it) and a text report.
    With ``simulate`` > 0 trials it also returns ``simulation`` (a table of how often each option is cheapest)
    and ``sim_figure`` (caller closes it), using the default spreads of ``coolprop_seasonal.lifecycle_samples``.
    With ``grid`` (kg CO2 per kWh, 0.45.0) it also returns ``emissions`` (tonnes CO2e per option), ``abatement``
    (cost per tonne avoided, and with ``carbon_price`` the cheapest option once carbon is priced) and
    ``emis_figure`` (caller closes it). With ``sensitivity`` as well (0.49.0) it returns ``sensitivity`` (per plant
    other than the one with the least capital, the rows of ``coolprop_seasonal.abatement_sensitivity``) and
    ``sens_figures`` (the tornado chart for each; caller closes them). With ``crossovers`` (0.50.0, needs ``grid``)
    it returns ``crossovers``, the table of carbon prices at which the cheapest plant changes, and ``cross_figure``
    (cost against carbon price, 0.53.0; caller closes it)
    (``coolprop_seasonal.carbon_crossovers``), and adds its text to ``report``. ``refrigerants_text`` is one ``name:charge_kg:gwp[:leak_percent]`` per line."""
    import coolprop_seasonal as seasonal
    opts = seasonal.parse_options([ln.strip() for ln in options_text.splitlines() if ln.strip()])
    kw = dict(price_per_kwh=price_per_kwh, years=int(years), discount_rate=discount_pct / 100.0,
              price_escalation=escalation_pct / 100.0)
    table = seasonal.compare_lifecycle(opts, **kw)
    inv = seasonal.compare_investments(opts, **kw)
    best = table.index[0]
    out = {"title": f"Cheapest over {int(years)} years: {best} ({table['total_pv'].iloc[0]:,.0f} present value)",
           "table": table, "investment": inv, "figure": plots.plot_lifecycle_compare(table),
           "report": seasonal.lifecycle_compare_report(table) + "\n" + seasonal.investment_report(inv)}
    if grid is not None:
        for name, ref in seasonal.parse_refrigerants([ln.strip() for ln in refrigerants_text.splitlines()
                                                      if ln.strip()]).items():
            if name not in opts:
                raise ValueError(f"refrigerant given for {name!r}, which is not one of the plants")
            opts[name].update(ref)
        out["emissions"] = seasonal.option_emissions(opts, grid, int(years), grid_decline_pct / 100.0,
                                                     leak_pct / 100.0)
        out["abatement"] = seasonal.abatement_cost(opts, price_per_kwh, int(years), grid, discount_pct / 100.0,
                                                   escalation_pct / 100.0, grid_decline_pct / 100.0,
                                                   carbon_price, leak_pct / 100.0)
        out["emis_figure"] = plots.plot_emissions(out["emissions"])
        if sensitivity:
            base_name = out["abatement"].attrs["baseline"]
            out["sensitivity"] = {n: seasonal.abatement_sensitivity(
                opts, n, price_per_kwh, int(years), grid, discount_pct / 100.0, escalation_pct / 100.0,
                grid_decline_pct / 100.0, leak_pct / 100.0) for n in opts if n != base_name}
            out["sens_figures"] = {n: plots.plot_abatement_tornado(rows, n) for n, rows in out["sensitivity"].items()}
            out["report"] += "\n" + "\n".join(seasonal.abatement_sensitivity_report(r, n)
                                              for n, r in out["sensitivity"].items())
        if crossovers:
            out["crossovers"] = seasonal.carbon_crossovers(opts, price_per_kwh, int(years), grid, discount_pct / 100.0,
                                                           escalation_pct / 100.0, grid_decline_pct / 100.0,
                                                           leak_pct / 100.0)
            out["cross_figure"] = plots.plot_carbon_lines(opts, price_per_kwh, int(years), grid, None,
                                                           discount_pct / 100.0, escalation_pct / 100.0,
                                                           grid_decline_pct / 100.0, leak_pct / 100.0)
            out["report"] += "\n" + seasonal.carbon_crossovers_report(out["crossovers"])
        out["report"] += "\n" + seasonal.emissions_report(out["emissions"]) + "\n" + \
            seasonal.abatement_report(out["abatement"])
    if simulate:
        if grid is not None and carbon_price > 0:         # 0.47.0: carbon priced inside the Monte Carlo
            kw = dict(kw, grid_kg_co2_per_kwh=grid, grid_decline=grid_decline_pct / 100.0,
                      carbon_price_per_t=carbon_price, leak_rate_year=leak_pct / 100.0)
        out["simulation"] = seasonal.simulate_lifecycle(opts, n=int(simulate), seed=int(seed), **kw)
        out["sim_figure"] = plots.plot_lifecycle_distribution(
            seasonal.lifecycle_samples(opts, n=int(simulate), seed=int(seed), **kw))
        out["report"] += "\n" + seasonal.simulation_report(out["simulation"])
    return out


def _kelvin(c):
    return None if c is None else c + 273.15


def _run(kind: str, fluid: str, **p) -> dict:
    """Run one cycle. Returns {"title", "metrics" (dict of label -> text), "table", "figure", "result"}.

    Temperatures in K, pressures in Pa. Optional keys per kind:
      vapor:         t_evap, t_cond, superheat, subcool, eta, ihx_eff
      transcritical: t_evap, t_gc_out, p_gas_cooler (omit to optimise), eta
      two_stage:     t_evap, t_cond, p_inter (omit to optimise), superheat, subcool, eta
      rankine:       p_boiler, p_cond, t_turbine_in, variant "simple"|"reheat"|"regen", p_mid
      orc:           p_boiler, p_cond, t_turbine_in, recup_eff
      brayton:       p_low, p_high, t_in, t_turbine_in, regen_eff
      ejector:       t_evap, t_cond, [transcritical, p_gas_cooler (omit to optimise)], superheat, subcool, eta_nozzle, eta_diffuser, eta
      economizer:    t_evap, t_cond, p_inter (omit to optimise), dt_sub, superheat, subcool, eta
      cascade:       fluid (low loop), fluid_high, t_evap, t_cond, t_inter (omit to optimise), dt_hx, superheat, subcool, eta
      mixture:       components (list), fractions (list), t_evap_dew, t_cond_dew, superheat, subcool, eta
      absorption:    q_evap_kw, t_gen, t_amb, t_evap, eta_ii or cop
      engine:        r, t1, p1, variant "otto"|"diesel"|"dual", t_max (otto, diesel), rp, rc (dual)
      rank:          fluids (list), t_evap, t_cond, superheat, subcool, eta, ihx_eff
    """
    if kind not in KINDS:
        raise ValueError(f"unknown cycle kind {kind!r}; choose from {', '.join(KINDS)}")
    if kind == "vapor":
        c = cp.vapor_compression_cycle(fluid, p["t_evap"], p["t_cond"], p.get("superheat", 0.0),
                                       p.get("subcool", 0.0), p.get("eta", 0.7), p.get("ihx_eff", 0.0))
        return _refrigeration(c, fluid)
    if kind == "transcritical":
        p_gc = p.get("p_gas_cooler")
        if p_gc is None:
            p_gc, _ = cp.optimal_gas_cooler_pressure(fluid, p["t_evap"], p["t_gc_out"],
                                                     eta_isentropic=p.get("eta", 0.7))
        c = cp.transcritical_cycle(fluid, p["t_evap"], p_gc, p["t_gc_out"], eta_isentropic=p.get("eta", 0.7))
        out = _refrigeration(c, fluid)
        out["metrics"]["Gas-cooler pressure"] = f"{p_gc / 1e5:.1f} bar"
        return out
    if kind == "two_stage":
        kw = dict(superheat=p.get("superheat", 0.0), subcool=p.get("subcool", 0.0),
                  eta_isentropic=p.get("eta", 0.7))
        p_i = p.get("p_inter")
        if p_i is None:
            p_i, _ = cp.optimal_intermediate_pressure(fluid, p["t_evap"], p["t_cond"], **kw)
        r = cp.two_stage_cycle(fluid, p["t_evap"], p["t_cond"], p_i, **kw)
        return {"title": f"{fluid}: two-stage cycle",
                "metrics": {"COP": f"{r.COP:.3f}", "Single-stage COP": f"{r.COP_single_stage:.3f}",
                            "Gain": f"{r.cop_gain:+.1%}", "Intermediate pressure": f"{r.p_inter / 1e5:.2f} bar",
                            "Flash quality": f"{r.flash_quality:.3f}",
                            "Discharge": f"{r.t_discharge - 273.15:.1f} C"},
                "table": r.table(), "figure": plots.plot_two_stage_ts(fluid, r), "result": r}
    if kind == "rankine":
        v = p.get("variant", "simple")
        args = (fluid, p["p_boiler"], p["p_cond"])
        if v == "regen":
            r = cp.rankine_regen_cycle(fluid, p["p_boiler"], p["p_mid"], p["p_cond"], p.get("t_turbine_in"))
        elif v == "reheat":
            r = cp.rankine_cycle(*args, t_turbine_in=p.get("t_turbine_in"), p_reheat=p["p_mid"])
        elif v == "simple":
            r = cp.rankine_cycle(*args, t_turbine_in=p.get("t_turbine_in"))
        else:
            raise ValueError("variant must be simple, reheat or regen")
        return _power(r, fluid, f"{fluid}: Rankine ({v})")
    if kind == "orc":
        r = cp.orc_cycle(fluid, p["p_boiler"], p["p_cond"], p.get("t_turbine_in"), recup_eff=p.get("recup_eff", 0.0))
        return _power(r, fluid, f"{fluid}: organic Rankine")
    if kind == "engine":
        v, r_ = p.get("variant", "otto"), p["r"]
        if v == "otto":
            e = cp.otto_cycle(r_, p.get("t1", 300.0), p.get("p1", 101325.0), p["t_max"])
        elif v == "diesel":
            e = cp.diesel_cycle(r_, p.get("t1", 300.0), p.get("p1", 101325.0), p["t_max"])
        elif v == "dual":
            e = cp.air_standard_cycle(r_, p.get("t1", 300.0), p.get("p1", 101325.0), p.get("rp", 1.0), p.get("rc", 1.0))
        else:
            raise ValueError("variant must be otto, diesel or dual")
        return {"title": f"{e.kind.capitalize()} cycle (air-standard)",
                "metrics": {"Efficiency": f"{e.efficiency:.1%}", "Net work": f"{e.w_net / 1e3:.1f} kJ/kg",
                            "Mean effective pressure": f"{e.mep / 1e5:.2f} bar",
                            "Peak temperature": f"{e.states[4]['T']:.0f} K",
                            "Peak pressure": f"{e.states[3]['P'] / 1e5:.1f} bar"},
                "table": e.table(), "figure": plots.plot_air_standard_pv(e), "result": e}
    if kind == "ejector":
        kw = dict(superheat=p.get("superheat", 0.0), subcool=p.get("subcool", 0.0),
                  eta_nozzle=p.get("eta_nozzle", 0.8), eta_diffuser=p.get("eta_diffuser", 0.75),
                  eta_isentropic=p.get("eta", 0.7))
        p_gc, scan = None, None
        if p.get("transcritical") or p.get("p_gas_cooler") is not None:
            p_gc = p.get("p_gas_cooler")
            if p_gc is None:
                p_gc, scan = cp.optimal_ejector_gas_cooler_pressure(fluid, p["t_evap"], p["t_cond"], **kw)
        r = cp.ejector_cycle(fluid, p["t_evap"], p["t_cond"], p_gas_cooler=p_gc, **kw)
        metrics = {"COP": f"{r.COP:.3f}", "COP with valve": f"{r.COP_single_stage:.3f}",
                   "Gain": f"{r.cop_gain:+.1%}", "Entrainment ratio": f"{r.omega:.3f}",
                   "Compressor suction": f"{r.p_diffuser / 1e5:.2f} bar (lift {r.pressure_lift:.2f}x)",
                   "Discharge": f"{r.t_discharge - 273.15:.1f} C"}
        if p_gc is not None:
            metrics["Gas-cooler pressure"] = f"{p_gc / 1e5:.1f} bar"
        return {"title": f"{fluid}: {'transcritical ' if p_gc is not None else ''}ejector cycle", "metrics": metrics,
                "table": r.table(), "figure": plots.plot_ejector_ph(fluid, r), "result": r, "sweep": None,
                "pressure_scan": scan}
    if kind == "economizer":
        kw = dict(superheat=p.get("superheat", 0.0), subcool=p.get("subcool", 0.0), dt_sub=p.get("dt_sub", 5.0),
                  eta_isentropic=p.get("eta", 0.7))
        p_i, sweep_df = p.get("p_inter"), None
        if p_i is None:
            p_i, sweep_df = cp.optimal_economizer_pressure(fluid, p["t_evap"], p["t_cond"], **kw)
        r = cp.economizer_cycle(fluid, p["t_evap"], p["t_cond"], p_i, **kw)
        return {"title": f"{fluid}: economiser cycle",
                "metrics": {"COP": f"{r.COP:.3f}", "COP without economiser": f"{r.COP_single_stage:.3f}",
                            "Gain": f"{r.cop_gain:+.1%}", "Injection pressure": f"{r.p_inter / 1e5:.2f} bar",
                            "Injected vapour": f"{r.inj_ratio:.3f} kg/kg", "Discharge": f"{r.t_discharge - 273.15:.1f} C"},
                "table": r.table(), "figure": plots.plot_economizer_ph(fluid, r), "result": r, "sweep": None,
                "pressure_scan": sweep_df}
    if kind == "cascade":
        kw = dict(dt_hx=p.get("dt_hx", 5.0), superheat=p.get("superheat", 0.0), subcool=p.get("subcool", 0.0),
                  eta_isentropic=p.get("eta", 0.7))
        hi = p["fluid_high"]
        t_i, sweep_df = p.get("t_inter"), None
        if t_i is None:
            t_i, sweep_df = cp.optimal_cascade_temperature(fluid, hi, p["t_evap"], p["t_cond"], **kw)
        r = cp.cascade_cycle(fluid, hi, p["t_evap"], p["t_cond"], t_i, **kw)
        return {"title": f"{fluid} / {hi}: cascade refrigeration",
                "metrics": {"COP": f"{r.COP:.3f}", "Second-law efficiency": f"{r.second_law_efficiency:.1%}",
                            "Cascade temperature": f"{r.t_inter - 273.15:.1f} C",
                            "Mass ratio (high/low)": f"{r.mass_ratio:.2f}",
                            "Discharge low / high": f"{r.t_discharge_low - 273.15:.0f} / {r.t_discharge_high - 273.15:.0f} C"},
                "table": r.table(), "figure": plots.plot_cascade_ph(r), "result": r, "sweep": sweep_df}
    if kind == "mixture":
        m = cp.mixture_cycle(p["components"], p["fractions"], p["t_evap_dew"], p["t_cond_dew"],
                             p.get("superheat", 0.0), p.get("subcool", 0.0), p.get("eta", 0.7))
        return {"title": f"{m.fluid}: zeotropic refrigeration cycle",
                "metrics": {"COP": f"{m.COP:.3f}", "Lorenz COP": f"{m.cop_lorenz:.3f}",
                            "Second-law efficiency": f"{m.second_law_efficiency:.1%}",
                            "Glide evap / cond": f"{m.glide_evap:.1f} / {m.glide_cond:.1f} K",
                            "Discharge": f"{m.t_discharge - 273.15:.1f} C"},
                "table": m.table(), "figure": plots.plot_mixture_glide(m), "result": m}
    if kind == "absorption":
        a = cp.absorption_chiller(p["q_evap_kw"], p["t_gen"], p["t_amb"], p["t_evap"],
                                  eta_ii=p.get("eta_ii", 0.35), cop=p.get("cop"))
        import pandas as pd
        tbl = pd.DataFrame({"kW": {"driving heat": a.q_gen_kw, "cooling": a.q_evap_kw, "heat rejected": a.q_reject_kw}})
        return {"title": "Absorption chiller",
                "metrics": {"COP": f"{a.cop:.3f}", "COP limit": f"{a.cop_max:.3f}",
                            "Second-law efficiency": f"{a.eta_ii:.1%}", "Driving heat": f"{a.q_gen_kw:.1f} kW",
                            "Heat rejected": f"{a.q_reject_kw:.1f} kW"},
                "table": tbl, "figure": plots.plot_absorption_flows(a), "result": a}
    if kind == "rank":
        fluids = [f.strip() for f in p["fluids"] if f.strip()]
        if not fluids:
            raise ValueError("give at least one fluid")
        df = cp.rank_refrigerants(fluids, p["t_evap"], p["t_cond"], p.get("superheat", 5.0), p.get("subcool", 3.0),
                                  p.get("eta", 0.7), p.get("ihx_eff", 0.0))
        ok = df["COP"].dropna()
        if ok.empty:
            raise ValueError("no fluid could run this duty; check the names and temperatures")
        return {"title": "Refrigerant ranking",
                "metrics": {"Best fluid": ok.index[0], "Best COP": f"{ok.iloc[0]:.3f}",
                            "Fluids ranked": f"{len(ok)} of {len(df)}"},
                "table": df, "figure": plots.plot_rank_bars(df), "result": df}
    b = cp.brayton_cycle(fluid, p["p_low"], p["p_high"], p["t_in"], p["t_turbine_in"],
                         regen_eff=p.get("regen_eff", 0.0))
    return {"title": f"{fluid}: gas turbine",
            "metrics": {"Efficiency": f"{b.efficiency:.1%}", "Net work": f"{b.w_net / 1e3:.1f} kJ/kg",
                        "Back-work ratio": f"{b.back_work_ratio:.3f}", "Pressure ratio": f"{b.pressure_ratio:.2f}"},
            "table": b.table(), "figure": plots.plot_brayton_ts(fluid, b), "result": b}


def run_cycle(kind: str, fluid: str = "", duty_kw: float = None, t0: float = None, t_cold: float = None,
              **p) -> dict:
    """_run() plus two optional extras for the cycles that support them.

    duty_kw: scale to a real duty with size_plant (cooling kW for refrigeration, net kW for power
    cycles); result["sizing"] is a dict of numbers.  t0 (and optionally t_cold), in K: add the exergy
    breakdown of a refrigeration cycle as result["exergy"] (a ExergyResult).
    """
    out = _run(kind, fluid, **p)
    res = out["result"]
    if duty_kw is not None:
        if kind in ("engine", "rank", "absorption"):
            raise ValueError("plant sizing is not available for this kind of result")
        out["sizing"] = cp.size_plant(res, duty_kw)
    if t0 is not None:
        if not isinstance(res, cp.CycleResult):
            raise ValueError("the exergy breakdown needs a vapor, transcritical or mixture cycle")
        out["exergy"] = cp.exergy_analysis(res, t0, t_cold)
        out["exergy_figure"] = plots.plot_exergy_bars(out["exergy"])
    return out


def _refrigeration(c, fluid):
    return {"title": f"{fluid}: refrigeration cycle",
            "metrics": {"COP": f"{c.COP:.3f}", "Heating COP": f"{c.cop_heating:.3f}",
                        "Second-law efficiency": f"{c.second_law_efficiency:.1%}",
                        "Pressure ratio": f"{c.pressure_ratio:.2f}",
                        "Discharge": f"{c.t_discharge - 273.15:.1f} C"},
            "table": c.table(), "figure": plots.plot_cycle_dashboard(fluid, c), "result": c}


def _power(r, fluid, title):
    q = r.steam_quality_exit
    return {"title": title,
            "metrics": {"Efficiency": f"{r.efficiency:.1%}", "Net work": f"{r.w_net / 1e3:.1f} kJ/kg",
                        "Back-work ratio": f"{r.back_work_ratio:.3f}",
                        "Exhaust quality": "superheated" if q != q or q < 0 or q > 1 else f"{q:.3f}"},
            "table": r.table(),
            "figure": plots.plot_rankine_ts(fluid, r), "result": r}


def main() -> None:  # pragma: no cover - needs streamlit
    import streamlit as st
    st.set_page_config(page_title="CoolProp Pro", layout="wide")
    st.title("CoolProp Pro")
    kind = st.sidebar.selectbox("Cycle", list(KINDS), format_func=KINDS.get)
    if kind == "compare":
        import matplotlib.pyplot as plt
        fluid_c = st.sidebar.text_input("Fluid (CoolProp name)", "R134a")
        t_e = st.sidebar.number_input("Evaporating temperature (C)", value=-10.0)
        t_c = st.sidebar.number_input("Condensing temperature (C)", value=40.0)
        low = st.sidebar.text_input("Cascade low-temperature fluid (optional)", "")
        try:
            out = compare_view(fluid_c.strip(), t_e, t_c, low.strip())
        except Exception as exc:
            st.error(str(exc))
            return
        st.subheader(out["title"])
        st.pyplot(out["figure"])
        plt.close(out["figure"])
        st.dataframe(out["table"].round(3))
        return
    if kind == "options":
        import matplotlib.pyplot as plt
        text = st.sidebar.text_area("Plants: name:capex:kWh per year[:maintenance per year]",
                                    "standard:60000:88919:1500\nefficient:75000:62243:1800\nbudget:48000:106703:1500")
        price = st.sidebar.number_input("Electricity price per kWh (year 1)", value=0.2, min_value=0.0)
        years = st.sidebar.number_input("Years", value=15, min_value=1, step=1)
        disc = st.sidebar.number_input("Discount rate %", value=5.0, min_value=0.0, max_value=50.0)
        esc = st.sidebar.number_input("Electricity price rise % a year", value=0.0, min_value=0.0, max_value=50.0)
        sims = st.sidebar.number_input("Risk: Monte Carlo trials (0 = off)", value=0, min_value=0, max_value=50000, step=500)
        grid_on = st.sidebar.checkbox("Add carbon (CO2e) footprint", value=False)
        grid = grid_dec = cprice = leak = None
        sens_on = cross_on = False
        refs = ""
        if grid_on:
            grid = st.sidebar.number_input("Grid kg CO2 per kWh", value=0.4, min_value=0.0)
            grid_dec = st.sidebar.number_input("Grid gets cleaner % a year", value=0.0, min_value=0.0, max_value=50.0)
            cprice = st.sidebar.number_input("Carbon price per tonne (0 = ignore)", value=0.0, min_value=0.0)
            leak = st.sidebar.number_input("Default refrigerant leak % a year", value=5.0, min_value=0.0, max_value=100.0)
            refs = st.sidebar.text_area("Refrigerant: name:charge kg:GWP[:leak %]", "standard:10:1430\nefficient:8:675")
            sens_on = st.sidebar.checkbox("Show what moves the cost per tonne avoided", value=False)
            cross_on = st.sidebar.checkbox("Show the carbon price at which the cheapest plant changes", value=False)
        st.sidebar.caption("Take kWh per year from a Seasonal run. Prices and rates are your own estimates; "
                           "the risk run varies price +-30 %, energy and capital +-10 %, rates +-2 points.")
        try:
            out = options_view(text, price, years, disc, esc, int(sims),
                               grid=grid, grid_decline_pct=grid_dec or 0.0, carbon_price=cprice or 0.0,
                               refrigerants_text=refs, leak_pct=5.0 if leak is None else leak,
                               sensitivity=sens_on, crossovers=cross_on)
        except Exception as exc:
            st.error(str(exc))
            return
        st.subheader(out["title"])
        st.pyplot(out["figure"])
        plt.close(out["figure"])
        st.dataframe(out["table"].round(0))
        if not out["investment"].empty:
            st.subheader(f"Against {out['investment'].attrs['baseline']} (the least capital)")
            st.dataframe(out["investment"].round(3))
        if "emissions" in out:
            st.subheader("Carbon footprint over the life (tonnes CO2e)")
            st.pyplot(out["emis_figure"])
            plt.close(out["emis_figure"])
            st.dataframe(out["emissions"].round(1))
            st.subheader(f"Cost of avoiding carbon, against {out['abatement'].attrs['baseline']}")
            st.dataframe(out["abatement"].round(1))
            if out["abatement"].attrs["carbon_price_per_t"] > 0:
                st.caption(f"With carbon priced, the cheapest option is {out['abatement'].attrs['cheapest_with_carbon']}.")
        if "crossovers" in out:
            st.subheader("Carbon price at which the cheapest plant changes")
            if out["crossovers"].empty:
                st.caption(f"{out['crossovers'].attrs['cheapest_at_zero']} is the cheapest at every carbon price.")
            else:
                st.dataframe(out["crossovers"].round(1))
            st.pyplot(out["cross_figure"])
            plt.close(out["cross_figure"])
        for name, fig in out.get("sens_figures", {}).items():
            st.subheader(f"What moves the cost per tonne avoided by {name}")
            st.pyplot(fig)
            plt.close(fig)
        if "simulation" in out:
            st.subheader("Under uncertainty: how often each option is cheapest")
            st.pyplot(out["sim_figure"])
            plt.close(out["sim_figure"])
            st.dataframe(out["simulation"].round(3))
        return
    if kind == "seasonal":
        import matplotlib.pyplot as plt
        fluid_s = st.sidebar.text_input("Fluid (CoolProp name)", "R134a")
        t_e = st.sidebar.number_input("Evaporating temperature (C)", value=-10.0)
        kw = st.sidebar.number_input("Design cooling capacity (kW)", value=50.0, min_value=0.1)
        bins_text = st.sidebar.text_area("Bins: ambientC:hours:load", "10:2500:0.4\n20:3000:0.6\n30:2500:0.9\n38:760:1.0")
        up = st.sidebar.file_uploader("Weather CSV, one row per hour (optional, replaces the bins)", type="csv")
        weather_bins = None
        if up is not None:
            import coolprop_seasonal as seasonal
            try:
                cols = seasonal.csv_columns(up)
                tcol = st.sidebar.selectbox("Temperature column", cols)
                unit = st.sidebar.selectbox("Temperature unit", ["C", "K", "F"])
                lcol = st.sidebar.selectbox("Load column (0-1)", ["(none: every hour at full load)"] + cols)
                hpr = st.sidebar.number_input("Hours per row", value=1.0, min_value=0.01)
                width = st.sidebar.number_input("Bin width (K)", value=2.0, min_value=0.1)
                weather_bins = seasonal.bins_from_csv(up, tcol, None if lcol.startswith("(none") else lcol,
                                                      width, unit, hpr)
            except Exception as exc:
                st.error(f"weather file: {exc}")
                return
        approach = st.sidebar.number_input("Condenser approach (K)", value=8.0, min_value=0.0)
        floor = st.sidebar.number_input("Minimum condensing temperature (C, -100 = none)", value=-100.0)
        cd = st.sidebar.number_input("Cycling degradation Cd", value=0.25, min_value=0.0, max_value=0.99)
        price = st.sidebar.number_input("Electricity price per kWh (0 = off)", value=0.0, min_value=0.0)
        st.sidebar.caption("Several fluids, comma separated, give a ranking. Add charges and a grid factor for TEWI.")
        charges_text = st.sidebar.text_input("Charges in kg (e.g. R134a:12,R32:9)", "")
        grid = st.sidebar.number_input("Grid kg CO2 per kWh (0 = off)", value=0.0, min_value=0.0)
        st.sidebar.caption("Lifetime cost (single fluid, needs an electricity price above).")
        capex = st.sidebar.number_input("Capital cost (0 = off)", value=0.0, min_value=0.0)
        life_years = st.sidebar.number_input("Years", value=15, min_value=1, step=1)
        disc = st.sidebar.number_input("Discount rate %", value=5.0, min_value=0.0, max_value=50.0)
        maint = st.sidebar.number_input("Maintenance per year", value=0.0, min_value=0.0)
        try:
            out = seasonal_view(fluid_s.strip(), t_e, kw, bins_text, approach, None if floor <= -100 else floor,
                                cd, price or None, charges_text.strip(), grid or None, weather_bins)
        except Exception as exc:
            st.error(str(exc))
            return
        st.subheader(out["title"])
        st.pyplot(out["figure"])
        plt.close(out["figure"])
        st.dataframe(out["table"].round(3))
        files = table_downloads(out["table"])
        st.download_button("Download table (CSV)", files["csv"], "seasonal.csv", "text/csv")
        st.download_button("Download table (JSON)", files["json"], "seasonal.json", "application/json")
        if capex > 0 and price and "electric_kwh" in out["table"].attrs:
            try:
                life = lifecycle_view(out["table"], capex, price, life_years, disc, maint)
                st.subheader(life["title"])
                st.write(f"Capital {life['capex']:,.0f}, energy {life['energy_pv']:,.0f}, "
                         f"maintenance {life['maintenance_pv']:,.0f} (present values).")
                fig = lifecycle_tornado_view(out["table"], capex, price, life_years, disc, maint)
                st.pyplot(fig)
                plt.close(fig)
            except ValueError as exc:
                st.error(str(exc))
        return
    if kind in ("engine", "rank", "mixture", "absorption"):
        st.sidebar.caption("This kind needs no single fluid name.")
    default_fluid = {"cascade": "R23", "transcritical": "CO2", "rankine": "Water", "orc": "R245fa", "brayton": "Air"}.get(kind, "R134a")
    fluid = st.sidebar.text_input("Fluid (CoolProp name)", default_fluid)
    n = lambda label, v, **k: st.sidebar.number_input(label, value=float(v), **k)
    p: dict = {}
    if kind in ("vapor", "two_stage", "economizer", "ejector", "transcritical"):
        p["t_evap"] = _kelvin(n("Evaporating temperature (C)", -10.0))
        if kind == "transcritical":
            p["t_gc_out"] = _kelvin(n("Gas-cooler outlet (C)", 35.0))
            if st.sidebar.checkbox("Choose gas-cooler pressure", False):
                p["p_gas_cooler"] = n("Gas-cooler pressure (bar)", 90.0) * 1e5
        else:
            p["t_cond"] = _kelvin(n("Condensing temperature (C)", 40.0))
            p["superheat"] = n("Superheat (K)", 5.0, min_value=0.0)
            p["subcool"] = n("Subcooling (K)", 3.0, min_value=0.0)
        if kind == "vapor":
            p["ihx_eff"] = n("Suction-line HX effectiveness", 0.0, min_value=0.0, max_value=0.99)
        if kind == "two_stage" and st.sidebar.checkbox("Choose intermediate pressure", False):
            p["p_inter"] = n("Intermediate pressure (bar)", 5.0) * 1e5
        if kind == "ejector":
            p["eta_nozzle"] = n("Motive nozzle efficiency", 0.8, min_value=0.1, max_value=1.0)
            p["eta_diffuser"] = n("Diffuser efficiency", 0.75, min_value=0.1, max_value=1.0)
            if st.sidebar.checkbox("Transcritical gas cooler (CO2; condensing temperature becomes the outlet)", False):
                p["transcritical"] = True
                if st.sidebar.checkbox("Choose gas-cooler pressure", False):
                    p["p_gas_cooler"] = n("Gas-cooler pressure (bar)", 90.0) * 1e5
        if kind == "economizer":
            p["dt_sub"] = n("Subcooler approach (K)", 5.0, min_value=0.0)
            if st.sidebar.checkbox("Choose injection pressure", False):
                p["p_inter"] = n("Injection pressure (bar)", 3.0) * 1e5
        p["eta"] = n("Isentropic efficiency", 0.7, min_value=0.1, max_value=1.0)
    elif kind == "cascade":
        p["fluid_high"] = st.sidebar.text_input("High-loop fluid", "R134a").strip()
        p["t_evap"] = _kelvin(n("Evaporating temperature (C)", -60.0))
        p["t_cond"] = _kelvin(n("Condensing temperature (C)", 40.0))
        p["dt_hx"] = n("Cascade HX approach (K)", 5.0, min_value=0.0)
        if st.sidebar.checkbox("Choose cascade temperature", False):
            p["t_inter"] = _kelvin(n("Cascade temperature (C)", -15.0))
        p["superheat"] = n("Superheat (K)", 5.0, min_value=0.0)
        p["subcool"] = n("Subcooling (K)", 3.0, min_value=0.0)
        p["eta"] = n("Isentropic efficiency", 0.7, min_value=0.1, max_value=1.0)
    elif kind == "mixture":
        p["components"] = [c.strip() for c in st.sidebar.text_input("Components (comma separated)", "R32, R134a").split(",") if c.strip()]
        try:
            p["fractions"] = [float(x) for x in st.sidebar.text_input("Mole fractions (comma separated)", "0.3, 0.7").split(",")]
        except ValueError:
            st.error("Fractions must be numbers separated by commas.")
            return
        p["t_evap_dew"] = _kelvin(n("Evaporator dew point (C)", 0.0))
        p["t_cond_dew"] = _kelvin(n("Condenser dew point (C)", 40.0))
        p["superheat"] = n("Superheat (K)", 5.0, min_value=0.0)
        p["subcool"] = n("Subcooling (K)", 3.0, min_value=0.0)
        p["eta"] = n("Isentropic efficiency", 0.7, min_value=0.1, max_value=1.0)
    elif kind == "absorption":
        p["q_evap_kw"] = n("Cooling duty (kW)", 100.0, min_value=0.1)
        p["t_gen"] = _kelvin(n("Generator temperature (C)", 90.0))
        p["t_amb"] = _kelvin(n("Heat-rejection temperature (C)", 30.0))
        p["t_evap"] = _kelvin(n("Evaporator temperature (C)", 7.0))
        p["eta_ii"] = n("Second-law efficiency", 0.35, min_value=0.05, max_value=1.0)
    elif kind in ("rankine", "orc"):
        p["p_boiler"] = n("Boiler pressure (bar)", 80.0 if kind == "rankine" else 15.0) * 1e5
        p["p_cond"] = n("Condenser pressure (bar)", 0.1 if kind == "rankine" else 2.0) * 1e5
        if st.sidebar.checkbox("Superheat the turbine inlet", True):
            p["t_turbine_in"] = _kelvin(n("Turbine inlet (C)", 500.0 if kind == "rankine" else 127.0))
        if kind == "rankine":
            p["variant"] = st.sidebar.selectbox("Variant", ["simple", "reheat", "regen"])
            if p["variant"] != "simple":
                p["p_mid"] = n("Reheat / extraction pressure (bar)", 8.0) * 1e5
        else:
            p["recup_eff"] = n("Recuperator effectiveness", 0.0, min_value=0.0, max_value=0.99)
    elif kind == "engine":
        p["variant"] = st.sidebar.selectbox("Variant", ["otto", "diesel", "dual"])
        p["r"] = n("Compression ratio", 9.0 if p["variant"] == "otto" else 18.0, min_value=2.0)
        p["t1"] = n("Inlet temperature (K)", 300.0)
        p["p1"] = n("Inlet pressure (bar)", 1.01325) * 1e5
        if p["variant"] == "dual":
            p["rp"] = n("Pressure ratio during constant-volume heat", 1.5, min_value=1.0)
            p["rc"] = n("Cutoff ratio", 1.3, min_value=1.0)
        else:
            p["t_max"] = n("Peak temperature (K)", 2000.0)
    elif kind == "rank":
        names = st.sidebar.text_input("Fluids (comma separated)", "R134a, R32, R290, R600a, R1234yf")
        p["fluids"] = names.split(",")
        p["t_evap"] = _kelvin(n("Evaporating temperature (C)", -10.0))
        p["t_cond"] = _kelvin(n("Condensing temperature (C)", 40.0))
        p["superheat"] = n("Superheat (K)", 5.0, min_value=0.0)
        p["subcool"] = n("Subcooling (K)", 3.0, min_value=0.0)
        p["eta"] = n("Isentropic efficiency", 0.7, min_value=0.1, max_value=1.0)
    else:
        p["t_in"] = n("Compressor inlet (K)", 300.0)
        p["t_turbine_in"] = n("Turbine inlet (K)", 1300.0)
        p["p_low"] = n("Low pressure (bar)", 1.01325) * 1e5
        p["p_high"] = p["p_low"] * n("Pressure ratio", 8.0, min_value=1.1)
        p["regen_eff"] = n("Regenerator effectiveness", 0.0, min_value=0.0, max_value=0.99)
    if kind not in ("engine", "rank", "absorption"):
        duty = n("Plant duty, kW (0 = off)", 0.0, min_value=0.0)
        if duty > 0:
            p["duty_kw"] = duty
    if kind in ("vapor", "transcritical", "mixture") and st.sidebar.checkbox("Exergy breakdown", False):
        p["t0"] = _kelvin(n("Ambient temperature (C)", 30.0))
        p["t_cold"] = _kelvin(n("Cooled-space temperature (C)", -5.0))
    try:
        res = run_cycle(kind, fluid.strip(), **p)
    except Exception as exc:
        st.error(str(exc))
        return
    st.subheader(res["title"])
    cols = st.columns(len(res["metrics"]))
    for col, (k, v) in zip(cols, res["metrics"].items()):
        col.metric(k, v)
    st.pyplot(res["figure"])
    import matplotlib.pyplot as plt
    plt.close(res["figure"])          # Streamlit reruns on every click; do not leak figures
    if res["table"] is not None:
        st.dataframe(res["table"])
    files = result_downloads(res)
    dl = st.columns(len(files))
    dl[0].download_button("Download results (JSON)", files["json"], "cycle.json", "application/json")
    if "csv" in files:
        dl[1].download_button("Download state table (CSV)", files["csv"], "cycle_states.csv", "text/csv")
    if res.get("pressure_scan") is not None:
        st.subheader("Pressure scan")
        figp = plots.plot_sweep(res["pressure_scan"])
        st.pyplot(figp)
        plt.close(figp)
    if res.get("sweep") is not None:
        st.subheader("Cascade temperature scan")
        fig2 = plots.plot_cascade_sweep(res["sweep"], res["result"].t_inter)
        st.pyplot(fig2)
        plt.close(fig2)
    if "sizing" in res:
        st.subheader("Plant sizing")
        st.dataframe({k: f"{v:.4g}" for k, v in res["sizing"].items()})
    if "exergy" in res:
        st.subheader("Exergy breakdown")
        st.write(f"Exergetic efficiency {res['exergy'].efficiency:.1%}")
        st.dataframe(res["exergy"].table.round(2))
        st.pyplot(res["exergy_figure"])
        plt.close(res["exergy_figure"])


if __name__ == "__main__":  # pragma: no cover
    main()
