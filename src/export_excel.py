"""Excel workbook and Power BI-ready CSV files.

Run from the project root (after the analysis steps):
    python -m src.export_excel

Outputs
    outputs/reports/sales_analytics_workbook.xlsx   9 required sheets + a few extra analysis sheets
    powerbi/dashboard_data/*.csv                     star-schema tables + forecast/segment tables for Power BI

Excel notes: the workbook has one header row per sheet, no merged cells and no blank rows, so Power BI
can import every sheet as a clean table. A sheet with more rows than Excel allows is replaced by a note
(the full data stays in the CSV files).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

from src import config
from src.business_insights import insights_table  # noqa: F401  (re-exported for convenience)
from src.data_cleaning import load_clean_data
from src.eda import build_tables

EXCEL_MAX_ROWS = 1_048_575            # Excel allows 1,048,576 rows including the header
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(bold=True, color="FFFFFF")
CURRENCY = '"$"#,##0.00'
PERCENT_FRACTION = "0.0%"
PERCENT_NUMBER = '0.0"%"'
DATE = "yyyy-mm-dd"
MONTH = "mmm yyyy"
REQUIRED_SHEETS = ["Cleaned_Data", "KPI_Summary", "Monthly_Sales", "Category_Analysis", "Regional_Analysis",
                   "Customer_Segments", "Forecast", "Model_Metrics", "Business_Insights"]
EXTRA_SHEETS = ["Subcategory_Analysis", "Discount_Analysis", "Cluster_Summary", "Test_Predictions", "Error_By_Horizon"]

POWERBI_REQUIRED_COLUMNS = {
    "fact_sales": ["sales_line_id", "order_id", "order_date", "product_key", "customer_id", "geography_key",
                   "quantity", "sales", "discount", "profit", "is_loss_making"],
    "dim_date": ["date", "year", "quarter", "month_number", "month_name", "year_month", "month_start"],
    "dim_product": ["product_key", "product_id", "product_name", "category", "sub_category"],
    "dim_customer": ["customer_id", "customer_name", "dataset_segment", "kmeans_cluster", "kmeans_segment_label"],
    "dim_region": ["geography_key", "region", "state", "city"],
}


# ---------------------------------------------------------------- inputs
def load_export_inputs(predictions_dir: Path = config.PREDICTIONS_DIR, tables_dir: Path = config.TABLES_DIR) -> dict:
    predictions_dir, tables_dir = Path(predictions_dir), Path(tables_dir)
    files = {
        "forecast_combined": (predictions_dir / "forecast_combined.csv", "python -m src.forecasting"),
        "test_predictions": (predictions_dir / "test_predictions.csv", "python -m src.forecasting"),
        "model_metrics": (predictions_dir / "model_metrics.csv", "python -m src.forecasting"),
        "error_by_horizon": (predictions_dir / "error_by_horizon.csv", "python -m src.forecasting"),
        "customer_segments": (tables_dir / "customer_segments.csv", "python -m src.segmentation"),
        "cluster_summary": (tables_dir / "cluster_summary.csv", "python -m src.segmentation"),
        "business_insights": (tables_dir / "business_insights.csv", "python -m src.business_insights"),
    }
    missing = [f"{p.name} -> run: {cmd}" for p, cmd in files.values() if not p.exists()]
    if missing:
        raise FileNotFoundError("Cannot export because earlier results are missing:\n  " + "\n  ".join(missing))
    out = {name: pd.read_csv(path) for name, (path, _cmd) in files.items()}
    out["forecast_combined"]["month"] = pd.to_datetime(out["forecast_combined"]["month"])
    out["test_predictions"]["month"] = pd.to_datetime(out["test_predictions"]["month"])
    return out


# ------------------------------------------------------------------ KPIs
def kpi_summary(df: pd.DataFrame) -> pd.DataFrame:
    sales, profit = float(df["sales"].sum()), float(df["profit"].sum())
    orders = df["order_id"].nunique()
    rows = [
        ("Total Sales", sales, CURRENCY, "Sum of sales (USD)"),
        ("Total Profit", profit, CURRENCY, "Sum of profit (USD)"),
        ("Profit Margin", profit / sales if sales else None, PERCENT_FRACTION, "Total profit / total sales"),
        ("Total Orders", orders, "#,##0", "Distinct order IDs"),
        ("Total Customers", df["customer_id"].nunique(), "#,##0", "Distinct customer IDs"),
        ("Total Products", df["product_key"].nunique(), "#,##0", "Distinct product_id | product_name"),
        ("Order Lines", len(df), "#,##0", "Rows in the cleaned data"),
        ("Total Quantity", int(df["quantity"].sum()), "#,##0", "Units sold"),
        ("Average Order Value", sales / orders if orders else None, CURRENCY, "Total sales / total orders"),
        ("Average Discount", float(df["discount"].mean()), PERCENT_FRACTION, "Mean discount across order lines"),
        ("Loss-Making Order Lines", float((df["profit"] < 0).mean()), PERCENT_FRACTION, "Share of lines with negative profit"),
        ("First Order Date", df["order_date"].min().to_pydatetime(), DATE, "Start of the data"),
        ("Last Order Date", df["order_date"].max().to_pydatetime(), DATE, "End of the data"),
    ]
    out = pd.DataFrame(rows, columns=["KPI", "Value", "format", "Note"])
    return out


# ------------------------------------------------------------- formatting
def column_format(name: str, series: pd.Series) -> str | None:
    """Pick an Excel number format from the column name and type."""
    low = name.lower()
    if pd.api.types.is_datetime64_any_dtype(series):
        return MONTH if low in {"order_month", "month_start"} else DATE
    if pd.api.types.is_bool_dtype(series) or not pd.api.types.is_numeric_dtype(series):
        return None
    if "pct" in low or low.endswith("_share") or "growth" in low:
        return PERCENT_NUMBER
    if low in {"discount", "profit_margin", "avg_discount", "median_avg_discount"} or low.endswith("_discount") and "amount" not in low:
        return PERCENT_FRACTION
    if low in {"r2", "silhouette"}:
        return "0.000"
    if any(tok in low for tok in ("sales", "profit", "forecast", "rough_", "mae", "rmse", "order_value",
                                  "shipping", "discount_amount", "revenue", "inertia")) and "quantity" not in low:
        return CURRENCY
    if low in {"year", "month", "month_number", "forecast_step", "cluster", "kmeans_cluster", "k", "id"}:
        return "0"
    return "#,##0.00" if pd.api.types.is_float_dtype(series) else "#,##0"


def format_sheet(ws, frame: pd.DataFrame, wrap_widths: dict[str, int] | None = None) -> None:
    """Header style, freeze panes, filters, column widths and number formats."""
    wrap_widths = wrap_widths or {}
    for cell in ws[1]:
        cell.font, cell.fill = HEADER_FONT, HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    sample = frame.head(300)
    for idx, name in enumerate(frame.columns, start=1):
        letter = ws.cell(1, idx).column_letter
        if name in wrap_widths:
            ws.column_dimensions[letter].width = wrap_widths[name]
            for cell in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
                cell[0].alignment = Alignment(wrap_text=True, vertical="top")
            continue
        longest = max([len(str(name))] + [len(str(v)) for v in sample[name].dropna().head(300)] or [10])
        ws.column_dimensions[letter].width = min(max(longest + 2, 10), 45)
        fmt = column_format(str(name), frame[name])
        if fmt:
            for cell in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
                cell[0].number_format = fmt


def _note_sheet(message: str) -> pd.DataFrame:
    return pd.DataFrame({"Note": [message]})


# --------------------------------------------------------------- workbook
def build_sheets(df: pd.DataFrame, tables: dict, inputs: dict) -> dict[str, pd.DataFrame]:
    if len(df) > EXCEL_MAX_ROWS:
        cleaned = _note_sheet(f"The cleaned data has {len(df):,} rows, more than an Excel sheet can hold. "
                              f"Use {config.CLEAN_SALES_FILE.name} (CSV) or powerbi/dashboard_data/fact_sales.csv.")
    else:
        cleaned = df
    monthly = tables["monthly"][["year", "month", "order_month", "total_sales", "total_profit", "order_lines", "profit_margin_pct"]]
    kpi = kpi_summary(df)
    sheets = {
        "Cleaned_Data": cleaned, "KPI_Summary": kpi[["KPI", "Value", "Note"]], "Monthly_Sales": monthly,
        "Category_Analysis": tables["category"], "Regional_Analysis": tables["region"],
        "Customer_Segments": inputs["customer_segments"], "Forecast": inputs["forecast_combined"],
        "Model_Metrics": inputs["model_metrics"], "Business_Insights": inputs["business_insights"],
        "Subcategory_Analysis": tables["subcategory"], "Discount_Analysis": tables["discount_bands"],
        "Cluster_Summary": inputs["cluster_summary"], "Test_Predictions": inputs["test_predictions"],
        "Error_By_Horizon": inputs["error_by_horizon"],
    }
    return sheets


def export_workbook(df: pd.DataFrame, tables: dict, inputs: dict, path: Path = config.EXCEL_FILE) -> dict:
    """Write the formatted workbook. Returns {sheet name: data rows}."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sheets = build_sheets(df, tables, inputs)
    kpi = kpi_summary(df)
    wrap = {"Business_Insights": {"title": 38, "observation": 60, "evidence": 70, "business_meaning": 50,
                                  "recommendation": 55, "caution": 50, "area": 22},
            "Cluster_Summary": {"label_reason": 70}, "KPI_Summary": {"Note": 45}}
    with pd.ExcelWriter(path, engine="openpyxl", datetime_format=DATE, date_format=DATE) as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
        for name, frame in sheets.items():
            ws = writer.book[name]
            format_sheet(ws, frame, wrap.get(name))
            if name == "KPI_Summary":                                    # each KPI has its own number format
                ws.column_dimensions["A"].width = 26
                ws.column_dimensions["B"].width = 18
                for row, fmt in enumerate(kpi["format"], start=2):
                    ws.cell(row, 2).number_format = fmt
                    ws.cell(row, 2).alignment = Alignment(horizontal="right")
    return {name: len(frame) for name, frame in sheets.items()}


