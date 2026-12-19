# Changelog

## 0.56.0
Download buttons on the app's cycle pages. `coolprop_app.result_downloads(res)` turns a `run_cycle` result into bytes: a JSON file (title, the metrics as shown, the result's numbers in SI units with non-finite values as `null`, and the plant sizing and exergetic efficiency when they were asked for) and, when the page has a state table, a CSV of it. `main()` shows "Download results (JSON)" and "Download state table (CSV)" under the table. The numbers come from the same helpers as the 0.54.0 and 0.55.0 `--json` output. 3 tests in the new `test_app_downloads.py` (seven kinds of cycle, sizing and exergy, NaN to null). No change to any calculation. Run here on the toy backend with a small stand-in for pytest (pytest, CoolProp and Streamlit could not be installed): the new tests, `test_cli_json` and `test_packaging` passed. The two `st.download_button` calls in `main()` were not run, and the real-CoolProp tests were not run.

## 0.55.0
`--json` now covers every `coolprop-pro` command except `selfcheck`: `transcritical`, `twostage`, `economizer`, `ejector`, `charge`, `cascade`, `absorption`, `mixture`, `engine` and `compare` join `cycle`, `rank`, `rankine`, `brayton` and `tewi` (0.54.0). Result objects are written by one helper, `coolprop_pro._result_dict`, which keeps their scalar fields (tables and state dictionaries are left out; `charge` and `compare` give a list of rows). The lines that name an optimised pressure or temperature are not printed with `--json`; the value is in the object instead (`p_gas_cooler`, `t_cascade`), so the output always parses. Text output is unchanged. 2 tests added to `test_cli_json.py` (every command parses as strict JSON, and values agree with the Python functions). No change to any calculation. Run here on the toy backend with a small stand-in for pytest (pytest and CoolProp could not be installed): the new tests and `test_pure`, `test_packaging` and `test_carbon` passed; real-CoolProp tests were not run, so the JSON from real fluids is untested.

## 0.54.0
`--json` for more of the command line. `coolprop-pro rank`, `rankine`, `brayton` and `tewi` now accept `--json` and print the result in SI units (a list of rows for `rank`, one object for the rest), as `cycle` already did. Non-finite numbers become `null`, so the output is always valid JSON (`coolprop_pro._json_clean`, `_print_json`). Without the flag the text output is unchanged. `coolprop_pro` now imports `math` at module level. 5 tests in the new `test_cli_json.py` (shape, agreement with the Python functions, helper clean-up, unchanged text output). Packaging: `pyproject.toml` gains classifiers, keywords and an `all` extra; CI gets least-privilege permissions, cancelled superseded runs, timeouts and pip caching. A `Dockerfile` for the Streamlit app is new. No change to any calculation. Run here on the toy backend with a small stand-in for pytest (pytest and CoolProp could not be installed): `test_cli_json`, `test_pure`, `test_packaging`, `test_carbon`, `test_breakeven`, `test_investment`, `test_simulation`, `test_compare_investments` and `test_carbon_crossovers` passed; tests that need `tmp_path`, the real-CoolProp tests, the Streamlit widgets, the new Dockerfile and the workflow changes were not run.

## 0.53.0
A chart for the carbon crossovers. `coolprop_plots.plot_carbon_lines(options, price, years, grid, max_price=None, ...)` draws each option's lifetime cost against the carbon price as a straight line, the cheapest envelope thicker, and a dashed vertical line at every price where the cheapest plant changes (from `carbon_crossovers`); the range defaults to twice the last switch, or 100 when there is none. The app's carbon-crossover box shows it (`options_view(..., crossovers=True)` returns `cross_figure`, caller closes it), and notebook section 35 draws it. 1 test added to `test_carbon_crossovers.py`, and `test_options_view_with_crossovers` checks the figure. No change to any calculation. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): the carbon tests and the notebook test passed; the Streamlit widgets and the real-CoolProp tests were not run.

