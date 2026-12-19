"""Seasonal performance by the bin method (0.24.0).

A plant rarely runs at its design point. This module runs a vapour-compression cycle once per
ambient-temperature bin, scales it to the load in that bin, and adds up energy over the year to give a
seasonal COP, like an SEER / SEPR style figure.

Model (all assumptions, none measured):
* condensing temperature = ambient + approach, but never below t_cond_min (head-pressure control);
* evaporating temperature is fixed;
* electrical power at full load comes from coolprop_pro.size_plant (isentropic efficiency, motor efficiency);
* part load uses a cycling degradation factor: PLF = 1 - cd * (1 - load), so power = load * P_full / PLF.
  cd = 0 means no cycling loss; 0.25 is the usual default for on/off equipment. Variable-speed plants
  should use a small cd. This is a screening estimate, not a rating-standard calculation.
"""
from typing import Optional, Sequence, Tuple

import math

import numpy as np

import coolprop_pro as cp

Bin = Tuple[float, float, float]  # (ambient K, hours per year, load fraction 0-1)


def bins_from_hourly(temps_k: Sequence[float], loads: Optional[Sequence[float]] = None,
                     width: float = 2.0) -> list:
    """Group hourly ambient temperatures (K) into bins of the given width (K).

    loads is an optional hourly load fraction (0-1); the bin load is the mean over its hours.
    Without loads, every hour is at full load. Returns a list of (t_ambient_K, hours, load) tuples.
    """
    t = np.asarray(temps_k, dtype=float)
    if t.size == 0 or not np.all(np.isfinite(t)):
        raise ValueError("temps_k must be a non-empty list of finite temperatures")
    if width <= 0:
        raise ValueError("width must be positive")
    ld = np.ones_like(t) if loads is None else np.asarray(loads, dtype=float)
    if ld.shape != t.shape:
        raise ValueError("loads must have the same length as temps_k")
    if np.any(ld < 0) or np.any(ld > 1):
        raise ValueError("loads must be between 0 and 1")
    idx = np.floor((t - t.min()) / width).astype(int)
    out = []
    for i in np.unique(idx):
        m = idx == i
        out.append((float(t[m].mean()), float(m.sum()), float(ld[m].mean())))
    return out


def csv_columns(path) -> list:
    """Column names of a CSV file (or open upload), for choosing the temperature and load columns."""
    import pandas as pd

    if hasattr(path, "seek"):
        path.seek(0)
    cols = list(pd.read_csv(path, nrows=0).columns)
    if hasattr(path, "seek"):
        path.seek(0)
    return cols


def bins_from_csv(path, temp_col: str = "temp_C", load_col: Optional[str] = None, width: float = 2.0,
                  unit: str = "C", hours_per_row: float = 1.0) -> list:
    """Read a weather file (one row per time step) and return bins for seasonal_performance.

    temp_col holds the ambient temperature in unit "C", "K" or "F"; load_col (optional) holds a 0-1 load
    fraction per row. Every row counts as hours_per_row hours (1 for hourly data, 0.5 for half-hourly), so
    the bins' hours add up to rows * hours_per_row. Rows with a missing temperature are dropped and
    reported in the error if nothing is left. Bin width is in kelvin.
    """
    import pandas as pd

    if unit not in ("C", "K", "F"):
        raise ValueError("unit must be 'C', 'K' or 'F'")
    if hours_per_row <= 0:
        raise ValueError("hours_per_row must be positive")
    if hasattr(path, "seek"):          # an open file or upload: read from the start, also on a second call
        path.seek(0)
    df = pd.read_csv(path)
    for col in (temp_col, load_col):
        if col is not None and col not in df.columns:
            raise ValueError(f"column {col!r} not found; the file has: {', '.join(map(str, df.columns))}")
    df = df.dropna(subset=[temp_col] + ([load_col] if load_col else []))
    if df.empty:
        raise ValueError("no usable rows (missing temperatures or loads)")
    t = pd.to_numeric(df[temp_col], errors="raise").to_numpy(dtype=float)
    t_k = {"C": t + 273.15, "K": t, "F": (t - 32.0) * 5.0 / 9.0 + 273.15}[unit]
    loads = None if load_col is None else pd.to_numeric(df[load_col], errors="raise").to_numpy(dtype=float)
    return [(tk, h * hours_per_row, ld) for tk, h, ld in bins_from_hourly(t_k, loads, width)]


def seasonal_performance(fluid: str, bins: Sequence[Bin], t_evap: float, design_kw: float,
                         approach: float = 8.0, t_cond_min: Optional[float] = None,
                         cd: float = 0.25, eta_motor: float = 0.92, price_per_kwh: Optional[float] = None,
                         **cycle_kwargs):
    """Seasonal COP and yearly energy for a refrigeration plant.

    bins: (t_ambient_K, hours, load_fraction) tuples. cycle_kwargs go to vapor_compression_cycle
    (superheat, subcool, eta_isentropic, ihx_eff). Returns a DataFrame with one row per bin and a
    'TOTAL' row; df.attrs holds seasonal_cop, cooling_kwh and electric_kwh (and cost if priced).
    """
    import pandas as pd

    if design_kw <= 0:
        raise ValueError("design_kw must be positive")
    if not 0 <= cd < 1:
        raise ValueError("cd must be in [0, 1)")
    if approach < 0:
        raise ValueError("approach must be >= 0")
    if len(bins) == 0:
        raise ValueError("bins must not be empty")
    rows = []
    for t_amb, hours, load in bins:
        if hours < 0 or not 0 <= load <= 1:
            raise ValueError(f"bad bin ({t_amb}, {hours}, {load}): hours >= 0 and 0 <= load <= 1")
        t_cond = t_amb + approach
        if t_cond_min is not None:
            t_cond = max(t_cond, t_cond_min)
        cyc = cp.vapor_compression_cycle(fluid, t_evap, t_cond, **cycle_kwargs)
        full = cp.size_plant(cyc, design_kw, eta_motor=eta_motor)["electrical_kW"]
        if load > 0:
            plf = 1.0 - cd * (1.0 - load)
            p_el = load * full / plf
        else:
            p_el = 0.0
        rows.append({"t_amb_C": t_amb - 273.15, "t_cond_C": t_cond - 273.15, "hours": hours, "load": load,
                     "COP_full_load": cyc.COP, "electrical_kW": p_el,
                     "cooling_kWh": hours * load * design_kw, "electric_kWh": hours * p_el})
    df = pd.DataFrame(rows)
    cool, elec = float(df["cooling_kWh"].sum()), float(df["electric_kWh"].sum())
    seasonal = cool / elec if elec > 0 else float("nan")
    df["share_of_energy"] = df["electric_kWh"] / elec if elec > 0 else np.nan
    total = {c: np.nan for c in df.columns}
    total.update({"hours": float(df["hours"].sum()), "cooling_kWh": cool, "electric_kWh": elec,
                  "share_of_energy": 1.0 if elec > 0 else np.nan})
    df = pd.concat([df, pd.DataFrame([total], index=["TOTAL"])])
    df.attrs.update({"fluid": fluid, "seasonal_cop": seasonal, "cooling_kwh": cool, "electric_kwh": elec})
    if price_per_kwh is not None:
        if price_per_kwh < 0:
            raise ValueError("price_per_kwh must be >= 0")
        df.attrs["cost_per_year"] = elec * price_per_kwh
    return df


def seasonal_report(df) -> str:
    """Plain-text summary of seasonal_performance for the command line."""
    a = df.attrs
    lines = [f"{a.get('fluid', '?')}: seasonal COP {a['seasonal_cop']:.3f}",
             f"  cooling {a['cooling_kwh']:.0f} kWh, electricity {a['electric_kwh']:.0f} kWh per year"]
    if "cost_per_year" in a:
        lines.append(f"  electricity cost {a['cost_per_year']:.0f} per year")
    body = df.drop(index="TOTAL")
    worst = body["share_of_energy"].idxmax()
    lines.append(f"  largest energy share: bin at {body.loc[worst, 't_amb_C']:.1f} C ambient "
                 f"({body.loc[worst, 'share_of_energy']:.0%})")
    return "\n".join(lines)


