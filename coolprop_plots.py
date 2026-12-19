"""Dark-theme matplotlib plots for coolprop_pro (2D cycle diagrams and 3D surfaces)."""
from __future__ import annotations

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

import coolprop_pro as cp

BG, PANEL, TEXT, GRID = "#0d1117", "#161b22", "#c9d1d9", "#30363d"
COLORS = {"dome": "#58a6ff", "compressor": "#ff7b72", "condenser": "#ffa657",
          "valve": "#d2a8ff", "evaporator": "#56d364", "point": "#f0f6fc"}


def apply_dark_theme() -> None:
    plt.rcParams.update({
        "figure.facecolor": BG, "axes.facecolor": PANEL, "savefig.facecolor": BG,
        "axes.edgecolor": GRID, "axes.labelcolor": TEXT, "text.color": TEXT,
        "xtick.color": TEXT, "ytick.color": TEXT, "grid.color": GRID, "grid.alpha": 0.6,
        "axes.grid": True, "legend.facecolor": PANEL, "legend.edgecolor": GRID,
        "font.size": 10, "axes.titlesize": 12,
    })


def _dark3d(ax) -> None:
    ax.set_facecolor(BG)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_pane_color((0.09, 0.11, 0.13, 1.0))
        axis._axinfo["grid"]["color"] = GRID


def plot_ts_with_cycle(fluid: str, cycle: "cp.CycleResult", ax=None):
    """T-s diagram: saturation dome plus the four cycle processes."""
    apply_dark_theme()
    fig, ax = (plt.subplots(figsize=(7, 5)) if ax is None else (ax.figure, ax))
    d = cp.saturation_dome(fluid)
    ax.plot(d["s_l"] / 1000, d["T"], color=COLORS["dome"], lw=2)
    ax.plot(d["s_v"] / 1000, d["T"], color=COLORS["dome"], lw=2, label="saturation dome")
    for name, seg in cp.cycle_path(fluid, cycle).items():
        ax.plot(seg["s"] / 1000, seg["T"], color=COLORS[name], lw=2.4, label=name)
    for k, s in cycle.states.items():
        ax.scatter([s["s"] / 1000], [s["T"]], color=COLORS["point"], zorder=5)
        ax.annotate(str(k), (s["s"] / 1000, s["T"]), textcoords="offset points", xytext=(6, 6))
    ax.set_xlabel("Entropy s (kJ/kg/K)"); ax.set_ylabel("Temperature T (K)")
    ax.set_title(f"{fluid}: T-s diagram (COP {cycle.COP:.2f})"); ax.legend()
    return fig


def plot_ph_with_cycle(fluid: str, cycle: "cp.CycleResult", ax=None):
    """log P-h diagram: saturation dome plus the four cycle processes."""
    apply_dark_theme()
    fig, ax = (plt.subplots(figsize=(7, 5)) if ax is None else (ax.figure, ax))
    d = cp.saturation_dome(fluid)
    ax.plot(d["h_l"] / 1000, d["P"] / 1e5, color=COLORS["dome"], lw=2)
    ax.plot(d["h_v"] / 1000, d["P"] / 1e5, color=COLORS["dome"], lw=2, label="saturation dome")
    for name, seg in cp.cycle_path(fluid, cycle).items():
        ax.plot(seg["h"] / 1000, seg["P"] / 1e5, color=COLORS[name], lw=2.4, label=name)
    for k, s in cycle.states.items():
        ax.scatter([s["h"] / 1000], [s["P"] / 1e5], color=COLORS["point"], zorder=5)
        ax.annotate(str(k), (s["h"] / 1000, s["P"] / 1e5), textcoords="offset points", xytext=(6, 6))
    ax.set_yscale("log"); ax.set_xlabel("Enthalpy h (kJ/kg)"); ax.set_ylabel("Pressure P (bar)")
    ax.set_title(f"{fluid}: P-h diagram"); ax.legend()
    return fig


def plot_density_surface(fluid: str, t_range, p_range, n: int = 40):
    """3D surface of density over temperature and log10 pressure. Unavailable points are left blank."""
    apply_dark_theme()
    ps = cp._ps()
    t = np.linspace(*t_range, n)
    logp = np.linspace(np.log10(p_range[0]), np.log10(p_range[1]), n)
    T, LP = np.meshgrid(t, logp)
    Z = np.array([[cp._safe(ps, "D", "T", tt, "P", 10 ** lp, fluid) for tt in t] for lp in logp])
    fig = plt.figure(figsize=(8, 6)); ax = fig.add_subplot(projection="3d"); _dark3d(ax)
    surf = ax.plot_surface(T, LP, np.log10(np.where(Z > 0, Z, np.nan)), cmap="viridis", edgecolor="none")
    ax.set_xlabel("T (K)"); ax.set_ylabel("log10 P (Pa)"); ax.set_zlabel("log10 density (kg/m3)")
    ax.set_title(f"{fluid}: density surface")
    fig.colorbar(surf, ax=ax, shrink=0.6, pad=0.1)
    return fig