# ----------------------------------------------------------- Power BI data
def build_powerbi_tables(df: pd.DataFrame, customers: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    """Star schema: FactSales plus date, product, customer and region dimensions."""
    data = df.copy()
    data["order_date"] = data["order_date"].dt.normalize()

    geo_cols = [c for c in ("region", "market", "country", "state", "city") if c in data.columns]
    dim_region = data[geo_cols].drop_duplicates().sort_values(geo_cols).reset_index(drop=True)
    dim_region.insert(0, "geography_key", range(1, len(dim_region) + 1))
    data = data.merge(dim_region, on=geo_cols, how="left")

    dim_product = (data.sort_values(["product_key", "category", "sub_category"])
                   .drop_duplicates("product_key")[["product_key", "product_id", "product_name", "category", "sub_category"]]
                   .reset_index(drop=True))

    dim_customer = (data.groupby("customer_id", as_index=False)
                    .agg(customer_name=("customer_name", "first") if "customer_name" in data.columns else ("customer_id", "first"),
                         dataset_segment=("customer_segment", lambda s: s.mode().iloc[0])))
    if customers is not None and not customers.empty:
        seg = customers[["customer_id", "cluster", "segment_label"]].rename(
            columns={"cluster": "kmeans_cluster", "segment_label": "kmeans_segment_label"})
        dim_customer = dim_customer.merge(seg, on="customer_id", how="left")
    else:
        dim_customer["kmeans_cluster"], dim_customer["kmeans_segment_label"] = pd.NA, pd.NA
    dim_customer["kmeans_segment_label"] = dim_customer["kmeans_segment_label"].fillna("Not segmented")

    dates = pd.date_range(data["order_date"].min(), data["order_date"].max(), freq="D")
    dim_date = pd.DataFrame({"date": dates})
    dim_date["year"] = dates.year
    dim_date["quarter_number"] = dates.quarter
    dim_date["quarter"] = "Q" + dates.quarter.astype(str)
    dim_date["month_number"] = dates.month
    dim_date["month_name"] = dates.month_name()
    dim_date["month_short"] = dates.strftime("%b")
    dim_date["year_month"] = dates.strftime("%Y-%m")
    dim_date["month_start"] = dates.to_period("M").to_timestamp()
    dim_date["day_of_month"] = dates.day
    dim_date["day_of_week_number"] = dates.dayofweek + 1
    dim_date["day_name"] = dates.day_name()
    dim_date["is_weekend"] = dates.dayofweek >= 5

    fact_cols = {
        "sales_line_id": data["row_id"] if "row_id" in data.columns else pd.RangeIndex(1, len(data) + 1),
        "order_id": data["order_id"], "order_date": data["order_date"], "product_key": data["product_key"],
        "customer_id": data["customer_id"], "geography_key": data["geography_key"], "quantity": data["quantity"],
        "sales": data["sales"], "discount": data["discount"], "profit": data["profit"],
        "discount_amount": data["discount_amount"], "is_loss_making": data["is_loss_making"],
    }
    if "shipping_cost" in data.columns:
        fact_cols["shipping_cost"] = data["shipping_cost"]
    fact = pd.DataFrame(fact_cols)
    return {"fact_sales": fact, "dim_date": dim_date, "dim_product": dim_product,
            "dim_customer": dim_customer, "dim_region": dim_region}


def validate_powerbi_tables(t: dict[str, pd.DataFrame], source: pd.DataFrame) -> None:
    """Fail loudly if the star schema is broken (missing columns, duplicate keys, orphan rows, wrong totals)."""
    for name, cols in POWERBI_REQUIRED_COLUMNS.items():
        missing = [c for c in cols if c not in t[name].columns]
        if missing:
            raise ValueError(f"Power BI table {name} is missing columns {missing}")
    keys = {"dim_date": "date", "dim_product": "product_key", "dim_customer": "customer_id", "dim_region": "geography_key"}
    for table, key in keys.items():
        if t[table][key].duplicated().any():
            raise ValueError(f"Power BI table {table} has duplicate values in its key column {key}")
    links = {"order_date": ("dim_date", "date"), "product_key": ("dim_product", "product_key"),
             "customer_id": ("dim_customer", "customer_id"), "geography_key": ("dim_region", "geography_key")}
    for fact_col, (table, key) in links.items():
        orphans = int((~t["fact_sales"][fact_col].isin(t[table][key])).sum())
        if orphans:
            raise ValueError(f"{orphans} rows in fact_sales have no match in {table}.{key}")
    if len(t["fact_sales"]) != len(source):
        raise ValueError("fact_sales row count differs from the cleaned data")
    if abs(t["fact_sales"]["sales"].sum() - source["sales"].sum()) > 0.01:
        raise ValueError("fact_sales total sales differs from the cleaned data")


def export_powerbi_data(df: pd.DataFrame, inputs: dict, folder: Path = config.POWERBI_DATA_DIR) -> dict:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tables = build_powerbi_tables(df, inputs["customer_segments"])
    validate_powerbi_tables(tables, df)
    tables["forecast_combined"] = inputs["forecast_combined"]
    tables["model_metrics"] = inputs["model_metrics"]
    tables["test_predictions"] = inputs["test_predictions"]
    tables["cluster_summary"] = inputs["cluster_summary"]
    tables["business_insights"] = inputs["business_insights"]
    counts = {}
    for name, frame in tables.items():
        frame.to_csv(folder / f"{name}.csv", index=False, encoding="utf-8")
        counts[name] = len(frame)
    return counts


def export_all(df: pd.DataFrame | None = None, predictions_dir: Path = config.PREDICTIONS_DIR,
               tables_dir: Path = config.TABLES_DIR, workbook_path: Path = config.EXCEL_FILE,
               powerbi_dir: Path = config.POWERBI_DATA_DIR) -> dict:
    if df is None:
        df = load_clean_data()
    inputs = load_export_inputs(predictions_dir, tables_dir)
    sheets = export_workbook(df, build_tables(df), inputs, workbook_path)
    csvs = export_powerbi_data(df, inputs, powerbi_dir)
    return {"workbook": Path(workbook_path), "sheets": sheets, "powerbi_dir": Path(powerbi_dir), "csv_rows": csvs}


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description="Export the Excel workbook and Power BI data files.").parse_args(argv)
    config.ensure_directories()
    try:
        result = export_all()
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[OK] Workbook: {result['workbook']}")
    for name, rows in result["sheets"].items():
        print(f"     {name:<22} {rows:>8,} rows")
    print(f"[OK] Power BI files in {result['powerbi_dir']}")
    for name, rows in result["csv_rows"].items():
        print(f"     {name + '.csv':<26} {rows:>8,} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