def seasonal_tewi(df, charge_kg: float, gwp: float, leak_rate_year: float, years: float,
                  grid_kg_co2_per_kwh: float, recovery_eff: float = 0.0):
    """TEWI (coolprop_pro.tewi) using the yearly electricity of a seasonal_performance table.

    Replaces the full-load kWh guess with the bin-method energy. The grid factor has no default,
    as in tewi(), because it depends on where the plant runs.
    """
    return cp.tewi(charge_kg, gwp, leak_rate_year, years, df.attrs["electric_kwh"],
                   grid_kg_co2_per_kwh, recovery_eff)


def compare_fluids_seasonal(fluids: Sequence[str], bins: Sequence[Bin], t_evap: float, design_kw: float,
                            charges: Optional[dict] = None, gwps: Optional[dict] = None,
                            leak_rate_year: float = 0.05, years: float = 15.0,
                            grid_kg_co2_per_kwh: Optional[float] = None, recovery_eff: float = 0.0,
                            **kwargs):
    """Seasonal COP and yearly energy for several refrigerants, optionally with TEWI.

    Rows are fluids, best seasonal COP first; a fluid that fails (for example t_cond above its critical
    temperature) is a NaN row with the reason in 'note'. Give grid_kg_co2_per_kwh and charges
    ({fluid: kg}) to add TEWI columns. gwps ({fluid: value}) overrides the CoolProp GWP; fluids with
    no GWP value get NaN TEWI. kwargs go to seasonal_performance.
    """
    import pandas as pd

    if len(fluids) == 0:
        raise ValueError("fluids must not be empty")
    with_tewi = grid_kg_co2_per_kwh is not None
    if with_tewi and not charges:
        raise ValueError("charges ({fluid: kg}) is needed to compute TEWI")
    rows = []
    for f in fluids:
        row = {"fluid": f, "seasonal_COP": np.nan, "electric_kWh": np.nan, "note": ""}
        if with_tewi:
            row.update({"GWP": np.nan, "TEWI_t_CO2e": np.nan, "direct_share": np.nan})
        try:
            df = seasonal_performance(f, bins, t_evap, design_kw, **kwargs)
            row["seasonal_COP"], row["electric_kWh"] = df.attrs["seasonal_cop"], df.attrs["electric_kwh"]
            if with_tewi:
                if f not in charges:
                    raise KeyError(f"no charge given for {f}")
                gwp = (gwps or {}).get(f, cp.gwp100(f))
                row["GWP"] = gwp
                if np.isfinite(gwp):
                    t = seasonal_tewi(df, charges[f], gwp, leak_rate_year, years, grid_kg_co2_per_kwh,
                                      recovery_eff)
                    row["TEWI_t_CO2e"], row["direct_share"] = t.total_kg_co2e / 1e3, t.direct_share
        except (ValueError, KeyError) as exc:
            row["note"] = f"{type(exc).__name__}: {exc}"[:120]
        rows.append(row)
    out = pd.DataFrame(rows).set_index("fluid").sort_values("seasonal_COP", ascending=False, na_position="last")
    return out


def plot_seasonal(df, ax=None):
    """Bar chart of yearly electricity per ambient bin with the full-load COP on a second axis."""
    import matplotlib.pyplot as plt

    body = df.drop(index="TOTAL")
    if ax is None:
        _, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(body["t_amb_C"], body["electric_kWh"], width=1.5, color="#4fc3f7")
    ax.set_xlabel("ambient bin (C)")
    ax.set_ylabel("electricity (kWh/year)")
    ax2 = ax.twinx()
    ax2.plot(body["t_amb_C"], body["COP_full_load"], "o-", color="#ffb74d")
    ax2.set_ylabel("full-load COP")
    ax.set_title(f"{df.attrs.get('fluid', '')} seasonal COP {df.attrs.get('seasonal_cop', float('nan')):.2f}")
    return ax.figure


def parse_charges(text: str) -> dict:
    """Parse 'R134a:12,R32:9' into {fluid: kg}."""
    out = {}
    for item in text.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            name, kg = item.rsplit(":", 1)
            out[name.strip()] = float(kg)
        except ValueError:
            raise ValueError(f"bad charge {item!r}: use fluid:kg, e.g. R134a:12") from None
    if not out:
        raise ValueError("enter at least one charge")
    return out


def comparison_report(tab) -> str:
    """Plain-text version of compare_fluids_seasonal."""
    has_tewi = "TEWI_t_CO2e" in tab.columns
    lines = []
    for name, r in tab.iterrows():
        if np.isnan(r["seasonal_COP"]):
            lines.append(f"  {name:<10} not feasible ({r['note']})")
            continue
        extra = ""
        if has_tewi and np.isfinite(r["TEWI_t_CO2e"]):
            extra = f", TEWI {r['TEWI_t_CO2e']:.1f} t CO2e ({r['direct_share']:.0%} direct)"
        elif has_tewi:
            extra = f", TEWI n/a ({r['note'] or 'no GWP value'})"
        lines.append(f"  {name:<10} seasonal COP {r['seasonal_COP']:.3f}, {r['electric_kWh']:.0f} kWh/year{extra}")
    return "\n".join(lines)


def lifecycle_cost(capex: float, annual_kwh: float, price_per_kwh: float, years: int,
                   discount_rate: float = 0.0, maintenance_per_year: float = 0.0,
                   price_escalation: float = 0.0) -> dict:
    """Present-value cost of owning a plant: capital now, then energy and maintenance each year.

    Year t = 1..years costs ``annual_kwh * price_per_kwh * (1 + price_escalation) ** (t - 1)`` for energy plus
    ``maintenance_per_year``, discounted by ``(1 + discount_rate) ** t`` (end-of-year payments). Rates are
    fractions (0.05 = 5 %). Currency is whatever you price in. This is an economic screening, not a quote:
    it ignores tax, inflation unless you put it into the rates, refrigerant top-ups and end-of-life value.
    """
    if capex < 0 or annual_kwh < 0 or price_per_kwh < 0 or maintenance_per_year < 0:
        raise ValueError("capex, annual_kwh, price_per_kwh and maintenance_per_year must not be negative")
    if int(years) != years or years < 1:
        raise ValueError("years must be a whole number of at least 1")
    if discount_rate <= -1 or price_escalation <= -1:
        raise ValueError("discount_rate and price_escalation must be above -1 (-100 %)")
    energy_pv = maint_pv = 0.0
    for t in range(1, int(years) + 1):
        df = (1.0 + discount_rate) ** t
        energy_pv += annual_kwh * price_per_kwh * (1.0 + price_escalation) ** (t - 1) / df
        maint_pv += maintenance_per_year / df
    return {"capex": float(capex), "energy_pv": energy_pv, "maintenance_pv": maint_pv,
            "total_pv": capex + energy_pv + maint_pv, "year1_energy_cost": annual_kwh * price_per_kwh}


def payback_years(extra_capex: float, annual_saving: float) -> float:
    """Simple (undiscounted) payback of a dearer, more efficient option: extra capital / yearly saving.
    Returns infinity when the option saves nothing (or costs more to run)."""
    if extra_capex < 0:
        raise ValueError("extra_capex must not be negative; swap the two options instead")
    if annual_saving <= 0:
        return float("inf")
    return extra_capex / annual_saving


def breakeven_price(capex_a: float, kwh_a: float, capex_b: float, kwh_b: float, years: int,
                    discount_rate: float = 0.0, maintenance_a: float = 0.0, maintenance_b: float = 0.0,
                    price_escalation: float = 0.0) -> float:
    """Electricity price per kWh at which options A and B have the same present-value lifetime cost.

    Total cost is linear in the price, so the answer is exact: total = capex + price * S + maintenance * M,
    where S is the discounted, escalated energy of one kWh a year and M the discount sum. Typical use: A is
    the cheaper plant that uses more energy, B the dearer, more efficient one. Above the returned price B wins.
    Returns NaN when both options use the same energy (no crossing); a negative result means no real price
    makes them equal (one option is better at every price).
    """
    if kwh_a < 0 or kwh_b < 0:
        raise ValueError("kwh_a and kwh_b must not be negative")
    base = dict(price_per_kwh=1.0, years=years, discount_rate=discount_rate, price_escalation=price_escalation)
    s_a = lifecycle_cost(0.0, kwh_a, **base)["energy_pv"]     # price 1.0, so this is kwh * S
    s_b = lifecycle_cost(0.0, kwh_b, **base)["energy_pv"]
    m_a = lifecycle_cost(capex_a, 0.0, maintenance_per_year=maintenance_a, **base)["total_pv"]
    m_b = lifecycle_cost(capex_b, 0.0, maintenance_per_year=maintenance_b, **base)["total_pv"]
    if s_a == s_b:
        return float("nan")
    return (m_b - m_a) / (s_a - s_b)


