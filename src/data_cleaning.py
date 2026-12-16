"""Reusable cleaning + feature-engineering pipeline for the Global Superstore data.

Run from the project root:
    python -m src.data_cleaning
    python -m src.data_cleaning --file "path/to/Global_Superstore2.csv"

Outputs (in data/processed/): sales_clean.csv, data_quality_before.csv,
data_quality_after.csv, data_quality_overall.csv, cleaning_log.csv,
outlier_summary.csv, data_dictionary.csv.

Later phases load the result with `load_clean_data()` so every stage sees the
same column names and data types.
"""
from __future__ import annotations

import argparse
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from src import config
from src.data_loader import load_raw_data, validate_dataset

NUMERIC_COLUMNS = ["quantity", "sales", "discount", "profit", "shipping_cost"]
DATE_COLUMNS = ["order_date", "ship_date"]
# Columns that must never be missing (a row without them cannot be analysed)
CRITICAL_COLUMNS = ["order_id", "order_date", "customer_id", "product_id", "sales", "quantity", "profit"]
# Text columns whose spelling is harmonised (e.g. "technology " / "TECHNOLOGY" -> "Technology")
LABEL_COLUMNS = ["category", "sub_category", "customer_segment", "region", "market", "country",
                 "state", "city", "ship_mode", "order_priority"]
FILL_UNKNOWN_COLUMNS = ["category", "sub_category", "customer_segment", "region", "state", "city",
                        "product_name", "country", "market"]
MAX_MISSING_FRACTION = 0.5     # non-core columns missing more than this are dropped

DATA_DICTIONARY = {
    "row_id": ("Original row number from the Kaggle file", "int", "original"),
    "order_id": ("Order identifier; one order can have several lines", "text", "original"),
    "order_date": ("Date the order was placed", "datetime", "original (parsed day-first)"),
    "ship_date": ("Date the order was shipped", "datetime", "original (parsed day-first)"),
    "ship_mode": ("Shipping method", "text", "original"),
    "customer_id": ("Customer identifier", "text", "original"),
    "customer_name": ("Customer name", "text", "original"),
    "customer_segment": ("Customer segment label from the dataset (Consumer/Corporate/Home Office); "
                         "NOT the K-Means clusters", "text", "original column 'Segment'"),
    "city": ("City of the order", "text", "original"),
    "state": ("State or province of the order", "text", "original"),
    "country": ("Country of the order", "text", "original"),
    "market": ("Market grouping of countries", "text", "original"),
    "region": ("Sales region", "text", "original"),
    "product_id": ("Product identifier (not always unique per product name)", "text", "original"),
    "category": ("Top-level product category", "text", "original"),
    "sub_category": ("Product sub-category", "text", "original"),
    "product_name": ("Product name", "text", "original"),
    "sales": ("Revenue of the line in USD (assumed to be after discount)", "float", "original"),
    "quantity": ("Units sold on the line", "int", "original"),
    "discount": ("Discount fraction applied (0 to 1)", "float", "original"),
    "profit": ("Profit (negative = loss) of the line in USD", "float", "original"),
    "shipping_cost": ("Shipping cost of the line in USD", "float", "original"),
    "order_priority": ("Priority of the order", "text", "original"),
    "year": ("Calendar year of order_date", "int", "derived"),
    "month": ("Month number 1-12 of order_date", "int", "derived"),
    "month_name": ("Month name of order_date", "text", "derived"),
    "quarter": ("Calendar quarter Q1-Q4 of order_date", "text", "derived"),
    "order_month": ("First day of the order's month; used for monthly aggregation", "datetime", "derived"),
    "profit_margin": ("profit / sales for the line; empty (NaN) when sales is 0", "float", "derived"),
    "sales_per_unit": ("sales / quantity", "float", "derived"),
    "discount_amount": ("Estimated discount value = sales/(1-discount) - sales. Assumes Sales is after "
                        "discount; empty when discount is 100%", "float", "derived"),
    "is_loss_making": ("True when profit < 0", "bool", "derived"),
    "product_key": ("product_id + ' | ' + product_name; a safer product identity because product_id "
                    "is reused for different names", "text", "derived"),
}


