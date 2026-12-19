"""Export a vapour-compression cycle and parameter sweeps to Excel (.xlsx) or PDF (.pdf).

    python coolprop_export.py --fluid R134a --t-evap -10 --t-cond 40 --out cycle.pdf
    python coolprop_export.py --fluid R134a --sweep t_cond --values 30,35,40 --out sweep.xlsx

The Excel file has one sheet with the cycle summary, one with the plain-text report and one per
sweep. The PDF has the report text and a table per sweep. Only the standard library, pandas,
openpyxl and reportlab are used; Streamlit is not needed.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Optional, Sequence
from xml.sax.saxutils import escape

import pandas as pd

import coolprop_pro as cp

_KELVIN = 273.15


def cycle_summary(c: cp.CycleResult) -> pd.DataFrame:
    """Key numbers of a cycle as a quantity / value / unit table, in the units cycle_report uses."""
    rows = [
        ("Fluid", c.fluid, ""),
        ("COP", c.COP, "-"),
        ("Heating COP", c.cop_heating, "-"),
        ("Carnot COP", c.COP_carnot, "-"),
        ("Second-law efficiency", c.second_law_efficiency, "-"),
        ("Refrigeration effect", c.q_evap / 1e3, "kJ/kg"),
        ("Compressor work", c.w_comp / 1e3, "kJ/kg"),
        ("Evaporating pressure", c.p_evap / 1e5, "bar"),
        ("Condensing pressure", c.p_cond / 1e5, "bar"),
        ("Pressure ratio", c.pressure_ratio, "-"),
        ("Discharge temperature", c.t_discharge - _KELVIN, "C"),
        ("Volumetric capacity", c.vol_capacity / 1e3, "kJ/m3"),
        ("Mass flow per kW", c.mass_flow_per_kw * 1000, "g/s per kW"),
    ]
    return pd.DataFrame(rows, columns=["quantity", "value", "unit"])


def lifecycle_tables(seasonal_table: pd.DataFrame, capex: float, price_per_kwh: float, years: int,
                     discount_rate: float = 0.0, maintenance_per_year: float = 0.0,
                     price_escalation: float = 0.0) -> Dict[str, pd.DataFrame]:
    """Two tables for the lifetime-cost sheets: present values by item, and the one-at-a-time sensitivity
    (largest span first). Needs a single-fluid seasonal table (its ``electric_kwh`` attribute)."""
    import coolprop_seasonal as seasonal
    if "electric_kwh" not in seasonal_table.attrs:
        raise ValueError("lifetime cost needs a single-fluid seasonal table")
    kwh = seasonal_table.attrs["electric_kwh"]
    res = seasonal.lifecycle_cost(capex, kwh, price_per_kwh, years, discount_rate, maintenance_per_year,
                                  price_escalation)
    items = pd.DataFrame({"value": [res["capex"], res["energy_pv"], res["maintenance_pv"], res["total_pv"],
                                    res["year1_energy_cost"]]},
                         index=pd.Index(["capital", "energy (PV)", "maintenance (PV)", "total (PV)",
                                         "year-1 energy cost"], name="item"))
    sens = pd.DataFrame(seasonal.lifecycle_sensitivity(capex, kwh, price_per_kwh, years, discount_rate,
                                                       maintenance_per_year, price_escalation))
    sens = sens.set_index("name")
    sens.index.name = "input"
    return {"lifecycle": items, "lifecycle sensitivity": sens}


def option_tables(options: dict, price_per_kwh: float, years: int, discount_rate: float = 0.0,
                  price_escalation: float = 0.0, grid: Optional[float] = None, grid_decline: float = 0.0,
                  carbon_price: float = 0.0, leak_rate_year: float = 0.05,
                  sensitivity: bool = False, crossovers: bool = False) -> Dict[str, pd.DataFrame]:
    """Two tables for the option sheets: lifetime cost per option (cheapest first) and each option against the
    one with the least capital (extra capital, savings, NPV, discounted payback, IRR). No CoolProp needed."""
    import coolprop_seasonal as seasonal
    kw = dict(price_per_kwh=price_per_kwh, years=years, discount_rate=discount_rate,
              price_escalation=price_escalation)
    inv = seasonal.compare_investments(options, **kw)
    out = {"options": seasonal.compare_lifecycle(options, **kw), "investment": inv}
    if grid is not None:                      # 0.45.0: carbon sheets; options may carry charge_kg, gwp, embodied_t
        out["emissions"] = seasonal.option_emissions(options, grid, years, grid_decline, leak_rate_year)
        out["abatement"] = seasonal.abatement_cost(options, price_per_kwh, years, grid, discount_rate,
                                                   price_escalation, grid_decline, carbon_price, leak_rate_year)
        if sensitivity:                       # 0.49.0: one table, a block of rows per option against the baseline
            rows = []
            base_name = min(options, key=lambda k: options[k]["capex"])
            for name in options:
                if name == base_name:
                    continue
                for r in seasonal.abatement_sensitivity(options, name, price_per_kwh, years, grid, discount_rate,
                                                        price_escalation, grid_decline, leak_rate_year):
                    rows.append({"option": name, "input": r["name"], "low_input": r["low_input"],
                                 "high_input": r["high_input"], "cost_per_t_low": r["low_value"],
                                 "cost_per_t_high": r["high_value"], "swing": r["span"],
                                 "avoids_nothing": r["avoids_nothing"]})
            if rows:                          # a single plant is its own baseline: nothing to compare
                out["sensitivity"] = pd.DataFrame(rows).set_index("option")
        if crossovers:                        # 0.50.0: carbon prices at which the cheapest plant changes
            cx = seasonal.carbon_crossovers(options, price_per_kwh, years, grid, discount_rate, price_escalation,
                                            grid_decline, leak_rate_year)
            if len(cx):                       # no rows: one plant wins at every carbon price, no sheet
                cx.index = pd.RangeIndex(1, len(cx) + 1, name="switch")
                out["carbon crossovers"] = cx
    return out


def _sheet_name(name: str, taken: set) -> str:
    base = "".join(ch for ch in name if ch not in '[]:*?/\\')[:31] or "sheet"
    out, k = base, 2
    while out in taken:
        out = f"{base[:28]}_{k}"
        k += 1
    taken.add(out)
    return out


def write_excel(path, cycle: Optional[cp.CycleResult] = None,
                sweeps: Optional[Dict[str, pd.DataFrame]] = None) -> Path:
    path = Path(path)
    taken: set = set()
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        if cycle is not None:
            cycle_summary(cycle).to_excel(xw, sheet_name=_sheet_name("Cycle", taken), index=False)
            pd.DataFrame({"report": cp.cycle_report(cycle).splitlines()}).to_excel(
                xw, sheet_name=_sheet_name("Report", taken), index=False)
        for name, df in (sweeps or {}).items():
            df.to_excel(xw, sheet_name=_sheet_name(name, taken))
    return path


def _cell(v) -> str:
    if isinstance(v, float) and math.isnan(v):
        return "n/a"
    if isinstance(v, (int, float)):
        return f"{v:.4g}"
    return str(v)


def write_pdf(path, cycle: Optional[cp.CycleResult] = None,
              sweeps: Optional[Dict[str, pd.DataFrame]] = None, title: str = "CoolProp Pro export") -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    path = Path(path)
    styles = getSampleStyleSheet()
    story = [Paragraph(escape(title), styles["Title"])]
    if cycle is not None:
        for line in cp.cycle_report(cycle).splitlines():
            story.append(Paragraph(escape(line).replace(" ", "&nbsp;") or "&nbsp;", styles["Normal"]))
        story.append(Spacer(1, 12))
    for name, df in (sweeps or {}).items():
        story.append(Paragraph(escape(name), styles["Heading2"]))
        header = [df.index.name or ""] + [str(c) for c in df.columns]
        body = [[_cell(i)] + [_cell(v) for v in row] for i, row in zip(df.index, df.itertuples(index=False))]
        table = Table([header] + body, repeatRows=1)
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
        ]))
        story += [table, Spacer(1, 12)]
    SimpleDocTemplate(str(path), pagesize=A4, title=title).build(story)
    return path


def export(path, cycle: Optional[cp.CycleResult] = None,
           sweeps: Optional[Dict[str, pd.DataFrame]] = None) -> Path:
    """Write .xlsx or .pdf depending on the file extension."""
    suffix = Path(path).suffix.lower()
    if suffix == ".xlsx":
        return write_excel(path, cycle, sweeps)
    if suffix == ".pdf":
        return write_pdf(path, cycle, sweeps)
    raise ValueError("output must end in .xlsx or .pdf")


def main(argv: Optional[Sequence[str]] = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Export a vapour-compression cycle (and an optional sweep) to .xlsx or .pdf")
    from coolprop_pro import __version__
    ap.add_argument("--version", action="version", version=f"coolprop-pro {__version__}")
    ap.add_argument("--fluid", default="R134a", help="CoolProp fluid name")
    ap.add_argument("--t-evap", type=float, default=-10.0, help="evaporating temperature, C")
    ap.add_argument("--t-cond", type=float, default=40.0, help="condensing temperature, C")
    ap.add_argument("--sweep", choices=["t_evap", "t_cond"], help="temperature to vary")
    ap.add_argument("--values", help="comma-separated sweep values in C, e.g. 30,35,40")
    ap.add_argument("--seasonal-bins", help="add a seasonal sheet: ambientC:hours:load,... (needs --kw)")
    ap.add_argument("--kw", type=float, help="design cooling capacity in kW for the seasonal sheet")
    ap.add_argument("--capex", type=float, help="capital cost: adds lifetime-cost sheets (needs --seasonal-bins and --price)")
    ap.add_argument("--price", type=float, help="electricity price per kWh for the seasonal and lifetime-cost sheets")
    ap.add_argument("--life-years", type=int, default=15, help="years for --capex")
    ap.add_argument("--discount", type=float, default=0.0, help="discount rate in percent for --capex")
    ap.add_argument("--maint", type=float, default=0.0, help="maintenance per year for --capex")
    ap.add_argument("--option", action="append", metavar="NAME:CAPEX:KWH[:MAINT]",
                    help="add a plant to the option sheets (repeat; needs --price, uses --life-years and --discount)")
    ap.add_argument("--escalation", type=float, default=0.0, help="yearly electricity price rise in percent, for --option")
    ap.add_argument("--grid", type=float, help="grid kg CO2 per kWh: adds `emissions` and `abatement` option sheets")
    ap.add_argument("--grid-decline", type=float, default=0.0, help="yearly fall of the grid factor, percent")
    ap.add_argument("--refrigerant", action="append", default=[], metavar="NAME:CHARGE_KG:GWP[:LEAK_PCT]",
                    help="refrigerant of the --option NAME (repeat)")
    ap.add_argument("--leak", type=float, default=5.0, help="default leak rate, percent of charge a year")
    ap.add_argument("--sensitivity", action="store_true",
                    help="with --grid: add a `sensitivity` sheet (what moves each option's cost per tonne avoided)")
    ap.add_argument("--carbon-crossovers", action="store_true",
                    help="with --grid: add a `carbon crossovers` sheet (carbon prices at which the cheapest plant changes)")
    ap.add_argument("--carbon-price", type=float, default=0.0, help="price per tonne CO2e for the abatement sheet")
    ap.add_argument("--out", required=True, help="output file, .xlsx or .pdf")
    a = ap.parse_args(argv)

    if a.capex is not None and (not a.seasonal_bins or a.price is None):
        ap.error("--capex needs --seasonal-bins (with --kw) and --price")
    option_sheets = {}
    if (a.grid_decline or a.refrigerant or a.carbon_price or a.sensitivity or a.carbon_crossovers) and a.grid is None:
        ap.error("--grid-decline, --refrigerant, --carbon-price, --sensitivity and --carbon-crossovers need --grid")
    if a.grid is not None and not a.option:
        ap.error("--grid needs --option")
    if a.option:
        if a.price is None:
            ap.error("--option needs --price")
        import coolprop_seasonal
        try:
            opts = coolprop_seasonal.parse_options(a.option)
            for name, ref in coolprop_seasonal.parse_refrigerants(a.refrigerant).items():
                if name not in opts:
                    raise ValueError(f"--refrigerant names {name!r}, which is not an --option")
                opts[name].update(ref)
            option_sheets = option_tables(opts, a.price, a.life_years, a.discount / 100.0, a.escalation / 100.0,
                                          a.grid, a.grid_decline / 100.0, a.carbon_price, a.leak / 100.0,
                                          a.sensitivity, a.carbon_crossovers)
        except ValueError as exc:
            ap.error(str(exc))
    base = {"t_evap": a.t_evap + _KELVIN, "t_cond": a.t_cond + _KELVIN}
    cycle = cp.vapor_compression_cycle(a.fluid, **base)
    sweeps = None
    if a.sweep:
        if not a.values:
            ap.error("--sweep needs --values")
        values = [float(v) + _KELVIN for v in a.values.split(",")]
        other = "t_cond" if a.sweep == "t_evap" else "t_evap"
        df = cp.sweep(a.fluid, a.sweep, values, **{other: base[other]})
        df.index = df.index - _KELVIN          # show the swept temperature in C
        df.index.name = f"{a.sweep} (C)"
        sweeps = {f"sweep {a.sweep}": df}
    if a.seasonal_bins:
        if a.kw is None:
            ap.error("--seasonal-bins needs --kw")
        import coolprop_app
        import coolprop_seasonal
        df = coolprop_seasonal.seasonal_performance(a.fluid, coolprop_app.parse_bins(a.seasonal_bins),
                                                    base["t_evap"], a.kw, price_per_kwh=a.price)
        df.index.name = "bin"
        sweeps = dict(sweeps or {}, seasonal=df)
        if a.capex is not None:
            sweeps.update(lifecycle_tables(df, a.capex, a.price, a.life_years, a.discount / 100.0, a.maint))
    if option_sheets:
        sweeps = dict(sweeps or {}, **option_sheets)
    out = export(a.out, cycle, sweeps)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