def lifecycle_sensitivity(capex: float, annual_kwh: float, price_per_kwh: float, years: int,
                          discount_rate: float = 0.0, maintenance_per_year: float = 0.0,
                          price_escalation: float = 0.0, swing: float = 0.2, rate_swing: float = 0.02) -> list:
    """One-at-a-time sensitivity of the lifetime cost (for a tornado chart).

    Capital, annual energy, electricity price and maintenance move by +-``swing`` (0.2 = 20 %); the discount
    rate and the price escalation move by +-``rate_swing`` in absolute terms (0.02 = 2 points, floored so they
    stay above -1). Returns a list of dicts ``{"name", "low_input", "high_input", "low_pv", "high_pv",
    "span"}`` sorted with the largest span first. ``low_pv`` belongs to the lower input value.
    """
    if swing < 0 or rate_swing < 0:
        raise ValueError("swing and rate_swing must not be negative")
    base = dict(capex=capex, annual_kwh=annual_kwh, price_per_kwh=price_per_kwh, years=years,
                discount_rate=discount_rate, maintenance_per_year=maintenance_per_year,
                price_escalation=price_escalation)
    rows = []
    for name in ("capex", "annual_kwh", "price_per_kwh", "maintenance_per_year", "discount_rate",
                 "price_escalation"):
        v = base[name]
        if name in ("discount_rate", "price_escalation"):
            lo, hi = max(v - rate_swing, -0.99), v + rate_swing
        else:
            lo, hi = v * (1.0 - swing), v * (1.0 + swing)
        lo_pv = lifecycle_cost(**{**base, name: lo})["total_pv"]
        hi_pv = lifecycle_cost(**{**base, name: hi})["total_pv"]
        rows.append({"name": name, "low_input": lo, "high_input": hi, "low_pv": lo_pv, "high_pv": hi_pv,
                     "span": abs(hi_pv - lo_pv)})
    return sorted(rows, key=lambda r: r["span"], reverse=True)


def lifecycle_report(df, capex: float, price_per_kwh: float, years: int, discount_rate: float = 0.0,
                     maintenance_per_year: float = 0.0, price_escalation: float = 0.0) -> str:
    """Text for the command line: lifetime cost of a single-fluid seasonal table plus its three biggest drivers."""
    if "electric_kwh" not in df.attrs:
        raise ValueError("lifetime cost needs a single-fluid seasonal table")
    kwh = df.attrs["electric_kwh"]
    res = lifecycle_cost(capex, kwh, price_per_kwh, years, discount_rate, maintenance_per_year, price_escalation)
    top = lifecycle_sensitivity(capex, kwh, price_per_kwh, years, discount_rate, maintenance_per_year,
                                price_escalation)[:3]
    lines = [f"Lifetime cost over {int(years)} years (present value): {res['total_pv']:,.0f}",
             f"  capital {res['capex']:,.0f}, energy {res['energy_pv']:,.0f}, maintenance {res['maintenance_pv']:,.0f}",
             "  biggest drivers (+-20 % amounts, +-2 point rates):"]
    lines += [f"    {r['name'].replace('_', ' '):<22} {r['low_pv']:,.0f} to {r['high_pv']:,.0f}" for r in top]
    return "\n".join(lines)


def _saving_pv_terms(annual_saving: float, years: int, discount_rate: float, escalation: float):
    if int(years) != years or years < 1:
        raise ValueError("years must be a whole number of at least 1")
    if discount_rate <= -1 or escalation <= -1:
        raise ValueError("discount_rate and escalation must be above -1 (-100 %)")
    return [annual_saving * (1.0 + escalation) ** (t - 1) / (1.0 + discount_rate) ** t
            for t in range(1, int(years) + 1)]


def discounted_payback_years(extra_capex: float, annual_saving: float, discount_rate: float = 0.0,
                             years: int = 30, saving_escalation: float = 0.0) -> float:
    """Years until the discounted savings of a dearer, more efficient option repay its extra capital.

    Year-t saving is ``annual_saving * (1 + saving_escalation) ** (t - 1)``, discounted by
    ``(1 + discount_rate) ** t`` (end-of-year); the answer is interpolated linearly inside the year in which
    the running total passes ``extra_capex``. Returns 0.0 for no extra capital and infinity if the option has
    not paid back within ``years`` (or saves nothing). Compare ``payback_years``, which ignores discounting.
    """
    if extra_capex < 0:
        raise ValueError("extra_capex must not be negative; swap the two options instead")
    terms = _saving_pv_terms(annual_saving, years, discount_rate, saving_escalation)
    if extra_capex == 0:
        return 0.0
    if annual_saving <= 0:
        return float("inf")
    total = 0.0
    for t, pv in enumerate(terms, 1):
        if total + pv >= extra_capex:
            return (t - 1) + (extra_capex - total) / pv
        total += pv
    return float("inf")


def irr_of_saving(extra_capex: float, annual_saving: float, years: int, saving_escalation: float = 0.0) -> float:
    """Annual rate of return on extra capital: the discount rate at which the savings over ``years`` are worth
    exactly ``extra_capex`` (found by bisection between -99 % and +1000 %). Returns infinity for no extra
    capital and NaN when the option saves nothing. A negative result means the savings never repay the capital.
    """
    if extra_capex < 0:
        raise ValueError("extra_capex must not be negative; swap the two options instead")
    _saving_pv_terms(annual_saving, years, 0.0, saving_escalation)           # validates years and escalation
    if extra_capex == 0:
        return float("inf")
    if annual_saving <= 0:
        return float("nan")
    f = lambda r: sum(_saving_pv_terms(annual_saving, years, r, saving_escalation)) - extra_capex
    lo, hi = -0.99, 10.0
    if f(lo) < 0:
        return float("nan")
    if f(hi) > 0:
        return float("inf")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return 0.5 * (lo + hi)


def compare_lifecycle(options: dict, price_per_kwh: float, years: int, discount_rate: float = 0.0,
                      price_escalation: float = 0.0):
    """Rank several plants by present-value lifetime cost.

    ``options`` maps a name to ``{"capex": ..., "annual_kwh": ..., "maintenance_per_year": ...}`` (maintenance
    optional). Returns a DataFrame sorted cheapest first with capex, energy_pv, maintenance_pv, total_pv,
    ``vs_best`` (extra cost over the cheapest) and ``rank`` (1 = cheapest).
    """
    import pandas as pd
    if not options:
        raise ValueError("give at least one option")
    rows = {}
    for name, o in options.items():
        missing = {"capex", "annual_kwh"} - set(o)
        if missing:
            raise ValueError(f"option {name!r} lacks {sorted(missing)}")
        r = lifecycle_cost(o["capex"], o["annual_kwh"], price_per_kwh, years, discount_rate,
                           o.get("maintenance_per_year", 0.0), price_escalation)
        rows[name] = {k: r[k] for k in ("capex", "energy_pv", "maintenance_pv", "total_pv")}
    df = pd.DataFrame.from_dict(rows, orient="index").sort_values("total_pv", kind="stable")
    df["vs_best"] = df["total_pv"] - df["total_pv"].iloc[0]
    df["rank"] = range(1, len(df) + 1)
    df.index.name = "option"
    return df


def lifecycle_compare_report(df) -> str:
    """Text for a ``compare_lifecycle`` table."""
    lines = ["Lifetime cost, present value (cheapest first):"]
    for name, r in df.iterrows():
        extra = "" if r["rank"] == 1 else f", {r['vs_best']:,.0f} more than the best"
        lines.append(f"  {int(r['rank'])}. {name:<12} {r['total_pv']:,.0f} (capital {r['capex']:,.0f}, "
                     f"energy {r['energy_pv']:,.0f}, maintenance {r['maintenance_pv']:,.0f}){extra}")
    return "\n".join(lines)