class CleaningLog:
    """Collects one row per cleaning decision (what was found, what was done, rows affected)."""

    def __init__(self) -> None:
        self.entries: list[dict] = []

    def add(self, step: str, issue: str, affected: int, action: str, rows_before: int, rows_after: int) -> None:
        self.entries.append({
            "step": step, "issue_found": issue, "records_affected": int(affected),
            "action_taken": action, "rows_before": int(rows_before), "rows_after": int(rows_after),
        })

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.entries)


# ------------------------------------------------------------------ helpers
def to_snake_case(name: str) -> str:
    """'Sub-Category' -> 'sub_category', 'Order ID' -> 'order_id'."""
    return re.sub(r"[^0-9a-zA-Z]+", "_", str(name).strip()).strip("_").lower()


def standardise_column_names(df: pd.DataFrame) -> pd.DataFrame:
    renamed = {c: to_snake_case(c) for c in df.columns}
    out = df.rename(columns=renamed)
    return out.rename(columns={"segment": "customer_segment"})


def parse_dates(series: pd.Series) -> pd.Series:
    """Parse dates. The Kaggle file uses day-first text (dd-mm-yyyy).

    Order of attempts: dd-mm-yyyy -> yyyy-mm-dd (ISO, must not be read day-first)
    -> general day-first parsing. Anything still unparseable becomes NaT.
    """
    parsed = pd.to_datetime(series, format="%d-%m-%Y", errors="coerce")
    for fmt in ("%Y-%m-%d",):
        leftover = parsed.isna() & series.notna()
        if leftover.any():
            parsed = parsed.fillna(pd.to_datetime(series.where(leftover), format=fmt, errors="coerce"))
    leftover = parsed.isna() & series.notna()
    if leftover.any():                       # other formats, e.g. real Excel date objects
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fallback = pd.to_datetime(series.where(leftover), dayfirst=True, errors="coerce")
        parsed = parsed.fillna(fallback)
    return parsed


def tidy_text(series: pd.Series) -> pd.Series:
    """Trim, collapse repeated spaces, turn empty strings into missing values."""
    s = series.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return s.mask(s == "")


def harmonise_labels(series: pd.Series) -> pd.Series:
    """Merge spelling variants that differ only by case, keeping the most frequent spelling."""
    s = series.astype("string")
    counts = s.value_counts()                         # sorted by frequency, high to low
    best: dict[str, str] = {}
    for value in counts.index:
        best.setdefault(value.lower(), value)
    mapping = {value: best[value.lower()] for value in counts.index}
    return s.map(mapping).astype("string")


