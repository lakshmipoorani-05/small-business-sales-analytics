"""Phase 8 tests: Excel workbook and Power BI-ready files.

Inputs come from running the real forecasting, segmentation and insight code on small artificial data.
"""
import pandas as pd
import pytest
from openpyxl import load_workbook

from src import export_excel
from src.eda import build_tables
from src.export_excel import (EXTRA_SHEETS, POWERBI_REQUIRED_COLUMNS, REQUIRED_SHEETS, build_powerbi_tables,
                              export_all, export_powerbi_data, export_workbook, kpi_summary, load_export_inputs,
                              validate_powerbi_tables)


@pytest.fixture(scope="module")
def inputs(workspace):
    return load_export_inputs(workspace / "pred", workspace / "tables")


@pytest.fixture(scope="module")
def workbook(workspace, df, inputs):
    path = workspace / "book.xlsx"
    counts = export_workbook(df, build_tables(df), inputs, path)
    return path, counts


def test_required_and_extra_sheets_exist_in_order(workbook):
    path, counts = workbook
    names = load_workbook(path).sheetnames
    assert names[:9] == REQUIRED_SHEETS and set(EXTRA_SHEETS) <= set(names)
    assert all(len(n) <= 31 for n in names)


def test_sheet_formatting(workbook):
    path, _ = workbook
    wb = load_workbook(path)
    for ws in wb.worksheets:
        assert ws["A1"].font.bold and ws["A1"].fill.fgColor.rgb.endswith("1F4E79")
        assert ws.freeze_panes == "A2" and ws.auto_filter.ref == ws.dimensions
        assert len(ws.merged_cells.ranges) == 0


def test_number_formats(workbook):
    wb = load_workbook(workbook[0])
    cd = wb["Cleaned_Data"]
    col = {c.value: c.column for c in cd[1]}
    assert cd.cell(2, col["order_date"]).number_format == "yyyy-mm-dd"
    assert cd.cell(2, col["order_month"]).number_format == "mmm yyyy"
    assert cd.cell(2, col["sales"]).number_format == '"$"#,##0.00'
    assert cd.cell(2, col["discount"]).number_format == "0.0%"
    assert cd.cell(2, col["profit_margin"]).number_format == "0.0%"
    assert cd.cell(2, col["quantity"]).number_format == "#,##0"
    cat = wb["Category_Analysis"]
    ccol = {c.value: c.column for c in cat[1]}
    assert cat.cell(2, ccol["profit_margin_pct"]).number_format == '0.0"%"'
    assert cat.cell(2, ccol["total_sales"]).number_format == '"$"#,##0.00'
    assert wb["Model_Metrics"].cell(2, {c.value: c.column for c in wb["Model_Metrics"][1]}["R2"]).number_format == "0.000"


def test_kpi_values_match_the_data(workbook, df):
    ws = load_workbook(workbook[0])["KPI_Summary"]
    values = {row[0].value: row[1].value for row in ws.iter_rows(min_row=2)}
    assert values["Total Sales"] == pytest.approx(df["sales"].sum())
    assert values["Total Profit"] == pytest.approx(df["profit"].sum())
    assert values["Total Orders"] == df["order_id"].nunique()
    assert values["Total Customers"] == df["customer_id"].nunique()
    assert values["Profit Margin"] == pytest.approx(df["profit"].sum() / df["sales"].sum())
    assert values["Average Order Value"] == pytest.approx(df["sales"].sum() / df["order_id"].nunique())
    assert len(kpi_summary(df)) == 13


def test_sheets_are_clean_tables_for_power_bi(workbook, df):
    path, counts = workbook
    for name, rows in counts.items():
        sheet = pd.read_excel(path, sheet_name=name)
        assert len(sheet) == rows
        assert not any(str(c).startswith("Unnamed") for c in sheet.columns)       # one real header row
        assert not sheet.isna().all(axis=1).any()                                 # no blank rows
    assert counts["Cleaned_Data"] == len(df)


def test_sheet_too_large_for_excel_is_replaced_by_a_note(workspace, df, inputs, monkeypatch):
    monkeypatch.setattr(export_excel, "EXCEL_MAX_ROWS", 5)
    path = workspace / "small_limit.xlsx"
    counts = export_workbook(df, build_tables(df), inputs, path)
    sheet = pd.read_excel(path, sheet_name="Cleaned_Data")
    assert counts["Cleaned_Data"] == 1 and "more than an Excel sheet can hold" in sheet.iloc[0, 0]
    assert load_workbook(path).sheetnames[:9] == REQUIRED_SHEETS