def plot_cop_surface(fluid: str, t_evap_range, t_cond_range, n: int = 14, eta: float = 0.7):
    """3D surface of refrigeration COP against evaporating and condensing temperature."""
    apply_dark_theme()
    te = np.linspace(*t_evap_range, n)
    tc = np.linspace(*t_cond_range, n)
    TE, TC = np.meshgrid(te, tc)
    Z = np.full(TE.shape, np.nan)
    for i in range(n):
        for j in range(n):
            if tc[i] > te[j] + 5:
                Z[i, j] = cp._safe(lambda a, b: cp.vapor_compression_cycle(fluid, a, b, eta_isentropic=eta).COP,
                                   te[j], tc[i])
    fig = plt.figure(figsize=(8, 6)); ax = fig.add_subplot(projection="3d"); _dark3d(ax)
    surf = ax.plot_surface(TE, TC, Z, cmap="plasma", edgecolor="none")
    ax.set_xlabel("T evaporating (K)"); ax.set_ylabel("T condensing (K)"); ax.set_zlabel("COP")
    ax.set_title(f"{fluid}: COP surface (eta_s = {eta})")
    fig.colorbar(surf, ax=ax, shrink=0.6, pad=0.1)
    return fig


def plot_compare_bars(df, column: str):
    """Bar chart of one comparison-table column."""
    apply_dark_theme()
    fig, ax = plt.subplots(figsize=(7, 4))
    palette = ["#58a6ff", "#56d364", "#ffa657", "#ff7b72", "#d2a8ff", "#f2cc60"]
    ax.bar(df.index, df[column], color=[palette[i % len(palette)] for i in range(len(df))])
    ax.set_ylabel(column); ax.set_title(f"Fluid comparison: {column}")
    return fig


def plot_rankine_ts(fluid: str, res, n: int = 40, dome: bool = True, title: str = None):
    """T-s diagram of a Rankine cycle (with or without reheat). Constant-pressure legs are sampled
    from CoolProp; pump and turbine legs are drawn as straight lines between their end states."""
    apply_dark_theme()
    ps = cp._ps()
    fig, ax = plt.subplots(figsize=(7, 5))
    if dome:
        d = cp.saturation_dome(fluid)
        ax.plot(d["s_l"] / 1000, d["T"], color=COLORS["dome"], lw=2)
        ax.plot(d["s_v"] / 1000, d["T"], color=COLORS["dome"], lw=2, label="saturation dome")
    keys = sorted(res.states)
    for a, b in zip(keys, keys[1:] + keys[:1]):
        sa, sb = res.states[a], res.states[b]
        if abs(sa["P"] - sb["P"]) < 1e-6 * sa["P"]:      # isobaric leg
            h = np.linspace(sa["h"], sb["h"], n)
            T = np.array([cp._safe(ps, "T", "P", sa["P"], "H", x, fluid) for x in h])
            S = np.array([cp._safe(ps, "S", "P", sa["P"], "H", x, fluid) for x in h])
            col = COLORS["condenser"]
        else:
            T, S = np.linspace(sa["T"], sb["T"], n), np.linspace(sa["s"], sb["s"], n)
            col = COLORS["compressor"]
        ax.plot(S / 1000, T, color=col, lw=2.4)
    for k in keys:
        s = res.states[k]
        ax.scatter([s["s"] / 1000], [s["T"]], color=COLORS["point"], zorder=5)
        ax.annotate(str(k), (s["s"] / 1000, s["T"]), textcoords="offset points", xytext=(6, 6))
    ax.set_xlabel("Entropy s (kJ/kg/K)"); ax.set_ylabel("Temperature T (K)")
    ax.set_title(title or f"{fluid}: T-s (efficiency {res.efficiency:.1%})")
    if dome:
        ax.legend()
    return fig