def quality_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Column-level data-quality table."""
    n = len(df)
    return pd.DataFrame({
        "column": df.columns,
        "dtype": [str(t) for t in df.dtypes],
        "non_null": [int(df[c].notna().sum()) for c in df.columns],
        "missing": [int(df[c].isna().sum()) for c in df.columns],
        "missing_pct": [round(100 * df[c].isna().mean(), 2) if n else 0.0 for c in df.columns],
        "unique_values": [int(df[c].nunique(dropna=True)) for c in df.columns],
    })


def overall_metrics(df: pd.DataFrame) -> dict:
    out = {
        "rows": len(df), "columns": df.shape[1],
        "duplicate_rows": int(df.duplicated().sum()),
        "missing_cells": int(df.isna().sum().sum()),
    }
    profit_col = "profit" if "profit" in df.columns else "Profit"
    if profit_col in df.columns:
        out["loss_making_rows"] = int((pd.to_numeric(df[profit_col], errors="coerce") < 0).sum())
    return out


def investigate_outliers(df: pd.DataFrame) -> pd.DataFrame:
    """IQR-based outlier report. Outliers are INVESTIGATED and retained, not blindly deleted."""
    rows = []
    for col in ["sales", "profit", "quantity", "shipping_cost"]:
        if col not in df.columns:
            continue
        x = df[col].dropna()
        q1, q3 = x.quantile(0.25), x.quantile(0.75)
        iqr = q3 - q1
        low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        n_out = int(((x < low) | (x > high)).sum())
        rows.append({
            "column": col, "min": round(x.min(), 2), "q1": round(q1, 2), "median": round(x.median(), 2),
            "q3": round(q3, 2), "max": round(x.max(), 2), "lower_fence": round(low, 2),
            "upper_fence": round(high, 2), "outlier_count": n_out,
            "outlier_pct": round(100 * n_out / len(x), 2) if len(x) else 0.0,
            "decision": ("Retained: large orders and large losses are real business events. "
                         "Use medians/log scales or robust models instead of deleting them."),
        })
    return pd.DataFrame(rows)


# ----------------------------------------------------------- main cleaning
def clean_sales_data(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Clean raw data. Returns (clean_df, cleaning_log_df, outlier_summary_df)."""
    log = CleaningLog()
    df = standardise_column_names(raw.copy())
    missing_core = [c for c in config.CLEAN_CORE_COLUMNS if c not in df.columns]
    if missing_core:
        raise ValueError(f"Cannot clean: required columns missing after renaming: {missing_core}")
    n0 = len(df)

    # 1. column names
    changed = sum(1 for a, b in zip(raw.columns, df.columns) if a != b)
    log.add("standardise_columns", "Column names had spaces, hyphens and capital letters", changed,
            "Converted to snake_case; 'Segment' renamed to 'customer_segment'", n0, len(df))

    # 2. columns that are mostly empty and not needed
    droppable = [c for c in df.columns if c not in config.CLEAN_CORE_COLUMNS and df[c].isna().mean() > MAX_MISSING_FRACTION]
    if droppable:
        df = df.drop(columns=droppable)
        log.add("drop_empty_columns", f"Columns more than {int(MAX_MISSING_FRACTION*100)}% missing: {droppable}",
                len(droppable), "Dropped (not used by the analysis)", n0, len(df))

    # 3. whitespace in text columns
    non_text = set(NUMERIC_COLUMNS) | set(DATE_COLUMNS) | {"row_id"}
    text_cols = [c for c in df.columns if c not in non_text]
    changed_cells = 0
    for col in text_cols:
        before = df[col].astype("string")
        after = tidy_text(df[col])
        changed_cells += int(((before != after) & before.notna()).sum()) + int((after.isna() & before.notna()).sum())
        df[col] = after
    log.add("trim_text", "Leading/trailing/double spaces and empty strings in text columns", changed_cells,
            "Trimmed; empty strings treated as missing", n0, len(df))

    # 4. spelling variants of labels
    harmonised = 0
    for col in [c for c in LABEL_COLUMNS if c in df.columns]:
        before = df[col]
        after = harmonise_labels(before)
        harmonised += int(((before != after) & before.notna()).sum())
        df[col] = after
    log.add("harmonise_labels", "Same label written with different capitalisation", harmonised,
            "Mapped to the most frequent spelling", n0, len(df))

    # 5. dates
    for col in [c for c in DATE_COLUMNS if c in df.columns]:
        raw_non_null = df[col].notna()
        df[col] = parse_dates(df[col])
        bad = int((df[col].isna() & raw_non_null).sum())
        log.add(f"convert_{col}", f"{col} text converted to datetime (day-first); unparseable values: {bad}",
                bad, "Unparseable values set to missing", n0, len(df))
    before = len(df)
    bad_dates = int(df["order_date"].isna().sum())
    df = df[df["order_date"].notna()]
    log.add("drop_missing_order_date", "Rows without a valid order_date cannot be used for time analysis",
            bad_dates, "Rows removed", before, len(df))

    # 6. numbers
    for col in [c for c in NUMERIC_COLUMNS if c in df.columns]:
        original = df[col]
        converted = pd.to_numeric(original, errors="coerce")
        bad = int((converted.isna() & original.notna()).sum())
        df[col] = converted
        log.add(f"convert_{col}", f"Non-numeric values found in {col}", bad,
                "Converted to numbers; invalid values set to missing", len(df), len(df))

    # 7. duplicates
    before = len(df)
    df = df.drop_duplicates()
    log.add("remove_duplicates", "Rows identical in every column", before - len(df),
            "Duplicate rows removed (first kept)", before, len(df))
    if "row_id" in df.columns:
        dup_ids = int(df["row_id"].duplicated().sum())
        log.add("check_row_id", "row_id values repeated across different rows", dup_ids,
                "Reported only (rows differ, so they are kept)", len(df), len(df))

    # 8. missing values
    before = len(df)
    missing_critical = int(df[CRITICAL_COLUMNS].isna().any(axis=1).sum())
    df = df.dropna(subset=CRITICAL_COLUMNS)
    log.add("drop_missing_critical", f"Rows missing any of {CRITICAL_COLUMNS}", missing_critical,
            "Rows removed (cannot be analysed reliably)", before, len(df))
    disc_missing = int(df["discount"].isna().sum())
    df["discount"] = df["discount"].fillna(0.0)
    log.add("fill_missing_discount", "Missing discount values", disc_missing,
            "Filled with 0 (assumes no discount was recorded)", len(df), len(df))
    filled = 0
    for col in [c for c in FILL_UNKNOWN_COLUMNS if c in df.columns]:
        filled += int(df[col].isna().sum())
        df[col] = df[col].fillna("Unknown")
    log.add("fill_missing_labels", "Missing category/location/product-name labels", filled,
            "Filled with 'Unknown'", len(df), len(df))

    # 9. validity rules
    before = len(df)
    bad_qty = int((df["quantity"] <= 0).sum())
    df = df[df["quantity"] > 0]
    log.add("validate_quantity", "Quantity zero or negative", bad_qty, "Rows removed", before, len(df))
    before = len(df)
    non_whole = int((df["quantity"] % 1 != 0).sum())
    df = df[df["quantity"] % 1 == 0]
    log.add("validate_quantity_whole", "Quantity not a whole number", non_whole, "Rows removed", before, len(df))
    before = len(df)
    neg_sales = int((df["sales"] < 0).sum())
    df = df[df["sales"] >= 0]
    log.add("validate_sales", "Negative sales values", neg_sales, "Rows removed", before, len(df))
    zero_sales = int((df["sales"] == 0).sum())
    log.add("check_zero_sales", "Rows with sales exactly 0", zero_sales,
            "Kept; profit_margin is left empty (NaN) for them", len(df), len(df))
    before = len(df)
    bad_disc = int((~df["discount"].between(0, 1)).sum())
    df = df[df["discount"].between(0, 1)]
    log.add("validate_discount", "Discount outside the range 0 to 1", bad_disc, "Rows removed", before, len(df))
    before = len(df)
    impossible = int((df["profit"] > df["sales"]).sum())
    df = df[df["profit"] <= df["sales"]]
    log.add("validate_profit", "Profit greater than sales (would mean negative cost)", impossible,
            "Rows removed", before, len(df))

    # 10. outliers: investigate, then retain
    outliers = investigate_outliers(df)
    n_out = int(outliers["outlier_count"].sum()) if not outliers.empty else 0
    log.add("investigate_outliers", "Values outside 1.5 x IQR fences in sales/profit/quantity/shipping_cost",
            n_out, "Retained (see outlier_summary.csv for the decision per column)", len(df), len(df))

    # 11. product identity
    names_per_id = df.groupby("product_id")["product_name"].nunique()
    reused = int((names_per_id > 1).sum())
    df["product_key"] = df["product_id"] + " | " + df["product_name"]
    log.add("product_identity", "product_id values used for more than one product name", reused,
            "Created product_key = product_id | product_name as the reliable product identity", len(df), len(df))

    # 12. feature engineering
    df["quantity"] = df["quantity"].astype("int64")
    df["year"] = df["order_date"].dt.year.astype("int64")
    df["month"] = df["order_date"].dt.month.astype("int64")
    df["month_name"] = df["order_date"].dt.month_name()
    df["quarter"] = "Q" + df["order_date"].dt.quarter.astype(str)
    df["order_month"] = df["order_date"].dt.to_period("M").dt.to_timestamp()
    df["profit_margin"] = df["profit"].div(df["sales"].where(df["sales"] > 0))
    df["sales_per_unit"] = df["sales"] / df["quantity"]
    list_value = df["sales"].div((1 - df["discount"]).where(df["discount"] < 1))
    df["discount_amount"] = (list_value - df["sales"]).round(2)
    df["is_loss_making"] = df["profit"] < 0
    log.add("feature_engineering", "Created year, month, month_name, quarter, order_month, profit_margin, "
            "sales_per_unit, discount_amount, is_loss_making", len(df),
            "New columns added", len(df), len(df))

    # final tidy: plain object dtype for text, stable order
    for col in [c for c in df.columns if str(df[c].dtype) in ("string", "str")]:
        df[col] = df[col].astype(object)
    df = df.sort_values(["order_date", "order_id", "product_id"], kind="stable").reset_index(drop=True)
    first = [c for c in config.CLEAN_REQUIRED_COLUMNS if c in df.columns]
    df = df[first + [c for c in df.columns if c not in first]]
    return df, log.to_frame(), outliers