def _net_savings(base: dict, opt: dict, price_per_kwh: float, years: int, price_escalation: float) -> list:
    """Year-by-year saving of ``opt`` against ``base``: energy saved (price escalates) plus maintenance saved."""
    e = (base["annual_kwh"] - opt["annual_kwh"]) * price_per_kwh
    m = base.get("maintenance_per_year", 0.0) - opt.get("maintenance_per_year", 0.0)
    return [e * (1.0 + price_escalation) ** (t - 1) + m for t in range(1, int(years) + 1)]


def compare_investments(options: dict, price_per_kwh: float, years: int, discount_rate: float = 0.0,
                        price_escalation: float = 0.0):
    """Is each dearer option worth its extra capital, against the option with the least capital?

    The baseline is the option with the lowest ``capex`` (the first of equals). For every other option the
    DataFrame gives ``extra_capex``, ``year1_saving`` (energy at the year-1 price plus maintenance saved),
    ``total_saving`` (undiscounted, over ``years``), ``npv`` (present value of the savings minus the extra
    capital: positive means the extra capital pays), ``payback_years`` (discounted, interpolated inside the
    year, infinity if never) and ``irr`` (annual rate of return on the extra capital; NaN if it never
    saves). Energy savings escalate with the price, maintenance savings do not. ``df.attrs["baseline"]`` names
    the baseline. Options use the same dict format as ``compare_lifecycle``.
    """
    import pandas as pd
    if not options:
        raise ValueError("give at least one option")
    for name, o in options.items():
        if {"capex", "annual_kwh"} - set(o):
            raise ValueError(f"option {name!r} lacks capex or annual_kwh")
    lifecycle_cost(0.0, 0.0, price_per_kwh, years, discount_rate, 0.0, price_escalation)      # validates the inputs
    base_name = min(options, key=lambda n: options[n]["capex"])
    base = options[base_name]
    rows = {}
    for name, o in options.items():
        if name == base_name:
            continue
        extra = o["capex"] - base["capex"]
        sav = _net_savings(base, o, price_per_kwh, years, price_escalation)
        pv = [x / (1.0 + discount_rate) ** t for t, x in enumerate(sav, 1)]
        rows[name] = {"extra_capex": extra, "year1_saving": sav[0], "total_saving": sum(sav),
                      "npv": sum(pv) - extra,
                      "payback_years": _payback_from_pv(extra, pv),
                      "irr": _irr_from_savings(extra, sav)}
    df = pd.DataFrame.from_dict(rows, orient="index",
                                columns=["extra_capex", "year1_saving", "total_saving", "npv",
                                         "payback_years", "irr"])
    df.index.name = "option"
    df.attrs["baseline"] = base_name
    return df


def _payback_from_pv(extra: float, pv_terms: list) -> float:
    if extra <= 0:
        return 0.0 if sum(pv_terms) >= 0 else float("inf")
    total = 0.0
    for t, pv in enumerate(pv_terms, 1):
        if pv > 0 and total + pv >= extra:
            return (t - 1) + (extra - total) / pv
        total += pv
    return float("inf")


def _irr_from_savings(extra: float, savings: list) -> float:
    if all(x <= 0 for x in savings):
        return float("nan")
    if extra <= 0:
        return float("inf")
    f = lambda r: sum(x / (1.0 + r) ** t for t, x in enumerate(savings, 1)) - extra
    lo, hi = -0.99, 10.0
    if f(lo) < 0:
        return float("nan")
    if f(hi) > 0:
        return float("inf")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return 0.5 * (lo + hi)


def investment_report(df) -> str:
    """Text for a ``compare_investments`` table."""
    if df.empty:
        return "Only one option: nothing to compare."
    lines = [f"Against {df.attrs['baseline']} (the least capital):"]
    for name, r in df.iterrows():
        pay = "never" if math.isinf(r["payback_years"]) else f"{r['payback_years']:.1f} years"
        irr = "n/a" if not math.isfinite(r["irr"]) else f"{100 * r['irr']:.1f} % a year"
        verdict = "pays" if r["npv"] > 0 else "does not pay"
        lines.append(f"  {name:<12} extra capital {r['extra_capex']:,.0f}: payback {pay}, return {irr}, "
                     f"NPV {r['npv']:,.0f} ({verdict})")
    return "\n".join(lines)


def parse_options(items: Sequence[str]) -> dict:
    """``name:capex:kwh_per_year[:maintenance_per_year]`` strings (e.g. from repeated ``--option``) to a dict."""
    out = {}
    for item in items:
        parts = item.split(":")
        if len(parts) not in (3, 4) or not parts[0].strip():
            raise ValueError(f"option {item!r} must look like name:capex:kwh_per_year[:maintenance_per_year]")
        try:
            nums = [float(x) for x in parts[1:]]
        except ValueError:
            raise ValueError(f"option {item!r} has a number that cannot be read") from None
        name = parts[0].strip()
        if name in out:
            raise ValueError(f"option name {name!r} is used twice")
        out[name] = {"capex": nums[0], "annual_kwh": nums[1], "maintenance_per_year": nums[2] if len(nums) > 2 else 0.0}
    return out


