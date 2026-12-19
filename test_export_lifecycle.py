"""Lifetime-cost sheets in the Excel and PDF export (0.40.0). No CoolProp needed."""
import pandas as pd
import pytest

import coolprop_export as ex
import coolprop_seasonal as ss


def _table(kwh=1000.0):
    df = pd.DataFrame({"x": [1.0]})
    df.attrs["electric_kwh"] = kwh
    return df


def test_lifecycle_tables_match_hand_numbers():
    t = ex.lifecycle_tables(_table(1000.0), 100.0, 0.2, 1, 0.10, 10.0)
    items = t["lifecycle"]["value"]
    assert items["capital"] == pytest.approx(100.0)
    assert items["energy (PV)"] == pytest.approx(200 / 1.1)
    assert items["maintenance (PV)"] == pytest.approx(10 / 1.1)
    assert items["total (PV)"] == pytest.approx(100 + 210 / 1.1)
    assert items["year-1 energy cost"] == pytest.approx(200.0)
    sens = t["lifecycle sensitivity"]
    assert len(sens) == 6 and sens["span"].is_monotonic_decreasing and sens.index.name == "input"


def test_lifecycle_tables_need_a_single_fluid_table():
    with pytest.raises(ValueError):
        ex.lifecycle_tables(pd.DataFrame({"x": [1.0]}), 1.0, 1.0, 1)


def test_lifecycle_sheets_reach_xlsx_and_pdf(tmp_path):
    from openpyxl import load_workbook
    tabs = ex.lifecycle_tables(_table(), 5000.0, 0.2, 10, 0.05)
    x = ex.export(tmp_path / "l.xlsx", None, tabs)
    wb = load_workbook(x)
    assert wb.sheetnames == ["lifecycle", "lifecycle sensitivity"]
    assert wb["lifecycle"]["A2"].value == "capital"
    p = ex.export(tmp_path / "l.pdf", None, tabs)
    assert p.read_bytes().startswith(b"%PDF")


def test_cli_rejects_capex_without_bins_or_price(capsys):
    for argv in (["--capex", "5000", "--price", "0.2", "--out", "x.xlsx"],
                 ["--capex", "5000", "--seasonal-bins", "20:100:0.5", "--kw", "10", "--out", "x.xlsx"]):
        with pytest.raises(SystemExit) as e:
            ex.main(argv)
        assert e.value.code == 2
    assert "--capex needs" in capsys.readouterr().err