## 0.52.0
`CoolProp_Pro_Showcase.ipynb`: section 35 (the carbon price at which the cheapest plant changes, from `ss.carbon_crossovers`, checked against `ss.abatement_cost` just below and just above the switch), saved unexecuted like the rest. It uses an electricity price of 0.05, because at the 0.2 used in the earlier sections the efficient plant already wins at every carbon price and the table is empty. The notebook test in `test_seasonal.py` now also runs section 35 and checks that the switch points are found. No change to any calculation. Run here on the toy backend (the test function was called directly, with a small stand-in for pytest's `monkeypatch`, since pytest could not be installed): it passed; the real-CoolProp tests were not run.

## 0.51.0
The 0.50.0 carbon crossovers reach the app and the export (no new calculation). App: the carbon box on "Compare plant options" gets "Show the carbon price at which the cheapest plant changes", which shows the `carbon_crossovers` table (or says which plant is cheapest at every carbon price); `coolprop_app.options_view(..., crossovers=True)` returns `crossovers` and adds the text to `report` (needs `grid`). Export: `coolprop-export --option ... --price 0.2 --grid 0.4 --carbon-crossovers --out plants.xlsx` adds a `carbon crossovers` sheet (.xlsx) or table (.pdf), one row per switch; `coolprop_export.option_tables(..., crossovers=True)`. With no switch (one plant wins at every carbon price) no sheet is made. `--carbon-crossovers` needs `--grid`. Without the flag nothing changes. 3 tests added to `test_carbon_app_export.py`. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed; this time it also covered `tmp_path` and `capsys` tests): every test file passed except the ones that need real CoolProp, `test_lifecycle.py` (it needs pytest fixtures the stand-in lacks) and the files not listed here; the Streamlit widgets were not run.

## 0.50.0
At what carbon price does the cheapest plant change? `coolprop_seasonal.carbon_crossovers(options, price, years, grid, ...)` returns the exact switch points: each option's cost with carbon is a straight line (`total_pv + carbon_price * total_t`), so the winner changes only where the lowest line changes, and no price sweep is needed. One row per switch (`price_per_t`, `from_option`, `to_option`) in rising price order; `attrs` hold `cheapest_at_zero` and `cheapest_at_high`. No rows means one option is cheapest at every carbon price. `carbon_crossovers_report` prints it, and `coolprop-lifecycle ... --grid 0.4 --carbon-crossovers` (also in `--json` as `carbon_crossovers`) uses it; the flag needs `--grid`. For two options the switch price equals `abatement_cost`'s cost per tonne avoided (a test checks it). 7 tests in `test_carbon_crossovers.py` (hand-calculated, a brute-force sweep over carbon prices for three options, the command line). No change to any existing calculation. Not yet in the app, export or notebook. The grid factor, GWPs, leak rates and costs are your assumptions. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): the new tests passed; the real-CoolProp tests and the Streamlit widgets were not run.