def plot_cycle_dashboard(fluid: str, cycle: "cp.CycleResult"):
    """T-s and P-h side by side with a metrics panel - one image to share."""
    apply_dark_theme()
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    plot_ts_with_cycle(fluid, cycle, ax=axes[0])
    plot_ph_with_cycle(fluid, cycle, ax=axes[1])
    txt = (f"COP {cycle.COP:.2f}   Carnot {cycle.COP_carnot:.2f}   2nd-law {cycle.second_law_efficiency:.0%}\n"
           f"pressure ratio {cycle.pressure_ratio:.2f}   discharge {cycle.t_discharge - 273.15:.0f} C")
    fig.suptitle(txt, color=TEXT, fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    return fig


def animate_rotation(fig, path: str, frames: int = 72, elev: float = 25.0, fps: int = 20) -> str:
    """Save a 3D figure as a rotating GIF (needs Pillow, which ships with matplotlib's requirements)."""
    from matplotlib.animation import FuncAnimation, PillowWriter
    ax = fig.axes[0]
    if not hasattr(ax, "view_init"):
        raise ValueError("animate_rotation needs a 3D figure (plot_cop_surface / plot_density_surface)")

    def step(i):
        ax.view_init(elev=elev, azim=360.0 * i / frames)
        return ()

    anim = FuncAnimation(fig, step, frames=frames, blit=False)
    anim.save(path, writer=PillowWriter(fps=fps), savefig_kwargs={"facecolor": BG})
    return path


def save_all(fluid: str, cycle: "cp.CycleResult", outdir: str = ".", rotate: bool = False) -> list:
    """Write the dashboard and both 3D surfaces as PNG files (optionally rotating GIFs) into outdir."""
    import os
    os.makedirs(outdir, exist_ok=True)
    tc = cycle.states[1]["T"]
    figs = {
        "dashboard": plot_cycle_dashboard(fluid, cycle),
        "cop_surface": plot_cop_surface(fluid, (tc - 12, tc + 12), (cycle.states[3]["T"] - 10, cycle.states[3]["T"] + 20)),
        "density_surface": plot_density_surface(fluid, (cp._safe(cp._ps(), "Ttriple", fluid) * 1.5, cycle.states[2]["T"] + 60),
                                                (1e4, 1e7)),
    }
    written = []
    for name, fig in figs.items():
        p = os.path.join(outdir, f"{fluid}_{name}.png")
        fig.savefig(p, dpi=130); written.append(p)
        if rotate and name.endswith("surface"):
            written.append(animate_rotation(fig, os.path.join(outdir, f"{fluid}_{name}.gif")))
        plt.close(fig)
    return written


def plot_sweep(df, column: str = "COP", xlabel: str = None):
    """Line plot of one sweep() column against the swept parameter."""
    apply_dark_theme()
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(df.index, df[column], color=COLORS["evaporator"], lw=2.4, marker="o")
    ax.set_xlabel(xlabel or df.index.name); ax.set_ylabel(column)
    ax.set_title(f"{column} vs {df.index.name}")
    return fig


def plot_brayton_ts(fluid: str, res: "cp.BraytonResult", dome: bool = False):
    """T-s diagram of a gas-turbine cycle (isobaric legs sampled, compressor/turbine drawn straight).
    Set dome=True for a fluid near its saturation region, e.g. CO2 close to its critical point."""
    return plot_rankine_ts(fluid, res, dome=dome)


def plot_exergy_bars(res: "cp.ExergyResult"):
    """Horizontal bars of exergy destruction per component (kJ per kg of refrigerant)."""
    apply_dark_theme()
    fig, ax = plt.subplots(figsize=(7, 3.6))
    t = res.table.iloc[::-1]
    ax.barh(t.index, t["destruction_kJ_kg"], color=COLORS["compressor"])
    for y, (v, sh) in enumerate(zip(t["destruction_kJ_kg"], t["share_percent"])):
        ax.text(v, y, f" {sh:.0f}%", va="center", color=TEXT)
    ax.set_xlabel("Exergy destruction (kJ/kg)")
    ax.set_title(f"Exergetic efficiency {res.efficiency:.1%}")
    fig.tight_layout()
    return fig


def plot_two_stage_ts(fluid: str, res: "cp.TwoStageResult"):
    """T-s diagram of the two-stage cycle with flash intercooler (states 1 to 8)."""
    return plot_rankine_ts(fluid, res, title=f"{fluid}: two-stage T-s (COP {res.COP:.2f}, {res.cop_gain:+.1%} vs single)")


def plot_air_standard_pv(res: "cp.AirStandardResult", gamma: float = 1.4, n: int = 60):
    """P-v diagram of an Otto, Diesel or dual cycle (isentropes drawn with the same gamma)."""
    apply_dark_theme()
    st = res.states
    fig, ax = plt.subplots(figsize=(7, 5))
    v12 = np.linspace(st[1]["v"], st[2]["v"], n)
    v45 = np.linspace(st[4]["v"], st[5]["v"], n)
    legs = [(v12, st[1]["P"] * (st[1]["v"] / v12) ** gamma),                 # 1-2 compression
            ([st[2]["v"], st[3]["v"]], [st[2]["P"], st[3]["P"]]),            # 2-3 constant volume
            ([st[3]["v"], st[4]["v"]], [st[3]["P"], st[4]["P"]]),            # 3-4 constant pressure
            (v45, st[4]["P"] * (st[4]["v"] / v45) ** gamma),                 # 4-5 expansion
            ([st[5]["v"], st[1]["v"]], [st[5]["P"], st[1]["P"]])]            # 5-1 heat rejection
    for x, y in legs:
        ax.plot(np.asarray(x), np.asarray(y) / 1e5, color=COLORS["compressor"], lw=2.4)
    for k, s_ in st.items():
        ax.scatter([s_["v"]], [s_["P"] / 1e5], color=COLORS["point"], zorder=5)
        ax.annotate(str(k), (s_["v"], s_["P"] / 1e5), textcoords="offset points", xytext=(6, 6))
    ax.set_xlabel("Specific volume v (m3/kg)"); ax.set_ylabel("Pressure P (bar)")
    ax.set_title(f"{res.kind.capitalize()} cycle: r = {res.r:g}, efficiency {res.efficiency:.1%}")
    return fig


_FLUID_PALETTE = ["#58a6ff", "#56d364", "#ffa657", "#ff7b72", "#d2a8ff", "#f2cc60", "#79c0ff", "#ff9bce"]


def plot_multi_fluid_surface(fluids, t_evap_range, t_cond_range, n: int = 10, eta: float = 0.7, alpha: float = 0.65):
    """Several fluids' COP surfaces in one 3D dark-theme chart (rotate it with animate_rotation).

    Each fluid gets one colour; points a fluid cannot reach (too close to critical, evaporator
    warmer than condenser) are left blank rather than guessed.
    """
    from matplotlib.patches import Patch
    if not fluids:
        raise ValueError("give at least one fluid")
    apply_dark_theme()
    te = np.linspace(*t_evap_range, n)
    tc = np.linspace(*t_cond_range, n)
    TE, TC = np.meshgrid(te, tc)
    fig = plt.figure(figsize=(8.5, 6.5)); ax = fig.add_subplot(projection="3d"); _dark3d(ax)
    handles = []
    for k, fluid in enumerate(fluids):
        Z = np.full(TE.shape, np.nan)
        for i in range(n):
            for j in range(n):
                if tc[i] > te[j] + 5:
                    Z[i, j] = cp._safe(lambda a, b: cp.vapor_compression_cycle(fluid, a, b, eta_isentropic=eta).COP,
                                       te[j], tc[i])
        color = _FLUID_PALETTE[k % len(_FLUID_PALETTE)]
        if np.isfinite(Z).any():
            ax.plot_surface(TE, TC, Z, color=color, alpha=alpha, edgecolor="none")
        handles.append(Patch(color=color, label=fluid if np.isfinite(Z).any() else f"{fluid} (no data)"))
    ax.set_xlabel("T evaporating (K)"); ax.set_ylabel("T condensing (K)"); ax.set_zlabel("COP")
    ax.set_title(f"COP surfaces (eta_s = {eta})")
    ax.legend(handles=handles, loc="upper left")
    return fig


def plot_rank_bars(df, column: str = "COP"):
    """Horizontal bars of one rank_refrigerants column, best at the top; rows without data are skipped."""
    apply_dark_theme()
    t = df[column].dropna().sort_values()
    fig, ax = plt.subplots(figsize=(7, max(2.5, 0.45 * len(t) + 1)))
    ax.barh(t.index, t.values, color=[_FLUID_PALETTE[i % len(_FLUID_PALETTE)] for i in range(len(t))])
    for y, v in enumerate(t.values):
        ax.text(v, y, f" {v:.2f}", va="center", color=TEXT)
    ax.set_xlabel(column); ax.set_title(f"Refrigerants ranked by {column}")
    fig.tight_layout()
    return fig


def plot_rank_bubble(df):
    """Selection chart: COP against volumetric capacity, bubble area ~ GWP100 (small fixed dot when unknown)."""
    apply_dark_theme()
    d = df.dropna(subset=["COP", "vol_capacity_kJ_m3"])
    fig, ax = plt.subplots(figsize=(7, 5))
    gwp = d["GWP100"].fillna(0.0) if "GWP100" in d else d["COP"] * 0
    sizes = 60 + 400 * (gwp / gwp.max() if gwp.max() > 0 else gwp)
    ax.scatter(d["vol_capacity_kJ_m3"], d["COP"], s=sizes, color=COLORS["evaporator"], alpha=0.75,
               edgecolor=COLORS["point"])
    for name, row in d.iterrows():
        ax.annotate(name, (row["vol_capacity_kJ_m3"], row["COP"]), textcoords="offset points", xytext=(8, 6))
    ax.set_xlabel("Volumetric capacity (kJ/m3)"); ax.set_ylabel("COP")
    ax.set_title("Refrigerant selection (bubble size ~ GWP100)")
    return fig


# ------------------------------------------------ 0.16.0: cascade, mixture, absorption plots
def plot_cascade_ph(res: "cp.CascadeResult"):
    """Two P-h diagrams side by side: low loop (left) and high loop (right), linked by the cascade HX."""
    apply_dark_theme()
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    plot_ph_with_cycle(res.fluid_low, res.low, ax=axes[0])
    plot_ph_with_cycle(res.fluid_high, res.high, ax=axes[1])
    axes[0].set_title(f"Low loop {res.fluid_low}")
    axes[1].set_title(f"High loop {res.fluid_high}")
    fig.suptitle(f"Cascade at {res.t_inter - 273.15:.1f} C: COP {res.COP:.2f} "
                 f"(Carnot {res.COP_carnot:.2f}), mass ratio {res.mass_ratio:.2f}", color=TEXT, fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    return fig


def plot_cascade_sweep(df, t_best: float = None):
    """COP against cascade temperature (the table from optimal_cascade_temperature); marks the optimum."""
    apply_dark_theme()
    fig, ax = plt.subplots(figsize=(7, 4.2))
    d = df["COP"].dropna()
    ax.plot(d.index - 273.15, d.values, color=COLORS["evaporator"], lw=2.4, marker="o")
    if t_best is None and len(d):
        t_best = float(d.idxmax())
    if t_best is not None and t_best in d.index:
        ax.scatter([t_best - 273.15], [d.loc[t_best]], s=120, color=COLORS["condenser"], zorder=5,
                   label=f"optimum {t_best - 273.15:.1f} C")
        ax.legend()
    ax.set_xlabel("Cascade temperature (C)"); ax.set_ylabel("COP")
    ax.set_title("Cascade COP against intermediate temperature")
    fig.tight_layout()
    return fig


def plot_mixture_glide(res: "cp.MixtureResult", n: int = 30):
    """T against h through the evaporator and condenser of a mixture cycle, so the glide is visible."""
    apply_dark_theme()
    ps = cp._ps()
    fig, ax = plt.subplots(figsize=(7, 4.6))
    s = res.states
    for (ha, hb, p, color, name) in ((s[3]["h"], s[1]["h"], res.p_evap, COLORS["evaporator"], "evaporator"),
                                     (s[3]["h"], s[2]["h"], res.p_cond, COLORS["condenser"], "condenser")):
        hs = np.linspace(min(ha, hb), max(ha, hb), n)
        ts = [cp._safe(ps, "T", "P", p, "H", float(h), res.fluid) for h in hs]
        ax.plot(hs / 1000, ts, color=color, lw=2.4, label=name)
    ax.axhline(res.t_mean_evap, color=COLORS["evaporator"], ls="--", lw=1, label="mean evaporating T")
    ax.axhline(res.t_mean_cond, color=COLORS["condenser"], ls="--", lw=1, label="mean condensing T")
    ax.set_xlabel("Enthalpy h (kJ/kg)"); ax.set_ylabel("Temperature T (K)")
    ax.set_title(f"Glide {res.glide_evap:.1f} K evap / {res.glide_cond:.1f} K cond; "
                 f"COP {res.COP:.2f} vs Lorenz {res.cop_lorenz:.2f}")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_absorption_flows(res: "cp.AbsorptionResult"):
    """Bars of the three heat flows of an absorption chiller (kW)."""
    apply_dark_theme()
    fig, ax = plt.subplots(figsize=(6, 3.6))
    names = ["driving heat\n(generator)", "cooling\n(evaporator)", "heat rejected\n(absorber + condenser)"]
    vals = [res.q_gen_kw, res.q_evap_kw, res.q_reject_kw]
    ax.bar(names, vals, color=[COLORS["compressor"], COLORS["evaporator"], COLORS["condenser"]])
    for i, v in enumerate(vals):
        ax.text(i, v, f"{v:.1f}", ha="center", va="bottom", color=TEXT)
    ax.set_ylabel("kW")
    ax.set_title(f"Absorption chiller: COP {res.cop:.2f} (limit {res.cop_max:.2f})")
    fig.tight_layout()
    return fig


def plot_economizer_ph(fluid: str, res: "cp.EconomizerResult"):
    """log P-h diagram of a closed economiser cycle: main loop solid, injection branch dashed (schematic lines)."""
    apply_dark_theme()
    fig, ax = plt.subplots(figsize=(7.5, 5))
    d = cp.saturation_dome(fluid)
    ax.plot(d["h_l"] / 1000, d["P"] / 1e5, color=COLORS["dome"], lw=2)
    ax.plot(d["h_v"] / 1000, d["P"] / 1e5, color=COLORS["dome"], lw=2, label="saturation dome")
    s = res.states
    main = [1, 2, 3, 4, 5, 8, 9, 1]
    inj = [5, 6, 7, 3]
    ax.plot([s[k]["h"] / 1000 for k in main], [s[k]["P"] / 1e5 for k in main], color=COLORS["compressor"], lw=2.4, label="main loop")
    ax.plot([s[k]["h"] / 1000 for k in inj], [s[k]["P"] / 1e5 for k in inj], color=COLORS["evaporator"], lw=2.2, ls="--", label="injection branch")
    for k, st_ in s.items():
        ax.scatter([st_["h"] / 1000], [st_["P"] / 1e5], color=COLORS["point"], zorder=5)
        ax.annotate(str(k), (st_["h"] / 1000, st_["P"] / 1e5), textcoords="offset points", xytext=(6, 6))
    ax.set_yscale("log"); ax.set_xlabel("Enthalpy h (kJ/kg)"); ax.set_ylabel("Pressure P (bar)")
    ax.set_title(f"{fluid}: economiser P-h (COP {res.COP:.2f}, {res.cop_gain:+.1%} vs none; injection {res.inj_ratio:.2f} kg/kg)")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_ejector_ph(fluid: str, res: "cp.EjectorResult"):
    """log P-h diagram of the ejector cycle: compressor loop solid, ejector and evaporator branch dashed (schematic lines)."""
    apply_dark_theme()
    fig, ax = plt.subplots(figsize=(7.5, 5))
    d = cp.saturation_dome(fluid)
    ax.plot(d["h_l"] / 1000, d["P"] / 1e5, color=COLORS["dome"], lw=2)
    ax.plot(d["h_v"] / 1000, d["P"] / 1e5, color=COLORS["dome"], lw=2, label="saturation dome")
    s = res.states

    def draw(keys, **kw):
        ax.plot([s[k]["h"] / 1000 for k in keys], [s[k]["P"] / 1e5 for k in keys], **kw)
    draw([1, 2, 3], color=COLORS["compressor"], lw=2.4, label="compressor loop")
    draw([3, 4, 6, 7], color=COLORS["evaporator"], lw=2.2, ls="--", label="motive nozzle and diffuser")
    draw([5, 6], color=COLORS["evaporator"], lw=2.2, ls="--")
    draw([7, 1], color=COLORS["compressor"], lw=2.4)
    draw([7, 8, 9, 5], color=COLORS["condenser"], lw=2.2, ls="--", label="separator liquid to evaporator")
    for k, st_ in s.items():
        ax.scatter([st_["h"] / 1000], [st_["P"] / 1e5], color=COLORS["point"], zorder=5)
        ax.annotate(str(k), (st_["h"] / 1000, st_["P"] / 1e5), textcoords="offset points", xytext=(6, 6))
    ax.set_yscale("log"); ax.set_xlabel("Enthalpy h (kJ/kg)"); ax.set_ylabel("Pressure P (bar)")
    ax.set_title(f"{fluid}: ejector P-h (COP {res.COP:.2f}, {res.cop_gain:+.1%} vs valve; entrainment {res.omega:.2f})")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_tewi_compare(results):
    """Stacked bars of leakage, end-of-life and electricity CO2e (tonnes) for {name: TEWIResult} scenarios."""
    apply_dark_theme()
    if not results:
        raise ValueError("give at least one TEWI result")
    names = list(results)
    parts = [("leakage", "leakage_kg_co2e", COLORS["condenser"]), ("end of life", "end_of_life_kg_co2e", COLORS["compressor"]),
             ("electricity", "indirect_kg_co2e", COLORS["evaporator"])]
    fig, ax = plt.subplots(figsize=(max(5.5, 1.6 * len(names) + 2), 4.4))
    bottom = np.zeros(len(names))
    for label, attr, color in parts:
        vals = np.array([getattr(results[n], attr) for n in names]) / 1000.0
        ax.bar(names, vals, bottom=bottom, color=color, label=label)
        bottom += vals
    for i, n in enumerate(names):
        ax.text(i, bottom[i], f"{bottom[i]:.0f}", ha="center", va="bottom", color=TEXT)
    ax.set_ylabel("t CO2e over the plant life"); ax.set_title("Total equivalent warming impact")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_lifecycle_surface(capex: float, annual_kwh: float, years: int, prices=(0.05, 0.40),
                           rates=(0.0, 0.12), maintenance_per_year: float = 0.0, n: int = 30):
    """3D surface of the present-value lifetime cost against electricity price and discount rate.
    Pure arithmetic from ``coolprop_seasonal.lifecycle_cost``: no CoolProp needed."""
    import coolprop_seasonal as ss
    apply_dark_theme()
    pr = np.linspace(*prices, n)
    dr = np.linspace(*rates, n)
    P, R = np.meshgrid(pr, dr)
    Z = np.array([[ss.lifecycle_cost(capex, annual_kwh, p_, years, r_, maintenance_per_year)["total_pv"]
                   for p_ in pr] for r_ in dr])
    fig = plt.figure(figsize=(8, 6)); ax = fig.add_subplot(projection="3d"); _dark3d(ax)
    surf = ax.plot_surface(P, R * 100, Z / 1e3, cmap="plasma", edgecolor="none")
    ax.set_xlabel("electricity price per kWh"); ax.set_ylabel("discount rate (%)"); ax.set_zlabel("lifetime cost, PV (thousands)")
    ax.set_zlim(bottom=0)
    ax.set_title(f"Lifetime cost over {int(years)} years")
    fig.colorbar(surf, ax=ax, shrink=0.6, pad=0.1)
    return fig


def plot_lifecycle_tornado(capex: float, annual_kwh: float, price_per_kwh: float, years: int,
                           discount_rate: float = 0.0, maintenance_per_year: float = 0.0,
                           price_escalation: float = 0.0, swing: float = 0.2, rate_swing: float = 0.02):
    """Tornado chart: how far the present-value lifetime cost moves when each input changes by +-swing
    (rates by +-rate_swing points). Pure arithmetic from ``coolprop_seasonal.lifecycle_sensitivity``."""
    import coolprop_seasonal as ss
    apply_dark_theme()
    rows = ss.lifecycle_sensitivity(capex, annual_kwh, price_per_kwh, years, discount_rate,
                                    maintenance_per_year, price_escalation, swing, rate_swing)[::-1]
    base = ss.lifecycle_cost(capex, annual_kwh, price_per_kwh, years, discount_rate, maintenance_per_year,
                             price_escalation)["total_pv"]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for i, r in enumerate(rows):
        lo, hi = sorted((r["low_pv"], r["high_pv"]))
        ax.barh(i, base - lo, left=lo, color=COLORS["evaporator"], label="cheaper" if i == 0 else None)
        ax.barh(i, hi - base, left=base, color=COLORS["compressor"], label="dearer" if i == 0 else None)
    ax.axvline(base, color=TEXT, lw=1)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r["name"].replace("_", " ") for r in rows])
    ax.set_xlabel("lifetime cost, present value")
    ax.set_title(f"Sensitivity of lifetime cost (+-{swing:.0%} inputs, +-{rate_swing * 100:.0f} point rates)")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_lifecycle_compare(table):
    """Stacked bars of capital, energy and maintenance (present value) per option, cheapest first.
    ``table`` comes from ``coolprop_seasonal.compare_lifecycle``."""
    apply_dark_theme()
    names = [str(n) for n in table.index]
    fig, ax = plt.subplots(figsize=(max(5.5, 1.6 * len(names) + 2), 4.4))
    bottom = np.zeros(len(names))
    for label, col, color in (("capital", "capex", COLORS["condenser"]), ("energy", "energy_pv", COLORS["evaporator"]),
                              ("maintenance", "maintenance_pv", COLORS["valve"])):
        vals = table[col].to_numpy(dtype=float)
        ax.bar(names, vals, bottom=bottom, color=color, label=label)
        bottom += vals
    for i, total in enumerate(bottom):
        ax.text(i, total, f"{total:,.0f}", ha="center", va="bottom", color=TEXT)
    ax.set_ylabel("present value"); ax.set_title("Lifetime cost by option (cheapest first)")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_emissions(table):
    """Stacked bars of lifetime CO2e (electricity, refrigerant, embodied) per option, lowest first.
    ``table`` comes from ``coolprop_seasonal.option_emissions``."""
    apply_dark_theme()
    names = [str(n) for n in table.index]
    fig, ax = plt.subplots(figsize=(max(5.5, 1.6 * len(names) + 2), 4.4))
    bottom = np.zeros(len(names))
    for label, col, color in (("electricity", "electricity_t", COLORS["evaporator"]),
                              ("refrigerant", "refrigerant_t", COLORS["condenser"]),
                              ("embodied", "embodied_t", COLORS["valve"])):
        vals = table[col].to_numpy(dtype=float)
        ax.bar(names, vals, bottom=bottom, color=color, label=label)
        bottom += vals
    for i, total in enumerate(bottom):
        ax.text(i, total, f"{total:,.1f}", ha="center", va="bottom", color=TEXT)
    ax.set_ylabel("tonnes CO2e over the life"); ax.set_title("Lifetime carbon footprint by option (lowest first)")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_carbon_lines(options: dict, price_per_kwh: float, years: int, grid_kg_co2_per_kwh: float,
                      max_price=None, discount_rate: float = 0.0, price_escalation: float = 0.0,
                      grid_decline: float = 0.0, leak_rate_year: float = 0.05, recovery_eff: float = 0.0):
    """Lifetime cost of each option against the carbon price (0.53.0): one straight line per option, the cheapest
    envelope drawn thicker, and a dashed vertical line at each carbon price where the cheapest option changes
    (``coolprop_seasonal.carbon_crossovers``). ``max_price`` defaults to twice the last switch, or 100 with none."""
    import coolprop_seasonal as seasonal
    apply_dark_theme()
    cost = seasonal.compare_lifecycle(options, price_per_kwh, years, discount_rate, price_escalation)
    em = seasonal.option_emissions(options, grid_kg_co2_per_kwh, years, grid_decline, leak_rate_year, recovery_eff)
    cross = seasonal.carbon_crossovers(options, price_per_kwh, years, grid_kg_co2_per_kwh, discount_rate,
                                       price_escalation, grid_decline, leak_rate_year, recovery_eff)
    top = float(max_price) if max_price else (2.0 * float(cross["price_per_t"].iloc[-1]) if len(cross) else 100.0)
    if top <= 0:
        raise ValueError("max_price must be positive")
    xs = np.linspace(0.0, top, 200)
    fig, ax = plt.subplots(figsize=(8, 4.8))
    totals = []
    for name in options:
        ys = float(cost.loc[name, "total_pv"]) + xs * float(em.loc[name, "total_t"])
        totals.append(ys)
        ax.plot(xs, ys, lw=1.4, label=str(name))
    ax.plot(xs, np.min(totals, axis=0), color=TEXT, lw=3.0, alpha=0.35, label="cheapest")
    for p in cross["price_per_t"]:
        if p <= top:
            ax.axvline(p, ls="--", lw=1.0, color=TEXT, alpha=0.7)
            ax.text(p, ax.get_ylim()[1], f" {p:,.0f}", color=TEXT, va="top", ha="left", fontsize=8)
    ax.set_xlabel("carbon price per tonne CO2e"); ax.set_ylabel("lifetime cost, present value")
    ax.set_title("Lifetime cost against the carbon price (dashed: the cheapest plant changes)")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_abatement_tornado(rows, option: str = ""):
    """Tornado chart of the cost per tonne avoided. ``rows`` comes from ``coolprop_seasonal.abatement_sensitivity``.
    The bar for an input runs between its low-input and high-input values; a row that leaves the option avoiding
    no carbon at one end is marked instead of drawn."""
    apply_dark_theme()
    rows = list(rows)[::-1]
    mid = [(r["low_value"] + r["high_value"]) / 2 for r in rows if not r["avoids_nothing"]]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for i, r in enumerate(rows):
        if r["avoids_nothing"]:
            ax.text(0, i, "avoids no carbon at one end", color=TEXT, va="center", ha="left", fontsize=8)
            continue
        lo, hi = sorted((r["low_value"], r["high_value"]))
        ax.barh(i, hi - lo, left=lo, color=COLORS["evaporator"])
    if mid:
        ax.axvline(float(np.mean(mid)), color=TEXT, lw=1)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r["name"].replace("_", " ") for r in rows])
    ax.set_xlabel("cost per tonne CO2e avoided (negative: saves money)")
    ax.set_title(f"What moves the cost per tonne avoided{(' by ' + option) if option else ''}")
    fig.tight_layout()
    return fig


def plot_lifecycle_distribution(samples: dict, bins: int = 40):
    """Overlaid histograms of the lifetime cost of each option, from ``coolprop_seasonal.lifecycle_samples``,
    with a line at each option's median."""
    apply_dark_theme()
    palette = [COLORS["evaporator"], COLORS["compressor"], COLORS["condenser"], COLORS["dome"], COLORS["valve"]]
    fig, ax = plt.subplots(figsize=(8, 4.6))
    for i, (name, vals) in enumerate(samples.items()):
        color = palette[i % len(palette)]
        ax.hist(vals, bins=bins, alpha=0.55, color=color, label=str(name))
        ax.axvline(float(np.median(vals)), color=color, lw=1.5)
    ax.set_xlabel("lifetime cost, present value"); ax.set_ylabel("trials")
    ax.set_title("Lifetime cost under uncertainty (lines: medians)")
    ax.legend()
    fig.tight_layout()
    return fig