def lifecycle_main(argv=None) -> int:
    """coolprop-lifecycle --price 0.2 --years 15 --discount 5 --option standard:60000:88919:1500 --option efficient:75000:62243:1800

    Compares plants by lifetime cost and says whether each dearer one repays its extra capital. Needs no CoolProp:
    take the kWh per year from a seasonal run (coolprop-seasonal prints it, or use --json).
    """
    import argparse
    import json
    ap = argparse.ArgumentParser(prog="coolprop-lifecycle")
    from coolprop_pro import __version__
    ap.add_argument("--version", action="version", version=f"coolprop-pro {__version__}")
    ap.add_argument("--option", action="append", required=True, metavar="NAME:CAPEX:KWH[:MAINT]",
                    help="one plant; repeat for each option")
    ap.add_argument("--price", type=float, required=True, help="electricity price per kWh in year 1")
    ap.add_argument("--years", type=int, default=15)
    ap.add_argument("--discount", type=float, default=0.0, help="discount rate in percent")
    ap.add_argument("--escalation", type=float, default=0.0, help="yearly electricity price rise in percent")
    ap.add_argument("--simulate", type=int, default=0, metavar="N",
                    help="also run N Monte Carlo trials: how often each option is the cheapest")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--price-spread", type=float, default=0.3, help="+- fraction on the electricity price")
    ap.add_argument("--kwh-spread", type=float, default=0.1, help="+- fraction on each option's energy use")
    ap.add_argument("--capex-spread", type=float, default=0.1, help="+- fraction on each option's capital")
    ap.add_argument("--rate-points", type=float, default=2.0, help="+- percentage points on discount rate and escalation")
    ap.add_argument("--grid", type=float, default=None, metavar="KG_PER_KWH",
                    help="grid kg CO2 per kWh: adds the carbon footprint and the cost per tonne avoided")
    ap.add_argument("--grid-decline", type=float, default=0.0, help="yearly fall of the grid factor, percent")
    ap.add_argument("--refrigerant", action="append", default=[], metavar="NAME:CHARGE_KG:GWP[:LEAK_PCT]",
                    help="refrigerant of the option NAME; repeat for each option")
    ap.add_argument("--leak", type=float, default=5.0, help="default leak rate, percent of charge per year")
    ap.add_argument("--embodied", action="append", default=[], metavar="NAME:TONNES",
                    help="tonnes CO2e of making the option NAME; repeat for each option")
    ap.add_argument("--carbon-price", type=float, default=0.0, help="price per tonne CO2e (0 = ignore)")
    ap.add_argument("--sensitivity", action="store_true",
                    help="with --grid: which inputs move each option's cost per tonne avoided most")
    ap.add_argument("--carbon-crossovers", action="store_true",
                    help="with --grid: the carbon prices at which the cheapest plant changes")
    ap.add_argument("--carbon-spread", type=float, default=0.5,
                    help="+- fraction on the carbon price in the --simulate run (needs --grid and --carbon-price)")
    ap.add_argument("--json", action="store_true", help="print the tables as JSON")
    a = ap.parse_args(argv)
    try:
        opts = parse_options(a.option)
        if a.grid is None and (a.refrigerant or a.embodied or a.carbon_price or a.grid_decline or a.sensitivity
                                  or a.carbon_crossovers):
            raise ValueError("--refrigerant, --embodied, --grid-decline, --carbon-price, --sensitivity and "
                             "--carbon-crossovers need --grid")
        carbon = None
        sens = {}
        cross = None
        if a.grid is not None:
            for name, ref in parse_refrigerants(a.refrigerant).items():
                if name not in opts:
                    raise ValueError(f"--refrigerant names {name!r}, which is not an --option")
                opts[name].update(ref)
            for item in a.embodied:
                name, _, val = item.partition(":")
                if name.strip() not in opts:
                    raise ValueError(f"--embodied names {name.strip()!r}, which is not an --option")
                try:
                    opts[name.strip()]["embodied_t"] = float(val)
                except ValueError:
                    raise ValueError(f"--embodied {item!r} must look like name:tonnes") from None
        kw = dict(price_per_kwh=a.price, years=a.years, discount_rate=a.discount / 100.0,
                  price_escalation=a.escalation / 100.0)
        cmp_df = compare_lifecycle(opts, **kw)
        inv = compare_investments(opts, **kw)
        sim = None
        if a.simulate:
            extra = {}
            if a.grid is not None and a.carbon_price > 0:
                extra = dict(grid_kg_co2_per_kwh=a.grid, grid_decline=a.grid_decline / 100.0,
                             carbon_price_per_t=a.carbon_price, carbon_spread=a.carbon_spread,
                             leak_rate_year=a.leak / 100.0)
            sim = simulate_lifecycle(opts, price_spread=a.price_spread, kwh_spread=a.kwh_spread,
                                     capex_spread=a.capex_spread, rate_points=a.rate_points / 100.0,
                                     n=a.simulate, seed=a.seed, **extra, **kw)
        if a.grid is not None:
            emis = option_emissions(opts, a.grid, a.years, a.grid_decline / 100.0, a.leak / 100.0)
            carbon = (emis, abatement_cost(opts, a.price, a.years, a.grid, a.discount / 100.0,
                                           a.escalation / 100.0, a.grid_decline / 100.0, a.carbon_price,
                                           a.leak / 100.0))
            if a.carbon_crossovers:
                cross = carbon_crossovers(opts, a.price, a.years, a.grid, a.discount / 100.0,
                                          a.escalation / 100.0, a.grid_decline / 100.0, a.leak / 100.0)
            if a.sensitivity:
                base_name = min(opts, key=lambda k: opts[k]["capex"])
                sens = {n: abatement_sensitivity(opts, n, a.price, a.years, a.grid, a.discount / 100.0,
                                                 a.escalation / 100.0, a.grid_decline / 100.0, a.leak / 100.0)
                        for n in opts if n != base_name}
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    if a.json:
        print(json.dumps({"lifecycle": json.loads(table_to_json(cmp_df)),
                          "investment": json.loads(table_to_json(inv)), "baseline": inv.attrs["baseline"],
                          **({"simulation": json.loads(table_to_json(sim))} if sim is not None else {}),
                          **({"emissions": json.loads(table_to_json(carbon[0])),
                              "abatement": json.loads(table_to_json(carbon[1]))} if carbon else {}),
                          **({"carbon_crossovers": json.loads(table_to_json(cross)),
                              "cheapest_at_zero_carbon": cross.attrs["cheapest_at_zero"],
                              "cheapest_at_high_carbon": cross.attrs["cheapest_at_high"]} if cross is not None else {}),
                          **({"abatement_sensitivity": {n: [{k: (None if isinstance(v, float) and not math.isfinite(v) else v)
                                                              for k, v in r.items()} for r in rows]
                                                        for n, rows in sens.items()}} if sens else {})}, indent=2))
    else:
        print(lifecycle_compare_report(cmp_df))
        print(investment_report(inv))
        if sim is not None:
            print(simulation_report(sim))
        if carbon:
            print(emissions_report(carbon[0]))
            print(abatement_report(carbon[1]))
        if cross is not None:
            print(carbon_crossovers_report(cross))
        for n, rows in sens.items():
            print(abatement_sensitivity_report(rows, n))
    return 0


def lifecycle_samples(options: dict, price_per_kwh: float, years: int, discount_rate: float = 0.0,
                      price_escalation: float = 0.0, price_spread: float = 0.3, kwh_spread: float = 0.1,
                      capex_spread: float = 0.1, rate_points: float = 0.02, n: int = 5000, seed: int = 0,
                      grid_kg_co2_per_kwh: Optional[float] = None, grid_decline: float = 0.0,
                      carbon_price_per_t: float = 0.0, carbon_spread: float = 0.5,
                      leak_rate_year: float = 0.05, recovery_eff: float = 0.0) -> dict:
    """Monte Carlo draws of the present-value lifetime cost of each option: ``{name: array of n totals}``.

    Each trial draws one electricity price, one discount rate and one price escalation shared by all options
    (they are market conditions), and a capital and an annual-energy figure for each option on its own
    (quotes and energy use are uncertain separately). Amounts are the nominal value times a triangular factor
    from ``1 - spread`` through 1 to ``1 + spread`` (the spreads are fractions: 0.3 = +-30 %); the two rates
    move by a triangular amount of +-``rate_points`` (0.02 = 2 points). Maintenance is not varied. The
    spreads are your assumptions, not data. ``seed`` makes a run repeat exactly.

    With ``grid_kg_co2_per_kwh`` and a ``carbon_price_per_t`` above zero (0.47.0) every total also carries a carbon
    cost: one carbon price per trial shared by all options (triangular, +-``carbon_spread``, 0.5 = +-50 %) times the
    option's footprint in that trial (its drawn energy use through the grid factor, plus refrigerant and embodied
    tonnes as in ``option_emissions``). Carbon is not discounted, as in ``abatement_cost``. The extra draws come
    after all the others, so a run without carbon gives exactly the numbers it gave before.
    """
    import numpy as np
    if n < 1 or int(n) != n:
        raise ValueError("n must be a whole number of at least 1")
    if not options:
        raise ValueError("give at least one option")
    for name, o in options.items():
        if {"capex", "annual_kwh"} - set(o):
            raise ValueError(f"option {name!r} lacks capex or annual_kwh")
    for label, v in (("price_spread", price_spread), ("kwh_spread", kwh_spread), ("capex_spread", capex_spread)):
        if not 0 <= v < 1:
            raise ValueError(f"{label} must be from 0 up to (not including) 1")
    if rate_points < 0:
        raise ValueError("rate_points must not be negative")
    lifecycle_cost(0.0, 0.0, price_per_kwh, years, discount_rate, 0.0, price_escalation)      # validates the inputs
    rng = np.random.default_rng(seed)
    n = int(n)

    def tri(spread, size, additive=False):
        if spread == 0:
            return np.full(size, 0.0 if additive else 1.0)
        return rng.triangular(-spread if additive else 1 - spread, 0.0 if additive else 1.0,
                              spread if additive else 1 + spread, size)
    price = price_per_kwh * tri(price_spread, n)
    rate = np.maximum(discount_rate + tri(rate_points, n, additive=True), -0.99)
    esc = np.maximum(price_escalation + tri(rate_points, n, additive=True), -0.99)
    t = np.arange(1, int(years) + 1)
    disc = (1.0 + rate)[:, None] ** t[None, :]
    energy_factor = (((1.0 + esc)[:, None] ** (t[None, :] - 1)) / disc).sum(axis=1)      # PV of 1 kWh a year, at price 1
    maint_factor = (1.0 / disc).sum(axis=1)
    out = {}
    kwh_draws = {}
    for name, o in options.items():                                                      # fixed order keeps seeds stable
        capex = o["capex"] * tri(capex_spread, n)
        kwh = o["annual_kwh"] * tri(kwh_spread, n)
        kwh_draws[name] = kwh
        out[name] = capex + kwh * price * energy_factor + o.get("maintenance_per_year", 0.0) * maint_factor
    if grid_kg_co2_per_kwh is not None and carbon_price_per_t > 0:
        if not 0 <= carbon_spread < 1:
            raise ValueError("carbon_spread must be from 0 up to (not including) 1")
        fixed = option_emissions({k: dict(o, annual_kwh=0.0) for k, o in options.items()}, grid_kg_co2_per_kwh,
                                 int(years), grid_decline, leak_rate_year, recovery_eff)["total_t"]
        grid_sum = sum(grid_kg_co2_per_kwh * (1.0 - grid_decline) ** (t - 1) for t in range(1, int(years) + 1))
        carbon = carbon_price_per_t * tri(carbon_spread, n)
        for name in options:
            out[name] = out[name] + carbon * (kwh_draws[name] * grid_sum / 1000.0 + fixed[name])
    elif carbon_price_per_t < 0:
        raise ValueError("carbon_price_per_t must not be negative")
    return out