def build_data_dictionary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for col in df.columns:
        desc, dtype, origin = DATA_DICTIONARY.get(col, ("Original dataset column", str(df[col].dtype), "original"))
        rows.append({"column": col, "description": desc, "data_type": dtype, "origin": origin})
    return pd.DataFrame(rows)


def run_cleaning(input_path: str | Path | None = None, output_dir: Path = config.PROCESSED_DIR,
                 min_rows: int = config.MIN_ROWS) -> dict:
    """Load -> validate -> clean -> save everything. Returns a dict of paths and key numbers."""
    raw = load_raw_data(input_path)
    validate_dataset(raw, min_rows=min_rows)
    clean, log_df, outliers = clean_sales_data(raw)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "clean": output_dir / config.CLEAN_SALES_FILE.name,
        "before": output_dir / config.QUALITY_BEFORE_FILE.name,
        "after": output_dir / config.QUALITY_AFTER_FILE.name,
        "overall": output_dir / config.QUALITY_OVERALL_FILE.name,
        "log": output_dir / config.CLEANING_LOG_FILE.name,
        "outliers": output_dir / config.OUTLIER_SUMMARY_FILE.name,
        "dictionary": output_dir / config.DATA_DICTIONARY_FILE.name,
    }
    clean.to_csv(files["clean"], index=False, encoding="utf-8")
    quality_summary(raw).to_csv(files["before"], index=False)
    quality_summary(clean).to_csv(files["after"], index=False)
    before_m, after_m = overall_metrics(raw), overall_metrics(clean)
    pd.DataFrame({"metric": list(before_m), "before_cleaning": list(before_m.values()),
                  "after_cleaning": [after_m.get(k) for k in before_m]}).to_csv(files["overall"], index=False)
    log_df.to_csv(files["log"], index=False)
    outliers.to_csv(files["outliers"], index=False)
    build_data_dictionary(clean).to_csv(files["dictionary"], index=False)
    return {"files": files, "rows_before": len(raw), "rows_after": len(clean), "log": log_df}