def test_powerbi_tables_have_required_columns_and_valid_keys(df, inputs):
    t = build_powerbi_tables(df, inputs["customer_segments"])
    for name, cols in POWERBI_REQUIRED_COLUMNS.items():
        assert set(cols) <= set(t[name].columns), name
    validate_powerbi_tables(t, df)                                                # raises if anything is broken
    assert len(t["fact_sales"]) == len(df)
    assert t["fact_sales"]["sales"].sum() == pytest.approx(df["sales"].sum())
    assert t["fact_sales"]["profit"].sum() == pytest.approx(df["profit"].sum())
    for table, key in {"dim_date": "date", "dim_product": "product_key", "dim_customer": "customer_id",
                       "dim_region": "geography_key"}.items():
        assert t[table][key].is_unique


def test_dim_date_is_a_complete_calendar(df, inputs):
    d = build_powerbi_tables(df, inputs["customer_segments"])["dim_date"]
    expected = pd.date_range(df["order_date"].min().normalize(), df["order_date"].max().normalize(), freq="D")
    assert list(d["date"]) == list(expected)
    row = d[d["date"] == pd.Timestamp("2012-11-15")].iloc[0]
    assert (row["year"], row["quarter"], row["month_number"], row["month_name"], row["year_month"]) == \
           (2012, "Q4", 11, "November", "2012-11")


def test_customers_without_segment_are_labelled_not_segmented(df, inputs):
    dim = build_powerbi_tables(df, inputs["customer_segments"])["dim_customer"]
    assert (dim["kmeans_segment_label"] == "Not segmented").all()                 # test customers differ from segmented ones
    seg = pd.DataFrame({"customer_id": ["C-0"], "cluster": [1], "segment_label": ["High-Value Customers"]})
    dim2 = build_powerbi_tables(df, seg)["dim_customer"].set_index("customer_id")
    assert dim2.loc["C-0", "kmeans_segment_label"] == "High-Value Customers"
    assert dim2.loc["C-1", "kmeans_segment_label"] == "Not segmented"
    assert dim2["dataset_segment"].isin(["Consumer", "Corporate"]).all()


def test_broken_star_schema_is_rejected(df, inputs):
    t = build_powerbi_tables(df, inputs["customer_segments"])
    broken = dict(t)
    broken["dim_product"] = t["dim_product"].iloc[1:]
    with pytest.raises(ValueError, match="no match in dim_product"):
        validate_powerbi_tables(broken, df)
    dup = dict(t)
    dup["dim_customer"] = pd.concat([t["dim_customer"], t["dim_customer"].head(1)])
    with pytest.raises(ValueError, match="duplicate"):
        validate_powerbi_tables(dup, df)
    short = dict(t)
    short["dim_region"] = t["dim_region"].drop(columns=["city"])
    with pytest.raises(ValueError, match="missing columns"):
        validate_powerbi_tables(short, df)


def test_export_all_writes_every_file(workspace, df):
    result = export_all(df, workspace / "pred", workspace / "tables", workspace / "all.xlsx", workspace / "pbi")
    assert result["workbook"].exists()
    expected = {"fact_sales", "dim_date", "dim_product", "dim_customer", "dim_region", "forecast_combined",
                "model_metrics", "test_predictions", "cluster_summary", "business_insights"}
    assert {p.stem for p in (workspace / "pbi").glob("*.csv")} == expected
    fact = pd.read_csv(workspace / "pbi" / "fact_sales.csv", parse_dates=["order_date"])
    assert len(fact) == len(df) and fact["sales"].sum() == pytest.approx(df["sales"].sum())


def test_forecast_file_for_power_bi_keeps_record_types(workspace, df):
    export_powerbi_data(df, load_export_inputs(workspace / "pred", workspace / "tables"), workspace / "pbi2")
    forecast = pd.read_csv(workspace / "pbi2" / "forecast_combined.csv")
    assert set(forecast["record_type"]) == {"Actual", "Test prediction", "Future forecast"}


def test_missing_results_give_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError) as err:
        load_export_inputs(tmp_path / "p", tmp_path / "t")
    text = str(err.value)
    for command in ("python -m src.forecasting", "python -m src.segmentation", "python -m src.business_insights"):
        assert command in text