## 0.49.0
The 0.48.0 sensitivity ranking reaches the app and the export (no new calculation). App: the carbon box on "Compare plant options" gets "Show what moves the cost per tonne avoided", which draws a tornado chart for every plant except the one with the least capital; `coolprop_app.options_view(..., sensitivity=True)` returns `sensitivity` and `sens_figures` (caller closes them) and adds the text to `report`. Export: `coolprop-export --option ... --price 0.2 --grid 0.4 --sensitivity --out plants.xlsx` adds a `sensitivity` sheet (.xlsx) or table (.pdf) with one block of rows per option (input, low and high input, cost per tonne at each end, swing, `avoids_nothing`); `coolprop_export.option_tables(..., sensitivity=True)`. `--sensitivity` needs `--grid`; with a single plant there is nothing to compare and no sheet is made. Without the flag nothing changes. 3 tests added to `test_carbon_app_export.py`. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): every test file passed except `test_verify_script_reports_failures_cleanly` (it needs pytest's `importorskip` and fails the same way on the 0.44.0 code) and the files that need real CoolProp; the Streamlit widgets were not run.

## 0.48.0
What moves the cost of avoiding carbon. `coolprop_seasonal.abatement_sensitivity(options, option, price, years, grid, ...)` changes one input at a time and reports the signed cost per tonne avoided by `option` against the option with the least capital (negative: it saves money as well as carbon). Inputs: electricity price, grid factor, the option's and the baseline's capital and energy use, refrigerant GWP and leak rate (+-20 %), discount rate, price escalation and grid decline (+-2 points). Rows come largest swing first; a swing that leaves the option avoiding no carbon is flagged (`avoids_nothing`, NaN value) and sorts first instead of being given a number. `abatement_sensitivity_report`, `coolprop_plots.plot_abatement_tornado`, and `coolprop-lifecycle ... --grid G --sensitivity` (also in `--json` as `abatement_sensitivity`; needs `--grid`). Notebook section 34, saved unexecuted; the notebook test runs it. 5 tests in `test_carbon.py` (electricity-price swing recomputed by hand, sorting and completeness, flagged rows, validation and chart, command line). No change to any existing calculation. Not yet in the app or export. The swings are your assumptions; the ranking says which inputs to pin down first, not what the answer is. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): every test file passed except `test_verify_script_reports_failures_cleanly` (it needs pytest's `importorskip` and fails the same way on the 0.44.0 code) and the files that need real CoolProp; the Streamlit widgets were not run.

## 0.47.0
Carbon in the Monte Carlo, and the notebook. `lifecycle_samples` / `simulate_lifecycle` take `grid_kg_co2_per_kwh`, `carbon_price_per_t`, `carbon_spread` (default 0.5, +-50 %), `grid_decline`, `leak_rate_year` and `recovery_eff`: each trial then draws one carbon price shared by all options and adds it times the option's footprint in that trial (its drawn energy use through the grid factor, plus refrigerant and embodied tonnes as in `option_emissions`). Carbon is not discounted, as in `abatement_cost`. The carbon draws come after all the others, so a run without carbon gives exactly the numbers it gave before (a test checks this). `coolprop-lifecycle --simulate N --grid G --carbon-price P [--carbon-spread F]` and the app's "Compare plant options" page (Monte Carlo trials box plus the carbon box) use it. Notebook sections 32 (emissions, cost per tonne avoided, chart) and 33 (winner under uncertainty with carbon priced), saved unexecuted; the notebook test runs both. 4 tests added to `test_carbon.py` (hand-calculated cost with no uncertainty, unchanged runs without carbon, repeatable seeds, a carbon price raising the other option's chance of winning). No change to any existing calculation. The spreads, grid factor, GWPs and carbon price are your assumptions. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): every test file passed except `test_verify_script_reports_failures_cleanly` (it needs pytest's `importorskip`, and fails the same way on the 0.44.0 code) and the files that need real CoolProp; the Streamlit widgets were not run.

## 0.46.0
Carbon reaches the app and the export (the 0.45.0 tools, no new calculation). App: the "Compare plant options" page gets an "Add carbon (CO2e) footprint" box (grid kg CO2 per kWh, grid getting cleaner, carbon price, default leak rate, one `name:charge kg:GWP[:leak %]` line per plant) and shows the footprint chart and table and the cost of avoiding carbon; built on `coolprop_app.options_view(..., grid=, grid_decline_pct=, carbon_price=, refrigerants_text=, leak_pct=)`, which returns `emissions`, `abatement` and `emis_figure`. Export: `coolprop-export --option ... --price 0.2 --grid 0.4 [--grid-decline 3 --refrigerant NAME:KG:GWP[:LEAK%] --leak 5 --carbon-price 50]` adds `emissions` and `abatement` sheets (.xlsx) or tables (.pdf); `coolprop_export.option_tables` takes the same inputs. Without `--grid` nothing changes. `test_carbon_app_export.py` (5 tests). Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): 77 tests in the files that need no CoolProp passed, including `tmp_path` and `capsys` tests; `test_seasonal.py`, `test_smoke_fake_backend.py` and `test_coverage_gaps.py` gave the same results as before the change (the stand-in cannot run their fixtures); the Streamlit widgets and the real-CoolProp tests were not run.