def simulate_lifecycle(options: dict, price_per_kwh: float, years: int, discount_rate: float = 0.0,
                       price_escalation: float = 0.0, **kw):
    """Summary of ``lifecycle_samples``: per option the mean and the 10th, 50th and 90th percentile of the
    lifetime cost, and ``prob_best`` (the share of trials in which it was the cheapest; ties go to the first).
    ``df.attrs`` holds ``n`` and ``seed``. Takes the same keyword arguments as ``lifecycle_samples``."""
    import numpy as np
    import pandas as pd
    samples = lifecycle_samples(options, price_per_kwh, years, discount_rate, price_escalation, **kw)
    names = list(samples)
    stack = np.vstack([samples[k] for k in names])
    best = np.bincount(stack.argmin(axis=0), minlength=len(names)) / stack.shape[1]
    df = pd.DataFrame({"mean": stack.mean(axis=1), "p10": np.percentile(stack, 10, axis=1),
                       "p50": np.percentile(stack, 50, axis=1), "p90": np.percentile(stack, 90, axis=1),
                       "prob_best": best}, index=pd.Index(names, name="option"))
    df.attrs["n"] = stack.shape[1]
    df.attrs["seed"] = kw.get("seed", 0)
    return df


def simulation_report(df) -> str:
    """Text for a ``simulate_lifecycle`` table, most likely winner first."""
    lines = [f"Lifetime cost under uncertainty ({df.attrs.get('n', '?')} trials, seed {df.attrs.get('seed', '?')}):"]
    for name, r in df.sort_values("prob_best", ascending=False, kind="stable").iterrows():
        lines.append(f"  {name:<12} cheapest in {100 * r['prob_best']:.0f} % of trials; "
                     f"typical {r['p50']:,.0f}, 10 to 90 % range {r['p10']:,.0f} to {r['p90']:,.0f}")
    return "\n".join(lines)


def parse_refrigerants(items: Sequence[str]) -> dict:
    """``name:charge_kg:gwp[:leak_rate_percent]`` strings (e.g. from repeated ``--refrigerant``) to a dict of
    ``{name: {"charge_kg": ..., "gwp": ..., "leak_rate_year": ...}}`` (leak rate is stored as a fraction;
    left out, it is not set and ``option_emissions`` uses its own default)."""
    out = {}
    for item in items:
        parts = item.split(":")
        if len(parts) not in (3, 4) or not parts[0].strip():
            raise ValueError(f"refrigerant {item!r} must look like name:charge_kg:gwp[:leak_percent_per_year]")
        try:
            nums = [float(x) for x in parts[1:]]
        except ValueError:
            raise ValueError(f"refrigerant {item!r} has a number that cannot be read") from None
        name = parts[0].strip()
        if name in out:
            raise ValueError(f"refrigerant for {name!r} is given twice")
        if nums[0] < 0 or nums[1] < 0 or (len(nums) > 2 and not 0 <= nums[2] <= 100):
            raise ValueError(f"refrigerant {item!r}: charge and GWP must not be negative, leak rate 0 to 100 %")
        entry = {"charge_kg": nums[0], "gwp": nums[1]}
        if len(nums) > 2:
            entry["leak_rate_year"] = nums[2] / 100.0
        out[name] = entry
    return out


def option_emissions(options: dict, grid_kg_co2_per_kwh: float, years: int, grid_decline: float = 0.0,
                     leak_rate_year: float = 0.05, recovery_eff: float = 0.0):
    """Lifetime carbon footprint of each plant option, in tonnes CO2e (all gases at their GWP).

    ``options`` is the dict used by ``compare_lifecycle``; an option may also carry ``charge_kg``, ``gwp`` and
    ``leak_rate_year`` (a fraction) for its refrigerant, and ``embodied_t`` (tonnes CO2e of making and installing
    the plant). Electricity: ``annual_kwh * grid`` each year, with the grid factor falling by ``grid_decline``
    a year (0.03 = 3 % cleaner every year; year 1 uses the factor as given). Refrigerant: leakage every year plus
    the unrecovered charge at end of life, the same terms as ``coolprop_pro.tewi``. Options without a charge
    count no refrigerant. Returns a DataFrame sorted lowest first with ``electricity_t``, ``refrigerant_t``,
    ``embodied_t``, ``total_t``, ``vs_best_t`` and ``rank``. A screening, not an audit: the grid factor and the
    GWP values are yours to choose and to defend.
    """
    import pandas as pd
    if not options:
        raise ValueError("give at least one option")
    if grid_kg_co2_per_kwh < 0:
        raise ValueError("grid_kg_co2_per_kwh must not be negative")
    if int(years) != years or years < 1:
        raise ValueError("years must be a whole number of at least 1")
    if not 0 <= grid_decline < 1:
        raise ValueError("grid_decline must be from 0 up to (not including) 1")
    if not 0 <= leak_rate_year <= 1 or not 0 <= recovery_eff <= 1:
        raise ValueError("leak_rate_year and recovery_eff must be between 0 and 1")
    years = int(years)
    grid_sum = sum(grid_kg_co2_per_kwh * (1.0 - grid_decline) ** (t - 1) for t in range(1, years + 1))
    rows = {}
    for name, o in options.items():
        if "annual_kwh" not in o:
            raise ValueError(f"option {name!r} lacks annual_kwh")
        charge, gwp = o.get("charge_kg", 0.0), o.get("gwp", 0.0)
        leak = o.get("leak_rate_year", leak_rate_year)
        if o["annual_kwh"] < 0 or charge < 0 or gwp < 0 or o.get("embodied_t", 0.0) < 0:
            raise ValueError(f"option {name!r} has a negative amount")
        if not 0 <= leak <= 1:
            raise ValueError(f"option {name!r}: leak_rate_year must be between 0 and 1")
        refrigerant_kg = gwp * charge * (leak * years + (1.0 - recovery_eff))
        rows[name] = {"electricity_t": o["annual_kwh"] * grid_sum / 1000.0,
                      "refrigerant_t": refrigerant_kg / 1000.0, "embodied_t": float(o.get("embodied_t", 0.0))}
    df = pd.DataFrame.from_dict(rows, orient="index")
    df["total_t"] = df.sum(axis=1)
    df = df.sort_values("total_t", kind="stable")
    df["vs_best_t"] = df["total_t"] - df["total_t"].iloc[0]
    df["rank"] = range(1, len(df) + 1)
    df.index.name = "option"
    return df


def emissions_report(df) -> str:
    """Text for an ``option_emissions`` table."""
    lines = ["Lifetime carbon footprint, tonnes CO2e (lowest first):"]
    for name, r in df.iterrows():
        extra = "" if r["rank"] == 1 else f", {r['vs_best_t']:,.1f} t more than the best"
        lines.append(f"  {int(r['rank'])}. {name:<12} {r['total_t']:,.1f} t (electricity {r['electricity_t']:,.1f}, "
                     f"refrigerant {r['refrigerant_t']:,.1f}, embodied {r['embodied_t']:,.1f}){extra}")
    return "\n".join(lines)


