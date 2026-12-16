"""Phase 1 tests: loading, column standardisation and validation.

These tests use a small artificial table written to a temporary folder.
It exists only to test the code; it is never used as project data.
"""
import numpy as np
import pandas as pd
import pytest

from src import config
from src.data_loader import (find_dataset_file, load_raw_data,
                             standardise_raw_columns, summarise_dataset, validate_dataset)


def make_frame(n: int = 10_050) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "Order ID": [f"O-{i // 2}" for i in range(n)],
        "Order Date": pd.date_range("2020-01-01", periods=n, freq="h").strftime("%d-%m-%Y"),
        "Product ID": [f"P-{i % 50}" for i in range(n)],
        "Product Name": [f"Item {i % 50}" for i in range(n)],
        "Category": "Technology", "Sub-Category": "Phones",
        "Customer ID": [f"C-{i % 300}" for i in range(n)],
        "Segment": "Consumer", "Region": "West", "State": "X", "City": "Y",
        "Quantity": rng.integers(1, 5, n), "Sales": rng.uniform(10, 500, n).round(2),
        "Discount": rng.choice([0, 0.1, 0.2], n), "Profit": rng.normal(20, 30, n).round(2),
        "Country": "Z",
    })


def test_valid_dataset_passes():
    assert validate_dataset(make_frame())["rows"] == 10_050


def test_missing_column_is_detected():
    with pytest.raises(ValueError, match="missing required columns"):
        validate_dataset(make_frame().drop(columns=["Profit"]))


def test_too_few_rows_is_rejected():
    with pytest.raises(ValueError, match="at least"):
        validate_dataset(make_frame().head(100))


def test_non_numeric_sales_is_rejected():
    df = make_frame()
    df["Sales"] = df["Sales"].astype(object)
    df.loc[0, "Sales"] = "abc"
    with pytest.raises(ValueError, match="non-numeric"):
        validate_dataset(df)


def test_unparseable_dates_are_rejected():
    df = make_frame()
    df["Order Date"] = "not a date"
    with pytest.raises(ValueError, match="Order Date"):
        validate_dataset(df)


def test_snake_case_columns_are_standardised():
    df = make_frame().rename(columns={"Order ID": "order_id", "Sub-Category": "sub_category",
                                      "Segment": "customer_segment"})
    out = standardise_raw_columns(df)
    for col in ("Order ID", "Sub-Category", "Segment"):
        assert col in out.columns
    assert "Country" in out.columns          # extra columns are kept


def test_load_csv_with_latin1_characters(tmp_path):
    df = make_frame()
    df.loc[0, "City"] = "Düsseldorf"
    path = tmp_path / "Global_Superstore2.csv"
    df.to_csv(path, index=False, encoding="latin-1")
    loaded = load_raw_data(path)
    assert loaded.loc[0, "City"] == "Düsseldorf"
    assert len(loaded) == len(df)


def test_missing_file_gives_download_instructions(tmp_path):
    with pytest.raises(FileNotFoundError, match="kaggle.com"):
        find_dataset_file(tmp_path / "nope.csv")


def test_summary_contains_key_facts():
    text = summarise_dataset(make_frame())
    assert "Rows (transaction lines): 10,050" in text
    assert "Date range:" in text