## 0.45.0
Carbon next to cost. `coolprop_seasonal.option_emissions` gives each plant option's lifetime tonnes CO2e: electricity (with an optional yearly fall of the grid factor), refrigerant (leakage every year plus the unrecovered charge at end of life, the same terms as `coolprop_pro.tewi`, which a test checks) and an optional embodied figure. `abatement_cost` compares each option with the one with the least capital: extra lifetime cost, tonnes avoided and the cost per tonne avoided (0 when the option is cheaper and cleaner, NaN when it avoids nothing), and, with `carbon_price_per_t`, a total that includes carbon and which option is cheapest then. `emissions_report`, `abatement_report`, `parse_refrigerants` and `coolprop_plots.plot_emissions` (stacked bars). `coolprop-lifecycle` gains `--grid KG --grid-decline PCT --refrigerant NAME:KG:GWP[:LEAK_PCT] --embodied NAME:TONNES --leak PCT --carbon-price P`; the new flags need `--grid`, and without them the output is unchanged. `--json` adds `emissions` and `abatement`. `test_carbon.py` (11 tests, hand-calculated answers). No change to any existing calculation. Not yet in the app, export or notebook. The grid factor, GWPs, leak rates and carbon price are your assumptions. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): all of `test_carbon.py` passed, and the other test files gave the same results as before the change; tests that need pytest's `tmp_path`, `monkeypatch` or fixtures, and the real-CoolProp tests, could not be run by the stand-in.

## 0.44.0
Lifetime cost under uncertainty (Monte Carlo). `coolprop_seasonal.lifecycle_samples` draws, per trial, one electricity price, discount rate and price rise shared by all options plus a capital and an energy figure for each option on its own (triangular factors; the spreads are your assumptions; `seed` makes runs repeat); `simulate_lifecycle` summarises it (mean, 10th, 50th and 90th percentile, and `prob_best`, how often each option is cheapest); `simulation_report`; `coolprop_plots.plot_lifecycle_distribution` (overlaid histograms). `coolprop-lifecycle` gains `--simulate N --seed S --price-spread --kwh-spread --capex-spread --rate-points` and puts the simulation in `--json`. The app's "Compare plant options" page gains a Monte Carlo trials box (`options_view(..., simulate=N, seed=S)`). Notebook section 31, saved unexecuted. `test_simulation.py` (9 tests: exact agreement with zero spread, repeatable seeds, means near nominal, `prob_best` far above and below the break-even price and a toss-up at it, shared price moves all options together); one test added to `test_options_app_export.py`. No change to any existing calculation. Maintenance is not varied. With the placeholder inputs in sections 30 and 31 the efficient option is cheapest in every trial: that says the example's inputs are far from a tie, not that real plants are. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): every test file except `test_with_real_coolprop.py` passed (it needs CoolProp). The Streamlit widgets are untested.

## 0.43.0
Option comparison reaches the app and the export. App: new page "Compare plant options" (one plant per line, `name:capex:kWh per year[:maintenance]`, price, years, discount, price rise) showing the ranking chart, the lifetime-cost table and each option against the one with the least capital; built on the plain-Python `coolprop_app.options_view`. Export: `coolprop-export ... --price 0.2 --option standard:60000:88919:1500 --option efficient:75000:62243:1800 [--life-years 15 --discount 5 --escalation 2]` adds `options` and `investment` sheets (.xlsx) or tables (.pdf); new `coolprop_export.option_tables`. `test_options_app_export.py` (5 tests); the smoke test's list of app pages now skips `options` as it does `seasonal`. No change to any calculation. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): every test file except `test_with_real_coolprop.py` passed (it needs CoolProp), and an end-to-end export with options was written as .xlsx and .pdf. The Streamlit page itself needs Streamlit and is untested.