def abatement_cost(options: dict, price_per_kwh: float, years: int, grid_kg_co2_per_kwh: float,
                   discount_rate: float = 0.0, price_escalation: float = 0.0, grid_decline: float = 0.0,
                   carbon_price_per_t: float = 0.0, leak_rate_year: float = 0.05, recovery_eff: float = 0.0):
    """What each tonne of CO2e avoided costs, against the option with the least capital.

    ``extra_cost`` is the present-value lifetime cost of the option minus the baseline's (negative: it is
    also cheaper). ``avoided_t`` is the baseline's footprint minus the option's (negative: it emits more).
    ``cost_per_t`` is ``extra_cost / avoided_t`` when the option avoids carbon and costs more; it is 0.0 when
    it avoids carbon and also costs less ("win-win": the sign of ``extra_cost`` says by how much), and NaN
    when it avoids nothing. ``carbon_price_per_t`` (money per tonne, 0 = off) is added to every option's cost
    as ``carbon_cost`` and ``total_with_carbon``; ``cheapest_with_carbon`` in ``df.attrs`` names the winner
    once carbon is priced. ``df.attrs["baseline"]`` is the reference option. Inputs as in
    ``compare_lifecycle`` and ``option_emissions``.
    """
    import pandas as pd
    if carbon_price_per_t < 0:
        raise ValueError("carbon_price_per_t must not be negative")
    cost = compare_lifecycle(options, price_per_kwh, years, discount_rate, price_escalation)
    em = option_emissions(options, grid_kg_co2_per_kwh, years, grid_decline, leak_rate_year, recovery_eff)
    base = min(options, key=lambda k: options[k]["capex"])
    rows = {}
    for name in options:
        extra = cost.loc[name, "total_pv"] - cost.loc[base, "total_pv"]
        avoided = em.loc[base, "total_t"] - em.loc[name, "total_t"]
        if name == base:
            per_t = float("nan")
        elif avoided > 1e-12:
            per_t = max(extra, 0.0) / avoided
        else:
            per_t = float("nan")
        carbon_cost = carbon_price_per_t * em.loc[name, "total_t"]
        rows[name] = {"total_t": em.loc[name, "total_t"], "total_pv": cost.loc[name, "total_pv"],
                      "extra_cost": extra, "avoided_t": avoided, "cost_per_t": per_t,
                      "carbon_cost": carbon_cost, "total_with_carbon": cost.loc[name, "total_pv"] + carbon_cost}
    df = pd.DataFrame.from_dict(rows, orient="index")
    df.index.name = "option"
    df.attrs["baseline"] = base
    df.attrs["carbon_price_per_t"] = float(carbon_price_per_t)
    df.attrs["cheapest_with_carbon"] = str(df["total_with_carbon"].idxmin())
    return df


def carbon_crossovers(options: dict, price_per_kwh: float, years: int, grid_kg_co2_per_kwh: float,
                      discount_rate: float = 0.0, price_escalation: float = 0.0, grid_decline: float = 0.0,
                      leak_rate_year: float = 0.05, recovery_eff: float = 0.0):
    """Carbon prices at which the cheapest plant changes (0.50.0).

    Each option's cost with carbon is a straight line in the carbon price: ``total_pv + price * total_t``.
    The cheapest option is the lowest line, so the switch points are exact (no sweep needed). The table has one
    row per switch, in rising price order: ``price_per_t``, ``from_option`` (cheapest below that price) and
    ``to_option`` (cheapest above it). No rows means one option is cheapest at every carbon price.
    ``df.attrs["cheapest_at_zero"]`` is the winner with carbon unpriced and ``df.attrs["cheapest_at_high"]``
    the winner at a very high carbon price (the lowest footprint). Inputs as in ``abatement_cost``.
    """
    import pandas as pd
    cost = compare_lifecycle(options, price_per_kwh, years, discount_rate, price_escalation)
    em = option_emissions(options, grid_kg_co2_per_kwh, years, grid_decline, leak_rate_year, recovery_eff)
    pv = {n: float(cost.loc[n, "total_pv"]) for n in options}
    tt = {n: float(em.loc[n, "total_t"]) for n in options}
    cur = min(options, key=lambda n: (pv[n], tt[n]))
    first = cur
    price = 0.0
    rows = []
    while True:
        best = None
        for n in options:
            if n == cur or tt[n] >= tt[cur] - 1e-12:
                continue                                    # a line that is not flatter never overtakes
            p = max((pv[n] - pv[cur]) / (tt[cur] - tt[n]), price)
            if best is None or (p, tt[n]) < (best[0], tt[best[1]]):
                best = (p, n)
        if best is None:
            break
        price, nxt = best
        rows.append({"price_per_t": price, "from_option": cur, "to_option": nxt})
        cur = nxt
    df = pd.DataFrame(rows, columns=["price_per_t", "from_option", "to_option"])
    df.attrs["cheapest_at_zero"] = first
    df.attrs["cheapest_at_high"] = cur
    return df


def carbon_crossovers_report(df) -> str:
    """Text for a ``carbon_crossovers`` table."""
    first = df.attrs.get("cheapest_at_zero", "?")
    if len(df) == 0:
        return (f"Carbon price: {first} is the cheapest plant at every carbon price "
                f"(it also has the smallest footprint, or no cleaner option is cheap enough to overtake it).")
    lines = [f"Carbon price at which the cheapest plant changes (cheapest with carbon unpriced: {first}):"]
    for _, r in df.iterrows():
        lines.append(f"  above {r['price_per_t']:,.0f} per tonne: {r['to_option']} beats {r['from_option']}")
    return "\n".join(lines)


def abatement_report(df) -> str:
    """Text for an ``abatement_cost`` table."""
    base = df.attrs.get("baseline", "?")
    lines = [f"Carbon abatement against {base} (the option with the least capital):"]
    for name, r in df.iterrows():
        if name == base:
            continue
        if r["avoided_t"] <= 1e-12:
            lines.append(f"  {name:<12} avoids no carbon ({-r['avoided_t']:,.1f} t more than {base})")
        elif r["extra_cost"] <= 0:
            lines.append(f"  {name:<12} avoids {r['avoided_t']:,.1f} t and costs {-r['extra_cost']:,.0f} less: pays for itself")
        else:
            lines.append(f"  {name:<12} avoids {r['avoided_t']:,.1f} t for {r['extra_cost']:,.0f} extra: "
                         f"{r['cost_per_t']:,.0f} per tonne")
    cp_ = df.attrs.get("carbon_price_per_t", 0.0)
    if cp_ > 0:
        lines.append(f"With carbon at {cp_:,.0f} per tonne the cheapest option is {df.attrs['cheapest_with_carbon']}.")
    return "\n".join(lines)


