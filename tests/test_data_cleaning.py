"""Phase 2 tests: cleaning rules and feature engineering.

The tables below are tiny artificial examples written only to test the code.
They are never used as project data.
"""
import numpy as np
import pandas as pd
import pytest

from src import config
from src.data_cleaning import (clean_sales_data, load_clean_data, parse_dates,
                               run_cleaning, standardise_column_names)


def raw_row(i: int, **overrides) -> dict:
    row = {
        "Row ID": i, "Order ID": f"CA-2012-{i:04d}", "Order Date": "05-03-2012", "Ship Date": "09-03-2012",
        "Ship Mode": "Standard Class", "Customer ID": f"C-{i % 5}", "Customer Name": "A B",
        "Segment": "Consumer", "City": "Chennai", "State": "Tamil Nadu", "Country": "India",
        "Postal Code": np.nan, "Market": "APAC", "Region": "South", "Product ID": f"P-{i % 7}",
        "Category": "Technology", "Sub-Category": "Phones", "Product Name": f"Phone {i % 7}",
        "Sales": 100.0, "Quantity": 2, "Discount": 0.1, "Profit": 20.0,
        "Shipping Cost": 5.0, "Order Priority": "High",
    }
    row.update(overrides)
    return row


def make_raw(extra: list[dict] | None = None, n: int = 30) -> pd.DataFrame:
    rows = [raw_row(i) for i in range(1, n + 1)] + (extra or [])
    return pd.DataFrame(rows)


def clean(extra=None, n=30):
    df, log, outliers = clean_sales_data(make_raw(extra, n))
    return df, log, outliers


def test_column_names_are_standardised():
    out = standardise_column_names(make_raw())
    assert {"order_id", "sub_category", "customer_segment", "shipping_cost"} <= set(out.columns)
    assert all(c == c.lower() and " " not in c and "-" not in c for c in out.columns)


def test_dates_are_parsed_day_first():
    parsed = parse_dates(pd.Series(["05-03-2012", "31-07-2012", "2012-08-01", "garbage", None]))
    assert parsed[0] == pd.Timestamp("2012-03-05")        # 5 March, not 3 May
    assert parsed[1] == pd.Timestamp("2012-07-31")
    assert parsed[2] == pd.Timestamp("2012-08-01")
    assert pd.isna(parsed[3]) and pd.isna(parsed[4])


def test_invalid_dates_are_dropped_and_logged():
    df, log, _ = clean([raw_row(100, **{"Order Date": "not a date"})])
    assert len(df) == 30
    entry = log[log["step"] == "drop_missing_order_date"].iloc[0]
    assert entry["records_affected"] == 1


def test_exact_duplicates_are_removed():
    dup = raw_row(1)
    df, log, _ = clean([dup, dup])
    assert len(df) == 30
    assert log.loc[log["step"] == "remove_duplicates", "records_affected"].iloc[0] == 2


def test_label_case_and_spacing_are_harmonised():
    extra = [raw_row(101, Category="  technology "), raw_row(102, Category="TECHNOLOGY")]
    df, _, _ = clean(extra)
    assert set(df["category"]) == {"Technology"}


def test_invalid_rows_are_removed():
    extra = [
        raw_row(110, Quantity=0), raw_row(111, Quantity=-3), raw_row(112, Quantity=1.5),
        raw_row(113, Sales=-5.0), raw_row(114, Discount=1.5), raw_row(115, Discount=-0.1),
        raw_row(116, Sales=10.0, Profit=50.0),
    ]
    df, _, _ = clean(extra)
    assert len(df) == 30
    assert (df["quantity"] > 0).all() and (df["sales"] >= 0).all()
    assert df["discount"].between(0, 1).all() and (df["profit"] <= df["sales"]).all()


def test_missing_values_policy():
    extra = [raw_row(120, Profit=np.nan), raw_row(121, **{"Customer ID": None}),
             raw_row(122, Discount=np.nan), raw_row(123, City=None)]
    df, _, _ = clean(extra)
    assert len(df) == 32                                     # 2 dropped, 2 kept and filled
    assert df[config.CLEAN_CORE_COLUMNS].isna().sum().sum() == 0
    assert (df["city"] == "Unknown").sum() == 1
    assert df.loc[df["order_id"] == "CA-2012-0122", "discount"].iloc[0] == 0.0


def test_mostly_empty_column_is_dropped():
    df, _, _ = clean()
    assert "postal_code" not in df.columns                   # all NaN in the test table


def test_profit_margin_handles_zero_sales():
    df, _, _ = clean([raw_row(130, Sales=0.0, Profit=0.0)])
    zero = df[df["order_id"] == "CA-2012-0130"].iloc[0]
    assert pd.isna(zero["profit_margin"])
    normal = df[df["order_id"] == "CA-2012-0001"].iloc[0]
    assert normal["profit_margin"] == pytest.approx(0.2)


def test_feature_engineering_values():
    df, _, _ = clean([raw_row(140, Sales=90.0, Quantity=3, Discount=0.1, Profit=-9.0,
                              **{"Order Date": "15-11-2012"})])
    r = df[df["order_id"] == "CA-2012-0140"].iloc[0]
    assert (r["year"], r["month"], r["month_name"], r["quarter"]) == (2012, 11, "November", "Q4")
    assert r["order_month"] == pd.Timestamp("2012-11-01")
    assert r["sales_per_unit"] == pytest.approx(30.0)
    assert r["discount_amount"] == pytest.approx(10.0)       # 90 / 0.9 - 90
    assert bool(r["is_loss_making"]) is True
    assert r["product_key"] == f"{r['product_id']} | {r['product_name']}"


def test_outliers_are_investigated_but_retained():
    df, _, outliers = clean([raw_row(150, Sales=1_000_000.0, Profit=500_000.0)])
    assert (df["sales"] == 1_000_000.0).any()
    sales_row = outliers[outliers["column"] == "sales"].iloc[0]
    assert sales_row["outlier_count"] >= 1 and sales_row["decision"].startswith("Retained")


def test_all_required_clean_columns_exist():
    df, log, _ = clean()
    assert set(config.CLEAN_REQUIRED_COLUMNS) <= set(df.columns)
    assert len(log) > 10 and {"step", "issue_found", "records_affected", "action_taken"} <= set(log.columns)


def test_missing_required_column_gives_clear_error():
    with pytest.raises(ValueError, match="required columns missing"):
        clean_sales_data(make_raw().drop(columns=["Profit"]))


def test_run_cleaning_writes_files_and_totals_match(tmp_path):
    src = tmp_path / "Global_Superstore2.csv"
    raw = make_raw([raw_row(160, Quantity=0)])
    raw.to_csv(src, index=False)
    out_dir = tmp_path / "processed"
    result = run_cleaning(src, output_dir=out_dir, min_rows=10)
    for path in result["files"].values():
        assert path.exists() and path.stat().st_size > 0
    loaded = load_clean_data(result["files"]["clean"])
    assert len(loaded) == result["rows_after"] == 30
    assert pd.api.types.is_datetime64_any_dtype(loaded["order_date"])
    assert pd.api.types.is_datetime64_any_dtype(loaded["order_month"])
    assert loaded["is_loss_making"].dtype == bool
    assert loaded["sales"].sum() == pytest.approx(30 * 100.0)
    overall = pd.read_csv(result["files"]["overall"]).set_index("metric")
    assert overall.loc["rows", "before_cleaning"] == 31 and overall.loc["rows", "after_cleaning"] == 30


def test_load_clean_data_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m src.data_cleaning"):
        load_clean_data(tmp_path / "missing.csv")