## 0.42.0
Is the dearer plant worth it? `coolprop_seasonal.compare_investments(options, price_per_kwh, years, discount_rate, price_escalation)` compares every option with the one with the least capital: extra capital, year-1 saving, total saving, NPV, discounted payback and IRR (energy savings escalate with the price, maintenance savings stay flat); `investment_report` prints it. New command `coolprop-lifecycle` (`coolprop_seasonal:lifecycle_main`, needs no CoolProp): `--option name:capex:kwh[:maintenance]` repeated, `--price`, `--years`, `--discount`, `--escalation`, `--json`; new `parse_options`. `pyproject.toml` lists the new command and the CI workflow checks that it starts. `test_compare_investments.py` (7 tests, hand-calculated answers, consistency with `discounted_payback_years` and `irr_of_saving`). No change to any existing calculation. Not yet in the app or export. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed); the Streamlit widgets and the real-CoolProp tests were not run.

## 0.41.0
Investment features for the lifetime-cost tools, all plain arithmetic in `coolprop_seasonal.py`: `discounted_payback_years` (when discounted savings repay the extra capital, interpolated inside the year; infinity if never), `irr_of_saving` (annual rate of return on the extra capital, by bisection), `compare_lifecycle` (rank several named options by present-value lifetime cost, with `vs_best` and `rank`) and `lifecycle_compare_report`; `coolprop_plots.plot_lifecycle_compare` (stacked bars of capital, energy and maintenance). Notebook section 30 (three options, payback, return), saved unexecuted; the notebook test also runs it. `test_investment.py` (8 tests, hand-calculated answers, including that the IRR is the rate at which the payback equals the horizon). No change to any existing calculation. Not yet in the app, command line or export. Run here on the toy backend with a small stand-in for pytest (pytest could not be installed): every test file except `test_with_real_coolprop.py` passed (it needs CoolProp); the Streamlit widgets are untested.

## 0.40.0
Lifetime cost in the export. `coolprop_export.lifecycle_tables` builds a present-value table and a sensitivity table from a single-fluid seasonal table; `coolprop-export ... --seasonal-bins ... --kw ... --price 0.2 --capex 60000 [--life-years 15 --discount 5 --maint 1500]` adds them as `lifecycle` and `lifecycle sensitivity` sheets (.xlsx) or tables (.pdf). `--capex` needs `--seasonal-bins` and `--price`. `--price` now also fills the seasonal sheet's cost figure. `test_export_lifecycle.py` (4 tests). No change to any calculation. Checked here with the toy backend, not real CoolProp. Tests were run with a small stand-in for pytest (not installable here); the `capsys` check of the argument errors was confirmed by hand (exit code 2 and message), and `test_seasonal.py`, `test_coverage_gaps.py` and the other existing tests were not re-run.

## 0.39.0
`CoolProp_Pro_Showcase.ipynb`: section 29 (break-even electricity price between two options, the three biggest cost drivers and the tornado chart), saved unexecuted like the rest. No existing cell changed. The notebook test in `test_seasonal.py` now also runs section 29 on the toy backend and checks that a break-even price is found. No change to any calculation. The section's cells and the notebook checks (cell ids unique, every code cell compiles, sections 26 to 29 run) were run by hand on the toy backend because pytest is not installed here; `test_seasonal.py` itself was not run.

## 0.38.0
The 0.37.0 lifetime-cost tools reach the command line and the app. `coolprop-seasonal R134a ... --price 0.2 --capex 60000 [--life-years 15 --discount 5 --maint 1500]` appends the present-value lifetime cost and its three biggest drivers (new `coolprop_seasonal.lifecycle_report`); `--capex` needs `--price`, one fluid and no `--grid`, and is ignored with `--json`. The app's lifetime-cost box shows the tornado chart (new `coolprop_app.lifecycle_tornado_view`). `test_lifecycle_wiring.py` (4 tests). No change to any calculation. Not run here: the Streamlit widgets, and the CLI end to end with real CoolProp (not installed here; only the argument checks were run). Tests were run with a small stand-in for pytest (not installable here), so `capsys` test `test_cli_rejects_capex_without_price_and_with_several_fluids` was checked by hand instead.

