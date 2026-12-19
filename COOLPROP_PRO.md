# CoolProp Pro (add-on)

![architecture](architecture.png)

An engineering add-on for [CoolProp](https://github.com/CoolProp/CoolProp). It does not touch the C++ core: it adds cycle analysis, comparison tables and dark-theme plots on top of `CoolProp.PropsSI`.

## What you get

| File | Purpose |
|---|---|
| `coolprop_pro.py` | Vapour-compression and Rankine (with optional reheat) cycles, refrigerant ranking, saturation dome, comparison table, Carnot COP, command line |
| `coolprop_app.py` | Streamlit front end (`streamlit run coolprop_app.py`) |
| `coolprop_plots.py` | Dark-theme T-s and P-h diagrams, Rankine T-s, one-image dashboard, 3D density and COP surfaces, rotating GIFs, `save_all` |
| `CoolProp_Pro_Showcase.ipynb` | Notebook that uses all of the above, sections 1 to 35 (outputs are empty until you run it) |
| `coolprop_seasonal.py` | Seasonal COP and yearly energy by the bin method (0.24.0) |
| `test_pure.py` | Tests of the cycle arithmetic (no CoolProp needed) |
| `test_with_real_coolprop.py` | Physics sanity checks, skipped if CoolProp is not installed |
| `test_smoke_fake_backend.py`, `fake_coolprop.py` | End-to-end plumbing test on a made-up toy fluid |

All files are in one flat folder, so it can be uploaded from a phone without creating sub-folders.

## JSON output (0.54.0, all commands 0.55.0)

Every `coolprop-pro` command except `selfcheck` takes `--json` and print SI-unit results that scripts can read, for example `coolprop-pro tewi --charge 10 --gwp 1430 --leak 0.05 --years 10 --kwh 50000 --grid 0.4 --json | jq .total_kg_co2e`. Values that are not finite are written as `null`.

The Streamlit app's cycle pages also have "Download results (JSON)" and "Download state table (CSV)" buttons (0.56.0).

## Run in Docker (0.54.0)

`docker build -t coolprop-pro . && docker run -p 8501:8501 coolprop-pro` starts the Streamlit app as a non-root user. From the repository root, `docker compose up` starts it together with the Coursera notebooks.

## Install as a package (0.28.0)

```bash
pip install .            # or: pip install -e ".[dev]" while developing
coolprop-pro cycle R134a --te -10 --tc 40
coolprop-seasonal R134a --te -10 --kw 50 --bins 20:2000:0.6,30:3000:0.9
coolprop-export --fluid R134a --out cycle.xlsx
coolprop-verify          # real-CoolProp verification report
```

The folder stays flat (no sub-folders), so it can still be uploaded from a phone; the package just lists the modules. The Streamlit app needs `pip install ".[app]"` and is started with `streamlit run coolprop_app.py` from this folder. `requirements.txt` still works if you prefer not to install anything.

## Quick start

```bash
pip install CoolProp matplotlib pandas numpy
python - <<'PY'
import coolprop_pro as cp
c = cp.vapor_compression_cycle("R134a", 263.15, 313.15, superheat=5, subcool=3)
print(round(c.COP, 2), round(c.COP_carnot, 2))
PY
```

Units are SI throughout (K, Pa, J/kg). `t_evap` and `t_cond` are saturation temperatures in kelvin.

## Seasonal performance (0.24.0)

A plant spends most of the year away from its design point. `coolprop_seasonal.py` runs the cycle once per ambient bin and adds up the year:

```python
import coolprop_seasonal as ss
bins = [(293.15, 2000, 0.6), (303.15, 3000, 0.9), (311.15, 800, 1.0)]   # (ambient K, hours, load)
df = ss.seasonal_performance("R134a", bins, t_evap=263.15, design_kw=50, approach=8,
                             t_cond_min=303.15, cd=0.25, price_per_kwh=0.15)
print(ss.seasonal_report(df))
```

Streamlit: choose "Seasonal performance". Excel/PDF: `python coolprop_export.py --fluid R134a --seasonal-bins 20:2000:0.6,30:3000:0.9 --kw 50 --out year.xlsx`.

Command line: `python coolprop_seasonal.py R134a --te -10 --kw 50 --bins 20:2000:0.6,30:3000:0.9,38:800:1.0 --tcmin 30`.
Use `bins_from_hourly(temps_k, loads)` for bins from a list, or `bins_from_csv("weather.csv", temp_col="temp_C", load_col="load")` for a file with one row per hour (0.30.0). Command line: `python coolprop_seasonal.py R134a --te -10 --kw 50 --weather weather.csv --temp-col temp_C --load-col load`. In the Streamlit Seasonal page, upload the same file in the sidebar and pick its columns (0.31.0). Without a load column every hour counts as full load, which overstates the energy; give a load column for a realistic figure.

Compare refrigerants over the year, with lifetime CO2e (0.26.0):

```python
tab = ss.compare_fluids_seasonal(["R134a", "R32", "R290"], bins, 263.15, 50,
                                 charges={"R134a": 12, "R32": 9, "R290": 4},
                                 grid_kg_co2_per_kwh=0.35, leak_rate_year=0.05, years=15)
```

Command line: `python coolprop_seasonal.py R134a R32 R290 --te -10 --kw 50 --bins 20:2000:0.6,30:3000:0.9 --grid 0.35 --charges R134a:12,R32:9,R290:4`. The Streamlit Seasonal page takes the same inputs (fluids separated by commas).

The table is sorted by seasonal COP and adds GWP, TEWI (t CO2e) and the direct share. The grid factor and charges have no defaults because they depend on your site and design. `seasonal_tewi(df, ...)` does the same for one fluid. Flammable refrigerants (R290) carry safety and charge-limit rules that this table does not consider.

Assumptions (all yours to change): condensing temperature is ambient plus `approach`, held at or above `t_cond_min`; the evaporating temperature is fixed; part-load power is `load * P_full / (1 - cd * (1 - load))`. `cd=0.25` suits on/off equipment, use a small value for variable speed. This is a screening estimate, not an SEER or ESEER rating. Tests: `test_seasonal.py` (toy backend, so they check arithmetic and plumbing, not CO2 or refrigerant numbers).

## Verify your install (0.20.1, updated 0.27.1)

Everything added since 0.16 (cascade, absorption, mixtures, economiser, ejector, charge and TEWI, seasonal performance) was developed without CoolProp available, so it has only been tested against a toy stand-in. Please run this once:

```
pip install CoolProp pytest
python verify_with_coolprop.py
```

It runs the self-check and every real-fluid test, prints a summary and writes `verification_report.md` (environment, pass/fail table, the error text of anything that failed). Exit code 0 means everything passed, 1 means something failed, 2 means CoolProp or pytest is missing. If anything fails, send the report back: the failing check and its numbers are usually enough to tell a wrong assumption from a bug.

## New in 0.20.0

* **Refrigerant charge estimate:** `charge_estimate("R134a", t_evap, t_cond, evaporator_l=3, condenser_l=4, liquid_line_l=1, ...)` multiplies internal volumes (litres) by saturated or subcooled densities and returns the charge per component. The phase fractions (`evap_vapour_fraction=0.75`, `cond_liquid_fraction=0.25`, `receiver_liquid_fraction=0.3`) are rule-of-thumb assumptions, not measurements; oil absorption, accumulators and exchanger geometry are not modelled. Use it to compare designs, not to fill a plant. Command line: `python coolprop_pro.py charge R134a --te -10 --tc 40 --evaporator 3 --condenser 4 --liquid-line 1`.
* **Leakage and TEWI, no CoolProp needed:** `tewi(charge_kg, gwp, leak_rate_year, years, annual_kwh, grid_kg_co2_per_kwh, recovery_eff=0)` returns leakage, end-of-life and electricity CO2e and the direct share. The grid factor has no default on purpose. `gwp100("R134a")` reads the GWP from CoolProp, and the values depend on the assessment report CoolProp uses. Command line: `python coolprop_pro.py tewi --charge 10 --gwp 1430 --leak 0.05 --years 15 --kwh 40000 --grid 0.4 --recovery 0.9`. `plots.plot_tewi_compare` draws stacked bars for several scenarios.
* Notebook section 25 and `selfcheck` (15 checks). This is an engineering estimate, not a regulatory calculation: check the rules that apply to you for leak-check intervals and charge limits.
* Verification status: 65 tests pass on the toy backend, including exact TEWI arithmetic (which needs no CoolProp); the real-fluid charge test and self-check use loose ranges and were written without CoolProp available.

## New in 0.19.0

* **Transcritical CO2 ejector:** `ejector_cycle("CO2", t_evap, t_gc_out, p_gas_cooler=9.0e6)` uses a gas cooler instead of a condenser (the third argument becomes the gas-cooler outlet temperature, `subcool` is ignored) and is compared against `transcritical_cycle`. `optimal_ejector_gas_cooler_pressure("CO2", t_evap, t_gc_out)` scans 1.02 to 2.0 times the critical pressure. Command line: `python coolprop_pro.py ejector CO2 --te -5 --tc 35 --transcritical` (add `--pgc 9` to fix the pressure). Streamlit: tick "Transcritical gas cooler" on the ejector kind. Notebook section 24 and `selfcheck` (14 checks).
* The separator and compressor suction stay subcritical, so the solver raises `ValueError` if the diffuser would have to deliver a pressure above critical.
* Verification status as before: 59 tests pass on the toy backend (the toy fluid has no real supercritical region, so those tests check balances and plumbing, not CO2 numbers); the real-fluid test and the CO2 self-check use loose ranges and were written without CoolProp available.

## New in 0.18.0

* **Ejector expansion cycle:** `ejector_cycle("R134a", t_evap, t_cond, eta_nozzle=0.8, eta_diffuser=0.75)` replaces the expansion valve by an ejector with a liquid-vapour separator. The motive nozzle expands the condenser liquid and entrains evaporator vapour, the diffuser recovers pressure, and the compressor then draws from the separator at that higher pressure. The entrainment ratio is found by bisection so the diffuser outlet matches the separator quality 1/(1+omega); `cop_gain` compares against the same cycle with a valve and `pressure_lift` gives the free compression. `size_plant` adds the compressor mass flow. Command line: `python coolprop_pro.py ejector R134a --te -10 --tc 40 --kw 10`. Also in the Streamlit app, `plot_ejector_ph`, notebook section 23, and `selfcheck` (13 checks).
* Model limits: one-dimensional, suction stream taken at rest, constant nozzle and diffuser efficiencies, constant-pressure mixing at the evaporator pressure, the transcritical variant is described under 0.19.0. The solver raises `ValueError` when no entrainment ratio exists for the conditions.
* The Streamlit app now also charts the injection-pressure scan for the economiser.
* Verification status as for 0.16 and 0.17: 56 tests pass on the toy backend (including the ejector's energy and separator balances); the real-fluid test and the new self-check use loose ranges and were written without CoolProp available.

## New in 0.17.0

* **Closed economiser (subcooler + vapour injection):** `economizer_cycle("R134a", t_evap, t_cond, p_inter, dt_sub=5)` models the scroll-EVI arrangement. This is not the same as `two_stage_cycle`, which is an open flash tank with two compressors: here part of the condenser liquid is throttled, evaporated in a subcooler and injected into the compression. `optimal_economizer_pressure` scans the injection pressure; the result reports COP gain over the same cycle without an economiser and the injected mass ratio, and `size_plant` adds the injection mass flow. Command line: `python coolprop_pro.py economizer R134a --te -30 --tc 40 --kw 10`. Also in the Streamlit app, `plot_economizer_ph`, notebook section 22, and `selfcheck` (12 checks).
* The compression is modelled as two ideal-mixing stages with one isentropic efficiency, so treat the result as a thermodynamic estimate, not a compressor map.
* Verification status as for 0.16: 53 tests pass on the toy backend; the real-fluid test and the new self-check use loose ranges and were written without CoolProp available.

## New in 0.16.0

* **Cascade refrigeration** for very low evaporating temperatures: `cascade_cycle("R23", "R134a", t_evap, t_cond, dt_hx=5)` couples a low and a high loop through a cascade heat exchanger (mass ratio = low-loop condenser heat / high-loop evaporator heat). `optimal_cascade_temperature(...)` scans the cascade temperature and returns the best one plus the COP table. `size_plant` accepts the result and adds the high-loop mass flow. Command line: `python coolprop_pro.py cascade R23 R134a --te -60 --tc 40 --kw 10` (omit `--tint` to optimise it).
* **Absorption chiller, no CoolProp needed:** `absorption_cop_max(t_gen, t_amb, t_evap)` is the reversible three-temperature limit; `absorption_chiller(duty_kw, t_gen, t_amb, t_evap, eta_ii=0.35)` (or `cop=`) returns driving heat and heat rejected. This is a thermodynamic bound scaled by a second-law efficiency, not a LiBr-water property model; the default 0.35 is an assumption, so replace it with your machine's data. Command line: `python coolprop_pro.py absorption --kw 100 --tgen 90 --tamb 30 --te 7`.
* **Zeotropic mixtures with temperature glide:** `mixture_cycle(["R32", "R134a"], [0.3, 0.7], t_evap_dew, t_cond_dew)` uses CoolProp mixture names (`mixture_string` builds them; fractions are mole fractions). Inputs are dew-point temperatures; the result adds `glide_evap`, `glide_cond`, entropic-mean temperatures and the Lorenz COP, which replaces Carnot as the second-law reference. It is a `CycleResult`, so `size_plant`, `exergy_analysis` and `cycle_report` work on it. Command line: `python coolprop_pro.py mixture R32 R134a --x 0.3 0.7 --te 0 --tc 40`.
* `selfcheck` now runs 11 checks (adds a cascade and a mixture check).
* **Notebook:** sections 19-21 of `CoolProp_Pro_Showcase.ipynb` demonstrate the three new cycles (saved unexecuted).
* **App and plots:** the Streamlit app has three new cycle choices (cascade with an automatic cascade-temperature scan, mixture, absorption), and mixtures also get the exergy breakdown. New plots in `coolprop_plots`: `plot_cascade_ph`, `plot_cascade_sweep`, `plot_mixture_glide` (T against h, so the glide is visible), `plot_absorption_flows`.

**Verification status:** the new tests pass on the toy backend and in pure arithmetic (49 tests as of 0.16). They were written without real CoolProp installed, so run `python coolprop_pro.py selfcheck` and `pytest test_with_real_coolprop.py` once on your machine; the two new real-fluid checks use wide plausibility ranges and are the first thing to look at if anything fails.

## New in 0.15.0

The Streamlit app now covers the later features too (`run_cycle` carries the logic; the widget code in `main()` is still only syntax-checked, since Streamlit was not installed where this was built):

* two more kinds: **Engine cycle** (Otto / Diesel / dual, no fluid needed) and **Compare refrigerants** (ranking table plus bar chart);
* **Plant duty (kW)** box for every cycle that supports it, which adds the `size_plant` table;
* **Exergy breakdown** checkbox for refrigeration and transcritical cycles, with the table and bar chart.
* `run_cycle(kind, fluid, duty_kw=..., t0=..., t_cold=..., **params)` returns `result`, plus `sizing`, `exergy` and `exergy_figure` when asked. Unsupported combinations (sizing an engine, exergy of a power cycle) raise a clear `ValueError`.

## New in 0.14.0

* `plot_multi_fluid_surface(["R134a", "R290", "R32"], (t_evap_lo, hi), (t_cond_lo, hi))`: several fluids' COP surfaces in one 3D dark-theme chart, one colour each; unreachable points stay blank. Pass the figure to `animate_rotation(fig, "fluids.gif")` for a rotating GIF.
* `plot_rank_bars(df, "COP")` and `plot_rank_bubble(df)` for `rank_refrigerants` tables; the bubble chart plots COP against volumetric capacity with bubble area ~ GWP100, the classic refrigerant selection picture.

## New in 0.13.0

* `size_plant(result, duty_kw, eta_vol=0.85, eta_motor=0.92, hours_per_year=None, price_per_kwh=None)`: scales any per-kilogram result to a real duty. Refrigeration (normal, IHX, transcritical, two-stage): cooling capacity in, refrigerant mass flow, compressor shaft and electrical power, heat rejected, suction flow and compressor displacement (m3/h) out; with hours and a price it adds yearly kWh and cost at full load (an upper bound, not a seasonal estimate). Power cycles (Rankine, ORC, Brayton): net output in, mass flow, heat input and heat rejected out. Two-stage displacement is NaN, not a guess, because the suction density is not stored.
* Command line: `python coolprop_pro.py cycle R134a --te -10 --tc 40 --kw 10`.

## New in 0.12.0

* **Engine cycles, no CoolProp needed:** `air_standard_cycle(r, t1, p1, rp=1, rc=1)` is the ideal-gas dual cycle (compression ratio `r`, pressure ratio `rp` during constant-volume heat, cutoff ratio `rc` during constant-pressure heat). `rc=1` is Otto, `rp=1` is Diesel. `otto_cycle(r, t1, p1, t_max)` and `diesel_cycle(...)` take the peak temperature instead. Results give efficiency, net work, heat in/out, mean effective pressure and five states. The tests check them against the textbook Otto and Diesel efficiency formulas.
* `plot_air_standard_pv(result)`.
* Command line: `python coolprop_pro.py engine otto --r 9 --tmax 2000`, `engine diesel --r 18 --tmax 1800`, `engine dual --r 16 --rp 1.5 --rc 1.3`.

## New in 0.11.0

* **`python coolprop_pro.py selfcheck`** (or `cp.self_check()`): nine checks against real CoolProp, covering water's critical temperature, first-law closure for every refrigeration cycle, the exergy balance, and textbook plausibility ranges for R134a, CO2, steam (simple, reheat, regenerative), R245fa and air. It prints PASS or FAIL per check and exits 1 if anything fails, so it is the quickest way to confirm the whole package on a machine that has CoolProp, without pytest.
* `default_checks()` lists them; `self_check(checks=[(name, fn), ...])` runs your own. A crash inside a check counts as a failed check, not a crashed run.

## New in 0.10.0

* `coolprop_app.py`: Streamlit front end for every cycle (`pip install streamlit CoolProp`, then `streamlit run coolprop_app.py`). The logic is in `run_cycle(kind, fluid, **params)`, plain Python with SI units, covered by the tests for all six cycle kinds. The widget code in `main()` could not be run here (Streamlit was not installed), so try it once and report anything odd.
* `RankineResult.table()` for all Rankine-type results.
* `requirements.txt` and `CHANGELOG.md` (flat, no subfolders).

## New in 0.9.0

* `orc_cycle(fluid, p_boiler, p_cond, t_turbine_in=None, eta_turbine=0.8, eta_pump=0.7, recup_eff=0.0)`: organic Rankine cycle (R245fa, toluene, pentane, ...) with an optional recuperator that pre-heats the pump outlet with the superheated turbine exhaust. Without it: four states. With it: six states numbered round the loop (1 condenser exit, 2 pump out, 3 recuperator cold exit, 4 turbine in, 5 turbine out, 6 recuperator hot exit), so `plot_rankine_ts` draws it correctly.
* The hot side is never cooled below saturated vapour. A wet fluid such as steam is refused with a clear error, since a recuperator cannot help there.

## New in 0.8.0

* `two_stage_cycle(fluid, t_evap, t_cond, p_inter=None, superheat=0, subcool=0, eta_isentropic=0.7)`: two-stage compression with an open flash tank (economiser). Eight states, flash quality, the single-stage COP for the same duty and `cop_gain`. The first law is checked in the tests. `p_inter` defaults to sqrt(p_evap * p_cond).
* `optimal_intermediate_pressure(fluid, t_evap, t_cond)` scans pressure and returns `(p_best, DataFrame)`.
* `plot_two_stage_ts`.
* Command line: `python coolprop_pro.py twostage R134a --te -30 --tc 40` (omit `--pinter` to optimise).

## New in 0.7.0

* `exergy_analysis(cycle, t0, t_cold=None)`: exergy destruction per component (compressor, condenser or gas cooler, expansion valve, evaporator; valve and heat exchanger are merged when an IHX is used), their shares, the reversible work `w_min` and the exergetic efficiency. Works for the normal, IHX and transcritical cycles. The destructions sum to `w_comp - w_min`, which the tests check. `t_cold` defaults to the evaporating temperature (evaporator then reversible); pass the real cooled-space temperature for a meaningful split.
* `plot_exergy_bars(result)`.
* Command line: `python coolprop_pro.py cycle R134a --te -10 --tc 40 --t0 30 --tcold -5`.

## New in 0.6.0

* `transcritical_cycle(fluid, t_evap, p_gas_cooler, t_gc_out)`: refrigeration with supercritical heat rejection (CO2 and similar). Same four states as the normal cycle, so `plot_cycle_dashboard`, `cycle_path` and `cycle_report` work unchanged. The Carnot reference uses the mean heat-rejection temperature.
* `optimal_gas_cooler_pressure(fluid, t_evap, t_gc_out)` scans pressure (default 1.02 to 2 times critical) and returns `(p_best, DataFrame)`.
* Command line: `python coolprop_pro.py transcritical --te -5 --tgc 35` (omit `--pgc` to optimise).
* The subcritical cycle's error for a too-hot condenser now points to `transcritical_cycle`.

## New in 0.5.0

* `brayton_cycle(fluid, p_low, p_high, t_in, t_turbine_in, eta_comp=0.85, eta_turbine=0.88, regen_eff=0.0)`: gas-turbine cycle with real-fluid properties (Air, CO2, Helium, ...). `regen_eff` adds a regenerator (states 5 and 6). Returns a `BraytonResult`; `brayton_metrics` is the pure-arithmetic core and rejects cycles where the compressor eats the turbine.
* `plot_brayton_ts(fluid, res, dome=False)`; `plot_rankine_ts` gained a `dome` switch.
* Command line: `python coolprop_pro.py brayton --rp 8 --t1 300 --t3 1300 --regen 0.8`.

## New in 0.4.0

* `rankine_regen_cycle(fluid, p_boiler, p_extract, p_cond, t_turbine_in=...)`: Rankine with one open feedwater heater (seven states, extraction fraction in `states[6]["y"]`); `rankine_regen_metrics` is the pure-arithmetic core. `plot_rankine_ts` draws it.
* `sweep_rankine(fluid, "p_boiler", [...], p_cond=..., t_turbine_in=...)`: efficiency, net work and exit quality against one argument.
* `CycleResult.to_dict()` (JSON-ready) and `CycleResult.save_csv(path)`.

## New in 0.3.0

* `vapor_compression_cycle(..., ihx_eff=0.5)`: suction-line heat exchanger. State 1 is the compressor inlet, 3 the valve inlet; states 5 (evaporator exit) and 6 (condenser exit) are added. `cycle_metrics` accepts `h_evap_out` / `h_cond_out` for the same case.
* `cop_heating` on every cycle result (heat-pump COP), shown in `cycle_report`.
* `sweep(fluid, "t_cond", [...], t_evap=263.15)` gives COP, second-law efficiency, pressure ratio and discharge temperature against one parameter; impossible points become NaN. `plot_sweep` draws it.
* `rank_refrigerants(..., ihx_eff=...)` and CLI `--ihx 0.5` for `cycle` and `rank`.

## New in 0.2.0

* `rank_refrigerants([...], t_evap, t_cond)`: same duty for many fluids, sorted by COP, with pressure ratio, discharge temperature, volumetric capacity and GWP. Failed fluids stay in the table with a note.
* `CycleResult` now carries `p_evap`, `p_cond`, `pressure_ratio`, `t_discharge`, `vol_capacity`; `cycle_report(c)` prints them.
* `rankine_cycle(..., p_reheat=...)` adds one reheat (six states); `plot_rankine_ts` draws it.
* Input checks: transcritical condensing temperature, negative superheat/subcool and bad efficiencies raise a clear `ValueError`.
* `plot_cycle_dashboard`, `animate_rotation(fig, "x.gif")` for rotating 3D surfaces, and `save_all(fluid, cycle, outdir, rotate=True)`.
* Command line:

```bash
python coolprop_pro.py cycle R134a --te -10 --tc 40 --superheat 5 --subcool 3
python coolprop_pro.py rank R134a R32 R290 R600a --te -10 --tc 40
python coolprop_pro.py rankine --pb 8 --pc 10 --tin 500 --reheat 1.5
python coolprop_pro.py compare R134a Ammonia CO2
```

## Lifetime cost and downloads (0.36.0)

`coolprop_seasonal.lifecycle_cost(capex, annual_kwh, price_per_kwh, years, discount_rate, maintenance_per_year, price_escalation)` turns the yearly electricity of a seasonal run into a present-value cost (capital now, then energy and maintenance each year, discounted). `payback_years(extra_capex, annual_saving)` gives the simple payback of a dearer, more efficient option. Both are plain arithmetic: no CoolProp needed, and the tests check hand-calculated answers.

```python
import coolprop_seasonal as ss
life = ss.lifecycle_cost(60000, season.attrs["electric_kwh"], 0.2, 15, discount_rate=0.05, maintenance_per_year=1500)
print(life["total_pv"], ss.payback_years(12000, 3000))
```

![Lifetime cost against electricity price and discount rate (illustrative inputs: capital 60 000, 40 000 kWh a year, maintenance 1 500 a year, 15 years)](lifecycle_surface.png)

`plots.plot_lifecycle_surface(...)` draws this surface. The picture above uses made-up inputs to show the shape, not a real plant.

In the Streamlit app, the Seasonal page now has CSV and JSON download buttons, and a lifetime-cost box (enter a capital cost and an electricity price). This is an economic screening: it ignores tax, refrigerant top-ups and end-of-life value.

## Honest status

* The cycle maths and the plot code were tested here against a toy backend (including reheat, ranking and GIF export), and all arithmetic and plumbing tests pass.
* **The numbers from real CoolProp have not been checked in this build**, because CoolProp could not be installed where this was written. Run `pytest` once on your machine: `test_with_real_coolprop.py` checks water's critical point, a plausible R134a COP, a plausible steam-cycle efficiency, the ranking table and that reheat gives drier exhaust steam.
* If a fluid or state is outside CoolProp's range, plots leave a gap (NaN) instead of crashing; cycle functions raise the CoolProp error.

## AI assistance

This add-on was written with AI assistance (Claude). CoolProp's own `AGENTS.md` asks for a `Co-authored-by:` trailer on commits that AI shaped, so keep that if you ever contribute it upstream.

## License

Same as CoolProp (MIT), see the main repository's `LICENSE`.

## Export and live comparison (0.23.0)

Export a cycle and a sweep to Excel or PDF from the command line:

```bash
python coolprop_export.py --fluid R134a --t-evap -10 --t-cond 40 --out cycle.pdf
python coolprop_export.py --fluid R134a --sweep t_cond --values 30,35,40 --out sweep.xlsx
```

The Streamlit app has a "Compare cycle types at one operating point (live)" option. It needs Streamlit, which the test suite does not run.

## Break-even price and sensitivity (0.37.0)

`coolprop_seasonal.breakeven_price(capex_a, kwh_a, capex_b, kwh_b, years, discount_rate, maintenance_a, maintenance_b, price_escalation)` returns the electricity price at which two plants have the same lifetime cost; above it the dearer, more efficient plant B wins. It gives NaN if both use the same energy and a negative number if one option wins at every price.

`lifecycle_sensitivity(...)` and `plots.plot_lifecycle_tornado(...)` show which input moves the lifetime cost most (+-20 % on amounts, +-2 points on rates by default).

![Tornado chart of lifetime cost (illustrative inputs: capital 60 000, 40 000 kWh a year, price 0.20, maintenance 1 500 a year, 5 % discount, 15 years)](lifecycle_tornado.png)

The picture uses made-up inputs. Both functions are plain arithmetic and need no CoolProp.

Command line (0.38.0): `coolprop-seasonal R134a --te -10 --kw 50 --bins 20:2000:0.6,30:3000:0.9 --price 0.2 --capex 60000 --life-years 15 --discount 5 --maint 1500` prints the seasonal table, then the lifetime cost and its three biggest drivers. The app's Seasonal page shows the tornado chart under the lifetime-cost box.

Export (0.40.0): `coolprop-export --fluid R134a --seasonal-bins 20:2000:0.6,30:3000:0.9 --kw 50 --price 0.2 --capex 60000 --life-years 15 --discount 5 --maint 1500 --out plant.xlsx` adds `lifecycle` and `lifecycle sensitivity` sheets (tables in a .pdf).

## Options, payback and return (0.41.0)

`coolprop_seasonal.compare_lifecycle({name: {"capex": ..., "annual_kwh": ..., "maintenance_per_year": ...}}, price_per_kwh, years, discount_rate, price_escalation)` ranks several plants by present-value lifetime cost; `lifecycle_compare_report` prints the ranking and `plots.plot_lifecycle_compare` draws it.

For the dearer, more efficient option, `discounted_payback_years(extra_capex, annual_saving, discount_rate, years, saving_escalation)` gives the payback with discounting (infinity if it never pays back within `years`), and `irr_of_saving(extra_capex, annual_saving, years, saving_escalation)` gives the annual rate of return on the extra capital (negative if the savings never repay it). Notebook section 30 shows all three. Inputs are your own estimates: this is a screening, not a quote.

## Is the dearer plant worth it? (0.42.0)

`coolprop-lifecycle` needs no CoolProp. Take each plant's kWh per year from a seasonal run (`coolprop-seasonal` prints it, or use `--json`), then:

```bash
coolprop-lifecycle --price 0.2 --years 15 --discount 5 --escalation 2 \
  --option standard:60000:88919:1500 --option efficient:75000:62243:1800
```

It ranks the options by lifetime cost, then compares each with the one with the least capital: extra capital, discounted payback, annual return and NPV. The same tables come from `coolprop_seasonal.compare_investments(options, ...)`. Prices, capital costs and rates are your own estimates: this is a screening, not a quote.

App and export (0.43.0): the Streamlit app has a "Compare plant options" page (the same inputs as `coolprop-lifecycle`). `coolprop-export --price 0.2 --option standard:60000:88919:1500 --option efficient:75000:62243:1800 --out plants.xlsx` adds `options` and `investment` sheets (tables in a .pdf), next to the cycle sheets.

## Carbon and the cost of avoiding it (0.45.0)

Add `--grid` (kg CO2 per kWh) to `coolprop-lifecycle` and it also prints each option's lifetime carbon footprint and what each tonne avoided costs against the option with the least capital:

```bash
coolprop-lifecycle --price 0.2 --years 15 --grid 0.4 --grid-decline 3 --carbon-price 50 \
  --option standard:60000:100000 --option efficient:75000:70000 \
  --refrigerant standard:10:1430 --refrigerant efficient:8:675
```

`--refrigerant NAME:CHARGE_KG:GWP[:LEAK_PCT]` sets an option's refrigerant, `--embodied NAME:TONNES` its manufacturing footprint, `--leak` the default leak rate. In Python: `option_emissions`, `abatement_cost` (a `carbon_price_per_t` also says which option is cheapest once carbon is priced), `emissions_report`, `abatement_report` and `plots.plot_emissions`. The inputs are screening assumptions, not an audit.

App and export (0.46.0): the "Compare plant options" page has an "Add carbon (CO2e) footprint" box, and `coolprop-export ... --option ... --price 0.2 --grid 0.4 --refrigerant standard:10:1430 --carbon-price 50 --out plants.xlsx` adds `emissions` and `abatement` sheets.

Carbon can be priced inside the Monte Carlo too (0.47.0): `simulate_lifecycle(..., grid_kg_co2_per_kwh=0.4, carbon_price_per_t=50, carbon_spread=0.5)`, or `coolprop-lifecycle ... --grid 0.4 --carbon-price 50 --simulate 5000`. Each trial draws one carbon price shared by all options and multiplies it by that option's footprint in the trial. Notebook sections 32 and 33 show it.

Which inputs matter most (0.48.0): `abatement_sensitivity(options, 'efficient', price, years, grid, ...)` moves one input at a time and returns the signed cost per tonne avoided (negative: it saves money as well as carbon), largest swing first; `plots.plot_abatement_tornado(rows)` draws it, and `coolprop-lifecycle ... --grid 0.4 --sensitivity` prints it for every option except the baseline. Notebook section 34. App and export (0.49.0): a "Show what moves the cost per tonne avoided" box on the options page, and `coolprop-export ... --grid 0.4 --sensitivity` adds a `sensitivity` sheet.

Where the cheapest plant changes (0.50.0): `carbon_crossovers(options, price, years, grid, ...)` gives the exact carbon prices above which a cleaner, dearer plant becomes the cheapest overall; `coolprop-lifecycle ... --grid 0.4 --carbon-crossovers` prints them. No rows means one plant wins at every carbon price. App and export (0.51.0): a "Show the carbon price at which the cheapest plant changes" box on the options page (with a cost-against-carbon-price chart from `plots.plot_carbon_lines`, 0.53.0), and `coolprop-export ... --grid 0.4 --carbon-crossovers` adds a `carbon crossovers` sheet.

## How sure is the winner? (0.44.0)

Prices, quotes and energy use are uncertain, so `coolprop_seasonal.simulate_lifecycle(options, price_per_kwh, years, discount_rate, price_escalation, price_spread=0.3, kwh_spread=0.1, capex_spread=0.1, rate_points=0.02, n=5000, seed=0)` runs a Monte Carlo of the lifetime cost. Each trial draws one electricity price, discount rate and price rise shared by every option, plus a capital and an energy figure for each option on its own. The table gives each option's mean, 10th, 50th and 90th percentile and `prob_best`, the share of trials in which it is the cheapest. `plots.plot_lifecycle_distribution(lifecycle_samples(...))` draws the spread. On the command line add `--simulate 5000 --seed 1` to `coolprop-lifecycle`; the app's "Compare plant options" page has a trials box.

The spreads are your assumptions, and maintenance is not varied. The simulation shows how much the answer depends on the inputs; it does not make them better.
