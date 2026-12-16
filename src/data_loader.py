"""Load, validate and summarise the REAL Kaggle "Global Superstore" dataset.

Download it first (see README / data/raw/data_source.md) and place
`Global_Superstore2.csv` in `data/raw/`. Then run from the project root:

    python -m src.data_loader
    python -m src.data_loader --file "C:/path/to/Global_Superstore2.csv"
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

from src import config

# Extra spelling variants -> canonical name (after the generic normalisation below)
_ALIASES = {"customer segment": "Segment"}


def _normalise_key(name: str) -> str:
    """'Sub-Category', 'sub_category', ' SUB CATEGORY ' -> 'sub category'."""
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def standardise_raw_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Rename columns that differ only in case/spacing/underscores to the canonical raw names.

    Columns that are not required (Country, Market, Ship Mode ...) are kept unchanged.
    """
    lookup = {_normalise_key(c): c for c in config.RAW_REQUIRED_COLUMNS}
    lookup.update({k: v for k, v in _ALIASES.items()})
    rename = {}
    for col in df.columns:
        canonical = lookup.get(_normalise_key(col))
        if canonical and canonical != col:
            rename[col] = canonical
    return df.rename(columns=rename)


def find_dataset_file(explicit: str | Path | None = None) -> Path:
    """Return the dataset path or raise FileNotFoundError with download instructions."""
    candidates = [Path(explicit)] if explicit else [config.RAW_SALES_FILE, config.RAW_SALES_FILE_XLSX]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError(
        "Dataset file not found.\n"
        f"  Expected: {candidates[0]}\n"
        f"  1. Open {config.KAGGLE_DATASET_URL} (free Kaggle login needed)\n"
        "  2. Click Download, unzip it, and copy Global_Superstore2.csv into data/raw/\n"
        "  3. Run this command again."
    )


def load_raw_data(path: str | Path | None = None) -> pd.DataFrame:
    """Load the raw CSV/Excel file without changing any values (only column-name spelling)."""
    file_path = find_dataset_file(path)
    suffix = file_path.suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        df = pd.read_excel(file_path)
    elif suffix == ".csv":
        df = None
        # The Kaggle CSV is not UTF-8; try common encodings in order.
        for encoding in ("utf-8", "cp1252", "latin-1"):
            try:
                df = pd.read_csv(file_path, encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        if df is None:
            raise ValueError(f"Could not decode {file_path} with utf-8, cp1252 or latin-1.")
    else:
        raise ValueError(f"Unsupported file type '{suffix}'. Use .csv or .xlsx")
    return standardise_raw_columns(df)


def validate_dataset(df: pd.DataFrame, min_rows: int = config.MIN_ROWS) -> dict:
    """Check required columns, row count and that numeric/date columns are usable.

    Raises ValueError with a clear message when the dataset cannot be used.
    """
    missing = [c for c in config.RAW_REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(
            f"Dataset is missing required columns: {missing}. "
            f"Columns found: {list(df.columns)}"
        )
    if len(df) < min_rows:
        raise ValueError(f"Dataset has {len(df):,} rows; at least {min_rows:,} are required.")

    problems = []
    for col in config.NUMERIC_COLUMNS:
        bad = pd.to_numeric(df[col], errors="coerce").isna() & df[col].notna()
        if bad.any():
            problems.append(f"{col}: {int(bad.sum())} non-numeric values")
    dates = pd.to_datetime(df["Order Date"], errors="coerce", dayfirst=True)
    if dates.isna().mean() > 0.01:
        problems.append(f"Order Date: {int(dates.isna().sum())} values could not be parsed")
    if problems:
        raise ValueError("Dataset validation problems: " + "; ".join(problems))
    return {"rows": len(df), "columns": len(df.columns)}


def summarise_dataset(df: pd.DataFrame) -> str:
    """Build a plain-text summary used for the report (all values computed from the data)."""
    dates = pd.to_datetime(df["Order Date"], errors="coerce", dayfirst=True)
    name_clash = int((df.groupby("Product ID")["Product Name"].nunique() > 1).sum())
    lines = [
        "DATASET SUMMARY (raw, before cleaning)", "=" * 60,
        f"Rows (transaction lines): {len(df):,}",
        f"Columns: {len(df.columns)}",
        f"Unique orders: {df['Order ID'].nunique():,}",
        f"Unique customers: {df['Customer ID'].nunique():,}",
        f"Unique Product IDs: {df['Product ID'].nunique():,}",
        f"Product IDs that map to more than one Product Name: {name_clash:,}",
        f"Date range: {dates.min():%Y-%m-%d} to {dates.max():%Y-%m-%d}",
        f"Total sales: {pd.to_numeric(df['Sales'], errors='coerce').sum():,.2f}",
        f"Total profit: {pd.to_numeric(df['Profit'], errors='coerce').sum():,.2f}",
        f"Loss-making lines (Profit < 0): {(pd.to_numeric(df['Profit'], errors='coerce') < 0).sum():,}",
        f"Fully duplicated rows: {int(df.duplicated().sum()):,}",
        "", "Missing values per column:", df.isna().sum().to_string(),
        "", "Data types:", df.dtypes.astype(str).to_string(),
        "", "Numeric summary:", df[config.NUMERIC_COLUMNS].describe().round(2).to_string(),
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load and validate the Kaggle Global Superstore dataset.")
    parser.add_argument("--file", help="path to Global_Superstore2.csv/.xlsx (default: data/raw/)")
    args = parser.parse_args(argv)

    config.ensure_directories()
    try:
        df = load_raw_data(args.file)
        info = validate_dataset(df)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    config.RAW_SUMMARY_FILE.write_text(summarise_dataset(df), encoding="utf-8")
    print(f"[OK] Loaded {info['rows']:,} rows x {info['columns']} columns")
    print(f"[OK] All {len(config.RAW_REQUIRED_COLUMNS)} required columns present")
    print(f"[OK] Summary written to {config.RAW_SUMMARY_FILE}")
    print(config.RAW_SUMMARY_FILE.read_text(encoding="utf-8").split("Missing values")[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