def abatement_sensitivity(options: dict, option: str, price_per_kwh: float, years: int,
                          grid_kg_co2_per_kwh: float, discount_rate: float = 0.0, price_escalation: float = 0.0,
                          grid_decline: float = 0.0, leak_rate_year: float = 0.05, recovery_eff: float = 0.0,
                          swing: float = 0.2, rate_swing: float = 0.02) -> list:
    """One-at-a-time sensitivity of the cost per tonne avoided by ``option`` against the option with the least
    capital (for a tornado chart). The measure is *signed*: ``extra lifetime cost / tonnes avoided``, so a
    negative value means the option saves money as well as carbon (``abatement_cost`` shows that as 0).

    Moved by +-``swing`` (0.2 = 20 %): electricity price, grid factor, the option's capital and energy use,
    the baseline's capital and energy use, refrigerant GWP (both plants) and leak rate. Moved by +-``rate_swing``
    in absolute terms (0.02 = 2 points; floored at 0 for the grid decline, and the others stay above -1):
    discount rate, price escalation and grid decline. Returns a list of dicts ``{"name", "low_input",
    "high_input", "low_value", "high_value", "span", "avoids_nothing"}`` sorted with the largest span first.
    ``low_value`` belongs to the lower input value. When a swing leaves the option avoiding no carbon its value is
    NaN and ``avoids_nothing`` is True; ``span`` is then 0.0 and the row sorts first. ``low_input`` and
    ``high_input`` are the actual values for the electricity price, grid factor and the three rates, and
    multipliers (0.8 and 1.2) for capital, energy use and GWP; the leak rate is a fraction of the charge a year.
    """
    import copy
    if option not in options:
        raise ValueError(f"unknown option {option!r}")
    if swing < 0 or rate_swing < 0:
        raise ValueError("swing and rate_swing must not be negative")
    base_name = min(options, key=lambda k: options[k]["capex"])
    if option == base_name:
        raise ValueError(f"{option!r} is the baseline (the option with the least capital); pick another")
    base = dict(price=price_per_kwh, grid=grid_kg_co2_per_kwh, discount=discount_rate, esc=price_escalation,
                decline=grid_decline, leak=leak_rate_year, gwp=1.0, opt_capex=1.0, opt_kwh=1.0, base_capex=1.0,
                base_kwh=1.0)

    def metric(v):
        o = copy.deepcopy(options)
        o[option]["capex"] *= v["opt_capex"]
        o[option]["annual_kwh"] *= v["opt_kwh"]
        o[base_name]["capex"] *= v["base_capex"]
        o[base_name]["annual_kwh"] *= v["base_kwh"]
        for k in o:
            if "gwp" in o[k]:
                o[k]["gwp"] *= v["gwp"]
            if "leak_rate_year" in o[k]:
                o[k]["leak_rate_year"] = min(o[k]["leak_rate_year"] * v["leak"] / leak_rate_year, 1.0) if leak_rate_year else o[k]["leak_rate_year"]
        leak = min(v["leak"], 1.0)
        pv = {k: lifecycle_cost(o[k]["capex"], o[k]["annual_kwh"], v["price"], years, v["discount"],
                                o[k].get("maintenance_per_year", 0.0), v["esc"])["total_pv"] for k in (option, base_name)}
        em = option_emissions({k: o[k] for k in (option, base_name)}, v["grid"], years, v["decline"], leak, recovery_eff)
        avoided = em.loc[base_name, "total_t"] - em.loc[option, "total_t"]
        if avoided <= 1e-12:
            return float("nan")
        return (pv[option] - pv[base_name]) / avoided

    names = (("electricity price", "price", "mul"), ("grid factor", "grid", "mul"),
             ("grid decline", "decline", "rate0"), ("discount rate", "discount", "rate"),
             ("price escalation", "esc", "rate"), (f"{option} capital", "opt_capex", "mul1"),
             (f"{option} energy use", "opt_kwh", "mul1"), (f"{base_name} capital", "base_capex", "mul1"),
             (f"{base_name} energy use", "base_kwh", "mul1"), ("refrigerant GWP", "gwp", "mul1"),
             ("leak rate", "leak", "mul"))
    rows = []
    for label, key, how in names:
        v0 = base[key]
        if how in ("rate", "rate0"):
            lo, hi = max(v0 - rate_swing, 0.0 if how == "rate0" else -0.99), v0 + rate_swing
            if how == "rate0":
                hi = min(hi, 0.99)
        else:
            lo, hi = v0 * (1.0 - swing), v0 * (1.0 + swing)
        lo_v, hi_v = metric({**base, key: lo}), metric({**base, key: hi})
        finite = [x for x in (lo_v, hi_v) if math.isfinite(x)]
        rows.append({"name": label, "low_input": lo, "high_input": hi, "low_value": lo_v, "high_value": hi_v,
                     "span": abs(hi_v - lo_v) if len(finite) == 2 else 0.0,
                     "avoids_nothing": len(finite) < 2})
    return sorted(rows, key=lambda r: (r["avoids_nothing"], r["span"]), reverse=True)


def abatement_sensitivity_report(rows, option: str = "", unit: str = "per tonne") -> str:
    """Text for ``abatement_sensitivity``: the inputs that move the cost per tonne avoided most, largest first."""
    lines = [f"What moves the cost per tonne avoided{(' by ' + option) if option else ''} (largest swing first):"]
    for r in rows:
        if r["avoids_nothing"]:
            lines.append(f"  {r['name']:<24} at one end the option avoids no carbon")
        else:
            lines.append(f"  {r['name']:<24} {r['low_value']:,.0f} to {r['high_value']:,.0f} {unit} "
                         f"(swing {r['span']:,.0f})")
    return "\n".join(lines)


def table_to_json(df, indent: int = 2) -> str:
    """JSON text for a seasonal or comparison table: {"summary": df.attrs, "rows": [...]}.
    NaN and infinity become null, so the output is valid JSON."""
    import json
    import math

    def clean(v):
        try:
            v = float(v) if not isinstance(v, (str, bool)) else v
        except (TypeError, ValueError):
            return str(v)
        return None if isinstance(v, float) and not math.isfinite(v) else v
    rows = json.loads(df.reset_index().to_json(orient="records"))
    return json.dumps({"summary": {k: clean(v) for k, v in df.attrs.items()}, "rows": rows}, indent=indent)


def main(argv=None) -> int:
    """python coolprop_seasonal.py R134a --te -10 --kw 50 --bins 20:2000:0.6,30:3000:0.9,38:800:1.0

    Several fluids give a ranking; add --grid and --charges for TEWI:
    python coolprop_seasonal.py R134a R32 --te -10 --kw 50 --bins ... --grid 0.35 --charges R134a:12,R32:9
    """
    import argparse
    ap = argparse.ArgumentParser(prog="coolprop_seasonal")
    from coolprop_pro import __version__
    ap.add_argument("--version", action="version", version=f"coolprop-pro {__version__}")
    ap.add_argument("fluids", nargs="+", help="one fluid, or several to rank them")
    ap.add_argument("--te", type=float, required=True, help="evaporating temperature, deg C")
    ap.add_argument("--kw", type=float, required=True, help="design cooling capacity, kW")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--bins", help="comma list of ambientC:hours:load")
    src.add_argument("--weather", help="CSV file with one row per hour (see --temp-col, --load-col)")
    ap.add_argument("--temp-col", default="temp_C", help="temperature column of the weather file")
    ap.add_argument("--temp-unit", default="C", choices=["C", "K", "F"])
    ap.add_argument("--load-col", default=None, help="optional 0-1 load column of the weather file")
    ap.add_argument("--width", type=float, default=2.0, help="bin width in K for --weather")
    ap.add_argument("--hours-per-row", type=float, default=1.0)
    ap.add_argument("--approach", type=float, default=8.0)
    ap.add_argument("--tcmin", type=float, default=None, help="minimum condensing temperature, deg C")
    ap.add_argument("--cd", type=float, default=0.25)
    ap.add_argument("--eta", type=float, default=0.7)
    ap.add_argument("--price", type=float, default=None)
    ap.add_argument("--grid", type=float, default=None, help="grid kg CO2 per kWh: adds TEWI (needs --charges)")
    ap.add_argument("--charges", default=None, help="refrigerant charge in kg, e.g. R134a:12,R32:9")
    ap.add_argument("--leak", type=float, default=0.05, help="leak rate per year, fraction of charge")
    ap.add_argument("--years", type=float, default=15.0)
    ap.add_argument("--recovery", type=float, default=0.0, help="fraction recovered at end of life")
    ap.add_argument("--capex", type=float, default=None, help="capital cost: adds a lifetime-cost block (single fluid; needs --price)")
    ap.add_argument("--life-years", type=int, default=15, help="years for --capex")
    ap.add_argument("--discount", type=float, default=0.0, help="discount rate in percent for --capex")
    ap.add_argument("--maint", type=float, default=0.0, help="maintenance per year for --capex")
    ap.add_argument("--json", action="store_true", help="print the table as JSON instead of text")
    args = ap.parse_args(argv)
    try:
        if args.weather:
            bins = bins_from_csv(args.weather, args.temp_col, args.load_col, args.width, args.temp_unit,
                                 args.hours_per_row)
        else:
            bins = []
            for item in args.bins.split(","):
                t, h, l = (float(x) for x in item.split(":"))
                bins.append((t + 273.15, h, l))
        common = dict(approach=args.approach, cd=args.cd, eta_isentropic=args.eta,
                      t_cond_min=None if args.tcmin is None else args.tcmin + 273.15)
        if args.capex is not None and args.price is None:
            raise ValueError("--capex needs --price (electricity price per kWh)")
        if args.capex is not None and (len(args.fluids) > 1 or args.grid is not None):
            raise ValueError("--capex works with a single fluid and no --grid")
        if len(args.fluids) > 1 or args.grid is not None:
            tab = compare_fluids_seasonal(
                args.fluids, bins, args.te + 273.15, args.kw,
                charges=parse_charges(args.charges) if args.charges else None,
                leak_rate_year=args.leak, years=args.years, grid_kg_co2_per_kwh=args.grid,
                recovery_eff=args.recovery, **common)
            print(table_to_json(tab) if args.json else comparison_report(tab))
        else:
            df = seasonal_performance(args.fluids[0], bins, args.te + 273.15, args.kw,
                                      price_per_kwh=args.price, **common)
            print(table_to_json(df) if args.json else seasonal_report(df))
            if args.capex is not None and not args.json:
                print(lifecycle_report(df, args.capex, args.price, args.life_years, args.discount / 100.0,
                                       args.maint))
    except ImportError:
        print("CoolProp is not installed: pip install CoolProp")
        return 2
    except (ValueError, OSError) as exc:
        print(f"error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
