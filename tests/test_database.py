"""Phase 3 tests. MongoDB is replaced by `mongomock` (an in-memory fake), so no server is needed."""
import mongomock
import numpy as np
import pandas as pd
import pytest

from src import config
from src.data_cleaning import clean_sales_data
from src.database import (DatabaseConnectionError, _to_python, create_indexes, dataframe_to_documents,
                          fetch_sales, get_client, load_sales, low_profit_products, make_record_ids,
                          monthly_sales, profit_by_region, run_all_aggregations, sales_by_category,
                          save_aggregations, segment_performance, top_selling_products,
                          total_sales_and_profit, verify_against_dataframe, verify_database)
from tests.test_data_cleaning import raw_row


@pytest.fixture()
def clean_df() -> pd.DataFrame:
    rows = []
    cats = ["Technology", "Furniture", "Office Supplies"]
    regions = ["South", "West"]
    segs = ["Consumer", "Corporate"]
    for i in range(1, 61):
        month = (i % 12) + 1
        rows.append(raw_row(
            i, Category=cats[i % 3], Region=regions[i % 2], Segment=segs[i % 2],
            **{"Order Date": f"10-{month:02d}-2012", "Product ID": f"P-{i % 6}", "Product Name": f"Prod {i % 6}",
               "Customer ID": f"C-{i % 9}", "Order ID": f"O-{i // 2}"},
            Sales=float(50 + i * 3), Profit=float(-30 if i % 6 == 0 else (i % 5) * 10 - 5), Quantity=1 + i % 3))
    df, _, _ = clean_sales_data(pd.DataFrame(rows))
    return df


@pytest.fixture()
def collection():
    return mongomock.MongoClient().small_business_sales.sales


def test_conversion_handles_nan_timestamps_and_numpy():
    assert _to_python(np.nan) is None and _to_python(pd.NaT) is None
    assert _to_python(np.int64(5)) == 5 and type(_to_python(np.int64(5))) is int
    assert type(_to_python(np.float64(1.5))) is float
    assert type(_to_python(np.bool_(True))) is bool
    assert _to_python(pd.Timestamp("2012-03-05")).year == 2012


def test_document_ids_are_unique_and_stable(clean_df):
    ids = make_record_ids(clean_df)
    assert len(set(ids)) == len(clean_df) and ids == make_record_ids(clean_df)
    no_row_id = clean_df.drop(columns=["row_id"])
    hashed = make_record_ids(pd.concat([no_row_id, no_row_id.head(2)], ignore_index=True))
    assert len(set(hashed)) == len(clean_df) + 2          # identical rows still get distinct ids


def test_documents_contain_no_nan(clean_df):
    clean_df.loc[0, "profit_margin"] = np.nan
    docs = dataframe_to_documents(clean_df)
    assert docs[0]["profit_margin"] is None and list(docs[0])[0] == "_id"


def test_loading_twice_does_not_duplicate(clean_df, collection):
    first = load_sales(clean_df, collection)
    second = load_sales(clean_df, collection)
    assert first["total_in_collection"] == second["total_in_collection"] == len(clean_df)
    assert collection.count_documents({}) == len(clean_df)


def test_reload_updates_changed_values(clean_df, collection):
    load_sales(clean_df, collection)
    changed = clean_df.copy()
    changed.loc[0, "sales"] = 9999.0
    load_sales(changed, collection)
    assert collection.count_documents({}) == len(clean_df)
    assert collection.find_one({"row_id": int(changed.loc[0, "row_id"])})["sales"] == 9999.0


def test_indexes_are_created(collection, clean_df):
    load_sales(clean_df, collection)
    names = create_indexes(collection)
    assert len(names) == 6 and any("order_date" in n for n in collection.index_information())


def test_kpis_match_pandas(clean_df, collection):
    load_sales(clean_df, collection)
    kpi = total_sales_and_profit(collection).iloc[0]
    assert kpi["total_sales"] == pytest.approx(clean_df["sales"].sum(), abs=0.01)
    assert kpi["total_profit"] == pytest.approx(clean_df["profit"].sum(), abs=0.01)
    assert kpi["total_orders"] == clean_df["order_id"].nunique()
    assert kpi["total_customers"] == clean_df["customer_id"].nunique()
    assert kpi["average_order_value"] == pytest.approx(kpi["total_sales"] / kpi["total_orders"], abs=0.01)


def test_group_aggregations_match_pandas(clean_df, collection):
    load_sales(clean_df, collection)
    expected = clean_df.groupby("category")["sales"].sum().round(2)
    got = sales_by_category(collection).set_index("category")["total_sales"]
    pd.testing.assert_series_equal(got.sort_index(), expected.sort_index(), check_names=False)
    assert set(profit_by_region(collection)["region"]) == {"South", "West"}
    assert set(segment_performance(collection)["customer_segment"]) == {"Consumer", "Corporate"}
    assert sales_by_category(collection)["total_sales"].is_monotonic_decreasing


def test_monthly_sales_sorted_and_complete(clean_df, collection):
    load_sales(clean_df, collection)
    monthly = monthly_sales(collection)
    assert list(monthly[["year", "month"]].itertuples(index=False, name=None)) == sorted(
        monthly[["year", "month"]].itertuples(index=False, name=None))
    assert monthly["total_sales"].sum() == pytest.approx(clean_df["sales"].sum(), abs=0.05)


def test_top_and_low_profit_products(clean_df, collection):
    load_sales(clean_df, collection)
    top = top_selling_products(collection, n=3)
    assert len(top) == 3 and top["total_sales"].is_monotonic_decreasing
    assert {"product_key", "product_name", "category"} <= set(top.columns)
    low = low_profit_products(collection, n=50)
    assert len(low) >= 1 and (low["total_profit"] < 0).all() and low["total_profit"].is_monotonic_increasing
    none_below = low_profit_products(collection, threshold=-1e9)      # nothing qualifies
    assert none_below.empty and "total_profit" in none_below.columns


def test_run_all_and_save(clean_df, collection, tmp_path):
    load_sales(clean_df, collection)
    results = run_all_aggregations(collection)
    assert len(results) == 7 and all(not f.empty for f in results.values())
    assert all(p.exists() for p in save_aggregations(results, tmp_path))


def test_fetch_sales_round_trip(clean_df, collection):
    load_sales(clean_df, collection)
    back = fetch_sales(collection)
    assert len(back) == len(clean_df) and "_id" not in back.columns
    assert pd.api.types.is_datetime64_any_dtype(back["order_date"])
    assert back["sales"].sum() == pytest.approx(clean_df["sales"].sum())


def test_verify_helpers(clean_df, collection):
    load_sales(clean_df, collection)
    info = verify_database(collection)
    assert info["document_count"] == len(clean_df) and info["first_order_date"] <= info["last_order_date"]
    assert verify_against_dataframe(collection, clean_df) == []
    tampered = clean_df.copy()
    tampered.loc[0, "sales"] += 500
    assert any("total_sales" in m for m in verify_against_dataframe(collection, tampered))


def test_unreachable_mongodb_gives_helpful_error():
    with pytest.raises(DatabaseConnectionError, match="Is MongoDB running"):
        get_client("mongodb://localhost:1", timeout_ms=300)


def test_invalid_uri_gives_helpful_error():
    with pytest.raises(DatabaseConnectionError, match="not a valid"):
        get_client("http://not-mongo")