def load_clean_data(path: str | Path | None = None) -> pd.DataFrame:
    """Load sales_clean.csv with correct data types. Used by every later phase."""
    file_path = Path(path) if path else config.CLEAN_SALES_FILE
    if not file_path.exists():
        raise FileNotFoundError(f"{file_path} not found. Run first:  python -m src.data_cleaning")
    df = pd.read_csv(file_path, parse_dates=[c for c in config.CLEAN_DATE_COLUMNS
                                             if c in pd.read_csv(file_path, nrows=0).columns])
    df["is_loss_making"] = df["is_loss_making"].astype(bool)
    return df


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clean the raw Global Superstore data.")
    parser.add_argument("--file", help="path to the raw CSV/XLSX (default: data/raw/Global_Superstore2.csv)")
    args = parser.parse_args(argv)
    config.ensure_directories()
    try:
        result = run_cleaning(args.file)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[OK] Rows: {result['rows_before']:,} -> {result['rows_after']:,} "
          f"({result['rows_before'] - result['rows_after']:,} removed)")
    print("\nCleaning log (what was found and what was done):")
    with pd.option_context("display.max_colwidth", 70, "display.width", 200):
        print(result["log"][["step", "records_affected", "action_taken"]].to_string(index=False))
    print("\nFiles written:")
    for name, path in result["files"].items():
        print(f"  {name:<10} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