## 0.37.0
Lifetime-cost decisions. `coolprop_seasonal.breakeven_price` (the electricity price at which a cheaper, thirstier plant and a dearer, more efficient one cost the same over their life; exact, because cost is linear in price), `lifecycle_sensitivity` (one-at-a-time swings of capital, energy, price, maintenance, discount rate and price escalation, largest first) and `coolprop_plots.plot_lifecycle_tornado` (dark-theme tornado chart); `lifecycle_tornado.png`. `test_breakeven.py` (6 tests, hand-calculated answers, no CoolProp). Plain arithmetic: no change to any existing calculation. The app, command line and notebook do not use these yet. The new tests were run with a small stand-in for pytest because pytest could not be installed here; `test_lifecycle.py` and the other existing tests were not re-run.

## 0.36.0
Lifetime cost. `coolprop_seasonal.lifecycle_cost` (present value of capital, energy and maintenance, with discount rate and price escalation) and `payback_years`; `coolprop_plots.plot_lifecycle_surface` (3D surface of lifetime cost against electricity price and discount rate); `lifecycle_surface.png`. App: Seasonal page gets CSV and JSON download buttons and a lifetime-cost box, built on new plain-Python helpers `table_downloads` and `lifecycle_view`. Notebook section 28. `test_lifecycle.py` (7 tests, hand-calculated answers) and the notebook test now covers section 28. The Streamlit widgets themselves need Streamlit and are untested here. No change to any existing calculation.

## 0.35.0
`coolprop-seasonal ... --json` prints the seasonal table (single fluid) or the ranking (several fluids) as JSON: `{"summary": ..., "rows": [...]}`, NaN as null. New `coolprop_seasonal.table_to_json`. One test added. No change to any calculation.

## 0.34.0
`coolprop_pro.cycle_to_dict(cycle)` returns the vapour-compression results as a plain dict in SI units (NaN becomes `None`), and `coolprop-pro cycle ... --json` prints it as JSON for scripts and spreadsheets. One test added. No change to any calculation.

## 0.33.0
`--version` on `coolprop-pro`, `coolprop-seasonal` and `coolprop-export` prints `coolprop-pro <version>`; a test covers all three. No change to any calculation. The root repository now holds the CI workflow for `coursera-ml` (see the root README).

## 0.32.0
Tests only. `test_coverage_gaps.py` adds direct tests for helpers that were only exercised indirectly: `cycle_path` (four connected processes), `apply_dark_theme`, `plots.save_all` (three PNGs), `cycle_summary`, `write_excel` (sheet-name cleaning) and `write_pdf` (markup characters in the title). No behaviour change. A scan for unused imports found nothing to remove.

## 0.31.0
The Streamlit Seasonal page accepts a weather CSV upload (choose the temperature column, unit, optional load column, hours per row and bin width); it replaces the typed bins. New `coolprop_seasonal.csv_columns`, `bins_from_csv` now accepts open files and uploads and can read the same one twice, and `seasonal_view(..., bins=)` takes ready-made bins. One test added; the upload widgets themselves need Streamlit and are untested here.

## 0.30.0
`coolprop_seasonal.bins_from_csv(path, temp_col, load_col, width, unit, hours_per_row)` reads a weather file (C, K or F, optional 0-1 load column) into bins, and the command line takes `--weather file.csv` (with `--temp-col`, `--temp-unit`, `--load-col`, `--width`, `--hours-per-row`) instead of `--bins`. Rows without a temperature are dropped; a missing file or column gives a clear error. Three tests added.

## 0.29.0
`CoolProp_Pro_Showcase.ipynb`: section 26 (seasonal performance by the bin method) and section 27 (refrigerants over the year with TEWI from the bin-method energy), saved unexecuted like the rest. A test runs both new cells on the toy backend and checks that every code cell compiles and cell ids are unique.

## 0.28.0
Installable package. `pyproject.toml` (flat layout, no sub-folders, version read from `coolprop_pro.__version__`) gives `pip install .` and four commands: `coolprop-pro`, `coolprop-seasonal`, `coolprop-export`, `coolprop-verify`. Extras: `.[app]` (Streamlit), `.[dev]` (pytest, Streamlit). `test_packaging.py` keeps the module list, console scripts, version line and dependency list in step with the code. The CI workflow installs the package with `pip install -e ".[dev]"` and checks the commands start. Built and inspected as a wheel offline; installing from PyPI-style indexes was not tried. `requirements.txt` still works as before.

