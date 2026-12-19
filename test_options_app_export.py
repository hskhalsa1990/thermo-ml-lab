"""Option comparison in the app helper and the Excel/PDF export (0.43.0). No CoolProp needed."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

import coolprop_app as app
import coolprop_export as ex
import coolprop_seasonal as ss

TEXT = "standard:1000:10000\n\nefficient:3000:6000:100\n"


def test_options_view_matches_the_underlying_functions():
    out = app.options_view(TEXT, 0.2, 10, discount_pct=5.0, escalation_pct=2.0)
    try:
        opts = ss.parse_options(["standard:1000:10000", "efficient:3000:6000:100"])
        want = ss.compare_lifecycle(opts, 0.2, 10, 0.05, 0.02)
        assert list(out["table"].index) == list(want.index)
        assert out["table"]["total_pv"].tolist() == pytest.approx(want["total_pv"].tolist())
        assert out["investment"].attrs["baseline"] == "standard"
        assert out["title"].startswith("Cheapest over 10 years: " + want.index[0])
        assert "Against standard" in out["report"] and out["figure"].axes
    finally:
        plt.close(out["figure"])


def test_options_view_with_simulation():
    out = app.options_view(TEXT, 0.2, 10, simulate=300, seed=4)
    try:
        sim = out["simulation"]
        assert sim.attrs["n"] == 300 and sim.attrs["seed"] == 4
        assert sim["prob_best"].sum() == pytest.approx(1.0) and "300 trials, seed 4" in out["report"]
        assert out["sim_figure"].axes
    finally:
        plt.close(out["figure"]); plt.close(out["sim_figure"])
    plain = app.options_view(TEXT, 0.2, 10)
    plt.close(plain["figure"])
    assert "simulation" not in plain


def test_options_view_rejects_bad_text():
    with pytest.raises(ValueError):
        app.options_view("nonsense", 0.2, 10)
    with pytest.raises(ValueError):
        app.options_view("", 0.2, 10)


def test_options_page_is_listed_and_the_app_check_knows_it():
    assert "options" in app.KINDS


def test_option_tables_reach_xlsx_and_pdf(tmp_path):
    from openpyxl import load_workbook
    opts = ss.parse_options(["standard:1000:10000", "worse:2000:12000", "efficient:3000:6000:100"])
    tabs = ex.option_tables(opts, 0.2, 10, 0.05)
    assert list(tabs) == ["options", "investment"]
    wb = load_workbook(ex.export(tmp_path / "o.xlsx", None, tabs))
    assert wb.sheetnames == ["options", "investment"]
    assert wb["options"]["A1"].value == "option"
    names = [c.value for c in wb["investment"]["A"]][1:]
    assert sorted(names) == ["efficient", "worse"]                    # the baseline is not a row
    assert ex.export(tmp_path / "o.pdf", None, tabs).read_bytes().startswith(b"%PDF")   # inf and NaN cells print


def test_export_cli_option_errors(capsys):
    with pytest.raises(SystemExit) as e:
        ex.main(["--option", "a:1:2", "--out", "x.xlsx"])
    assert e.value.code == 2 and "--option needs --price" in capsys.readouterr().err
    with pytest.raises(SystemExit) as e:
        ex.main(["--option", "broken", "--price", "0.2", "--out", "x.xlsx"])
    assert e.value.code == 2 and "must look like" in capsys.readouterr().err
