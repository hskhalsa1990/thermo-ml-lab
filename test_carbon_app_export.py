"""Carbon in the app helper and the Excel/PDF export (0.46.0). No CoolProp needed."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import coolprop_app as app
import coolprop_export as ex
import coolprop_seasonal as ss

TEXT = "standard:60000:100000\nefficient:75000:70000\n"
REFS = "standard:10:1430\nefficient:8:675:2"


def test_options_view_with_carbon_matches_the_functions():
    out = app.options_view(TEXT, 0.2, 10, grid=0.4, grid_decline_pct=3.0, carbon_price=50.0,
                           refrigerants_text=REFS, leak_pct=5.0)
    try:
        opts = ss.parse_options(TEXT.split())
        opts["standard"].update({"charge_kg": 10.0, "gwp": 1430.0})
        opts["efficient"].update({"charge_kg": 8.0, "gwp": 675.0, "leak_rate_year": 0.02})
        want = ss.option_emissions(opts, 0.4, 10, 0.03, 0.05)
        assert out["emissions"]["total_t"].to_dict() == pytest.approx(want["total_t"].to_dict())
        assert out["abatement"].attrs["baseline"] == "standard" and out["abatement"].attrs["carbon_price_per_t"] == 50.0
        assert "Lifetime carbon footprint" in out["report"] and "Carbon abatement" in out["report"]
        assert out["emis_figure"].axes
    finally:
        plt.close(out["figure"]); plt.close(out["emis_figure"])


def test_options_view_without_grid_has_no_carbon():
    out = app.options_view(TEXT, 0.2, 10)
    plt.close(out["figure"])
    assert "emissions" not in out and "carbon" not in out["report"].lower()


def test_options_view_rejects_unknown_refrigerant_plant():
    with pytest.raises(ValueError):
        app.options_view(TEXT, 0.2, 10, grid=0.4, refrigerants_text="ghost:1:1")


def test_option_tables_carbon_sheets_reach_xlsx_and_pdf(tmp_path):
    from openpyxl import load_workbook
    opts = ss.parse_options(TEXT.split())
    opts["standard"].update({"charge_kg": 10.0, "gwp": 1430.0})
    tabs = ex.option_tables(opts, 0.2, 10, 0.05, grid=0.4, carbon_price=50.0)
    assert list(tabs) == ["options", "investment", "emissions", "abatement"]
    wb = load_workbook(ex.export(tmp_path / "c.xlsx", None, tabs))
    assert wb.sheetnames == ["options", "investment", "emissions", "abatement"]
    assert wb["emissions"]["A1"].value == "option"
    assert ex.export(tmp_path / "c.pdf", None, tabs).read_bytes().startswith(b"%PDF")
    assert list(ex.option_tables(opts, 0.2, 10)) == ["options", "investment"]      # unchanged without --grid


def test_export_cli_carbon(tmp_path, capsys):
    out = tmp_path / "c.xlsx"
    args = ["--option", "standard:60000:100000", "--option", "efficient:75000:70000", "--price", "0.2",
            "--grid", "0.4", "--refrigerant", "standard:10:1430", "--carbon-price", "50", "--out", str(out)]
    # the export needs a cycle (CoolProp); only the argument checks run here
    for bad, msg in ((["--carbon-price", "5", "--option", "a:1:2", "--price", "0.2"], "need --grid"),
                     (["--grid", "0.4"], "--grid needs --option"),
                     (args[:-2] + ["--refrigerant", "ghost:1:1", "--out", "x.xlsx"], "not an --option")):
        with pytest.raises(SystemExit) as e:
            ex.main(bad + ["--out", "x.xlsx"] if "--out" not in bad else bad)
        assert e.value.code == 2 and msg in capsys.readouterr().err


# ---- sensitivity in the app helper and the export (0.49.0) --------------------------------------------------------
def test_options_view_with_sensitivity():
    out = app.options_view(TEXT, 0.2, 10, grid=0.4, refrigerants_text=REFS, sensitivity=True)
    try:
        assert list(out["sensitivity"]) == ["efficient"] and list(out["sens_figures"]) == ["efficient"]
        opts = ss.parse_options(TEXT.split())
        opts["standard"].update({"charge_kg": 10.0, "gwp": 1430.0})
        opts["efficient"].update({"charge_kg": 8.0, "gwp": 675.0, "leak_rate_year": 0.02})
        want = ss.abatement_sensitivity(opts, "efficient", 0.2, 10, 0.4, leak_rate_year=0.05)
        assert [r["name"] for r in out["sensitivity"]["efficient"]] == [r["name"] for r in want]
        assert "What moves the cost per tonne avoided by efficient" in out["report"]
        assert out["sens_figures"]["efficient"].axes
    finally:
        plt.close("all")
    plain = app.options_view(TEXT, 0.2, 10, grid=0.4)
    plt.close("all")
    assert "sensitivity" not in plain


def test_option_tables_sensitivity_sheet_reaches_xlsx_and_pdf(tmp_path):
    from openpyxl import load_workbook
    three = ss.parse_options(["standard:60000:100000", "efficient:75000:70000", "mid:68000:85000"])
    tabs = ex.option_tables(three, 0.2, 10, 0.05, grid=0.4, sensitivity=True)
    assert list(tabs)[-1] == "sensitivity" and set(tabs["sensitivity"].index) == {"efficient", "mid"}
    assert len(tabs["sensitivity"]) == 2 * 11
    wb = load_workbook(ex.export(tmp_path / "s.xlsx", None, tabs))
    assert "sensitivity" in wb.sheetnames and wb["sensitivity"]["B1"].value == "input"
    assert ex.export(tmp_path / "s.pdf", None, tabs).read_bytes().startswith(b"%PDF")      # NaN cells print
    assert "sensitivity" not in ex.option_tables(three, 0.2, 10, grid=0.4)
    one = ex.option_tables(ss.parse_options(["only:1000:100"]), 0.2, 10, grid=0.4, sensitivity=True)
    assert "sensitivity" not in one                                                         # nothing to compare


def test_export_cli_sensitivity_needs_grid(capsys):
    with pytest.raises(SystemExit) as e:
        ex.main(["--option", "a:1:2", "--option", "b:2:1", "--price", "0.2", "--sensitivity", "--out", "x.xlsx"])
    assert e.value.code == 2 and "need --grid" in capsys.readouterr().err


# ---- carbon crossovers in the app helper and the export (0.51.0) ---------------------------------------------------
def test_options_view_with_crossovers():
    out = app.options_view(TEXT, 0.04, 10, grid=0.4, refrigerants_text=REFS, crossovers=True)
    plt.close("all")
    opts = ss.parse_options(TEXT.split())
    opts["standard"].update({"charge_kg": 10.0, "gwp": 1430.0})
    opts["efficient"].update({"charge_kg": 8.0, "gwp": 675.0, "leak_rate_year": 0.02})
    want = ss.carbon_crossovers(opts, 0.04, 10, 0.4)
    assert out["crossovers"]["price_per_t"].tolist() == pytest.approx(want["price_per_t"].tolist())
    assert len(want) == 1 and "efficient beats standard" in out["report"]
    assert out["cross_figure"].axes
    plain = app.options_view(TEXT, 0.04, 10, grid=0.4)
    plt.close("all")
    assert "crossovers" not in plain


def test_option_tables_crossover_sheet_reaches_xlsx_and_pdf(tmp_path):
    from openpyxl import load_workbook
    opts = ss.parse_options(TEXT.split())
    opts["standard"].update({"charge_kg": 10.0, "gwp": 1430.0})
    opts["efficient"].update({"charge_kg": 8.0, "gwp": 675.0})
    tabs = ex.option_tables(opts, 0.04, 10, grid=0.4, crossovers=True)
    assert list(tabs)[-1] == "carbon crossovers" and tabs["carbon crossovers"].index.name == "switch"
    wb = load_workbook(ex.export(tmp_path / "c.xlsx", None, tabs))
    assert "carbon crossovers" in wb.sheetnames
    assert ex.export(tmp_path / "c.pdf", None, tabs).read_bytes().startswith(b"%PDF")
    assert "carbon crossovers" not in ex.option_tables(opts, 0.04, 10, grid=0.4)
    assert "carbon crossovers" not in ex.option_tables(opts, 0.2, 10, grid=0.4, crossovers=True)   # no switch, no sheet


def test_export_cli_crossovers_needs_grid(capsys):
    with pytest.raises(SystemExit) as e:
        ex.main(["--option", "a:1:2", "--option", "b:2:1", "--price", "0.2", "--carbon-crossovers", "--out", "x.xlsx"])
    assert e.value.code == 2 and "need --grid" in capsys.readouterr().err