## 0.27.1
Verification only, no behaviour change. `test_with_real_coolprop.py` gains two real-fluid checks for the seasonal code (seasonal COP bounded by the bin COPs, hotter bins give lower COP, cycling loss lowers the seasonal COP; multi-fluid table with CO2 failing cleanly at hot bins and the low-GWP fluid winning TEWI at a zero grid factor). They were written without CoolProp available, so `python verify_with_coolprop.py` is where they run for the first time; the plumbing was dry-run on the toy backend.

## 0.27.0
Multi-refrigerant seasonal comparison and TEWI reach the command line and the app. `coolprop_seasonal.py`: several fluids on the command line give a ranking, `--grid` and `--charges` add TEWI (`--leak`, `--years`, `--recovery`); new `parse_charges` and `comparison_report`. `coolprop_app.py`: the Seasonal page accepts comma-separated fluids, charges and a grid factor. Two tests added.

## 0.26.0
`coolprop_seasonal.py`: `seasonal_tewi(df, charge_kg, gwp, leak_rate_year, years, grid_kg_co2_per_kwh)` feeds the bin-method yearly electricity into `tewi`, and `compare_fluids_seasonal(fluids, bins, t_evap, design_kw, ...)` ranks refrigerants by seasonal COP, with optional TEWI columns (give `charges={fluid: kg}` and `grid_kg_co2_per_kwh`). Failed fluids become NaN rows with the reason in `note`. Three tests added. Charges and leak rates are your inputs, not model outputs; compare designs with `charge_estimate` if you need a charge.

## 0.25.0
Seasonal performance reaches the app and the export. `coolprop_app.py`: new "Seasonal performance" page built on `seasonal_view()` and `parse_bins()` (bins typed as `ambientC:hours:load`). `coolprop_export.py`: `--seasonal-bins ... --kw ...` adds a `seasonal` sheet to the .xlsx or a table to the .pdf. Two tests added.

## 0.24.0
`coolprop_seasonal.py` (new): bin-method seasonal performance. `seasonal_performance(fluid, bins, t_evap, design_kw, approach=, t_cond_min=, cd=, price_per_kwh=)` runs the vapour-compression cycle per ambient bin (condensing temperature = ambient + approach, optional head-pressure floor), applies a cycling degradation factor at part load and returns a per-bin table plus seasonal COP, yearly kWh and cost. Also `bins_from_hourly`, `seasonal_report`, `plot_seasonal` and a command line (`python coolprop_seasonal.py R134a --te -10 --kw 50 --bins 20:2000:0.6,30:3000:0.9`). Seven tests added in `test_seasonal.py`. A screening estimate under stated assumptions, not a rating-standard (SEER / ESEER) calculation.
Repository: `requirements-dev.txt`, a GitHub Actions workflow that runs the toy-backend tests (no CoolProp needed), root README version corrected.

## 0.23.0
`coolprop_export.py` (new): export a vapour-compression cycle and sweeps to `.xlsx` (sheets for the summary, report and each sweep) or `.pdf` (report text and tables). Command line: `python coolprop_export.py --fluid R134a --sweep t_cond --values 30,35,40 --out sweep.xlsx`. Sweep temperatures are written in C.
`coolprop_app.py`: new "Compare cycle types at one operating point (live)" option, built on `compare_cycles` through `compare_view()`, which returns the table, a COP bar chart and a feasibility title. Streamlit widgets are a thin layer on top of it.
Requirements: openpyxl and reportlab added. Tests added for export formats, the command line and the comparison view.
Not done: a compressor-map option for the economiser and ejector, because it needs manufacturer map data.

## 0.22.0
`economizer_cycle` takes `eta_stage1=` and `eta_stage2=` (default: the single `eta_isentropic`, so results are unchanged). `EjectorResult` gains `nozzle_loss` and `diffuser_loss` (J per kg motive flow); `coolprop_compare.ejector_loss_table` shows them. New `economizer_efficiency_grid` and `ejector_efficiency_grid` sweep the efficiency assumptions. Three tests added. These are model-parameter additions, not validated against real compressors or ejectors.

## 0.21.0
`coolprop_compare.py` (new): `sweep_cycle(kind, fluid, param, values, **kw)` for vapour compression, two-stage, economiser, ejector and cascade (cascade takes `fluid=(low, high)`); `compare_cycles(fluid, t_evap, t_cond, cascade_low=)` side-by-side table with COP gain over vapour compression; `comparison_report` text output. Six tests added.

## 0.20.1
`verify_with_coolprop.py`: runs the self-check and all real-fluid tests and writes `verification_report.md` (exit code 0 pass, 1 fail, 2 CoolProp or pytest missing); two tests for it.

## 0.20.0
`charge_estimate`, `ChargeResult`, `gwp100`, `tewi`, `TEWIResult`; `charge` and `tewi` commands; `plot_tewi_compare`; notebook section 25; `selfcheck` grows to 15 checks.

## 0.19.0
`ejector_cycle(..., p_gas_cooler=)` transcritical mode, `optimal_ejector_gas_cooler_pressure`; `--transcritical/--pgc` on the `ejector` command; app option; notebook section 24; `selfcheck` grows to 14 checks.

## 0.18.0
`ejector_cycle`, `EjectorResult` (ejector with separator, entrainment ratio solved by bisection); `size_plant` support; `ejector` command; app kind; `plot_ejector_ph`; notebook section 23; `selfcheck` grows to 13 checks; app charts the economiser pressure scan.

## 0.17.0
`economizer_cycle`, `optimal_economizer_pressure`, `EconomizerResult` (closed economiser with vapour injection); `size_plant` support; `economizer` command; app kind; `plot_economizer_ph`; notebook section 22; `selfcheck` grows to 12 checks.

## 0.16.0
`cascade_cycle`, `optimal_cascade_temperature`; `absorption_chiller`, `absorption_cop_max`; `mixture_cycle`, `mixture_string` (zeotropic glide, Lorenz COP); `size_plant` supports cascades; `cascade`, `absorption`, `mixture` commands; `selfcheck` grows to 11 checks. Streamlit app: cascade, mixture and absorption kinds (mixture supports exergy). Notebook sections 19-21. Housekeeping: removed unused imports, added edge-case tests (49 total). Plots: `plot_cascade_ph`, `plot_cascade_sweep`, `plot_mixture_glide`, `plot_absorption_flows`.

## 0.15.0
App: engine and ranking kinds, plant sizing and exergy options; `run_cycle` returns the result object.

## 0.14.0
Multi-fluid 3D COP chart, ranking bar and bubble plots.

## 0.13.0
`size_plant`: mass flow, power, heat rejection, compressor displacement and optional yearly cost for a real duty; `--kw` on the `cycle` command.

## 0.12.0
Air-standard Otto, Diesel and dual cycles (`air_standard_cycle`, `otto_cycle`, `diesel_cycle`), P-v plot, `engine` command.

## 0.11.0
`self_check` / `selfcheck` command: nine real-CoolProp checks (first-law closure, exergy balance, plausibility ranges).

## 0.10.0
Streamlit app (`coolprop_app.py`), `RankineResult.table()`, requirements.txt, this file.

## 0.9.0
`orc_cycle`: organic Rankine cycle with optional recuperator.

## 0.8.0
`two_stage_cycle`, `optimal_intermediate_pressure`, `plot_two_stage_ts`.

## 0.7.0
`exergy_analysis`, `plot_exergy_bars`.

## 0.6.0
`transcritical_cycle`, `optimal_gas_cooler_pressure`.

## 0.5.0
`brayton_cycle` (optional regenerator), `plot_brayton_ts`.

## 0.4.0
`rankine_regen_cycle`, `sweep_rankine`, `CycleResult.to_dict` / `save_csv`.

## 0.3.0
Suction-line heat exchanger, heating COP, `sweep`, `plot_sweep`.

## 0.2.0
`rank_refrigerants`, Rankine reheat, input checks, dashboard, rotating GIFs, command line.
