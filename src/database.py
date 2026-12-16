"""MongoDB integration (PyMongo): safe repeatable loading, indexes and aggregation queries.

Database : small_business_sales      (created automatically on first write)
Collection: sales                    (one document per cleaned order line)

Run from the project root (MongoDB must be running):
    python -m src.database               # load cleaned data, verify, run all aggregations
    python -m src.database --ping        # only test the connection
    python -m src.database --reset       # empty the collection first, then reload
    python -m src.database --skip-load   # only verify + aggregate what is already stored

Re-running is safe: every document gets a stable `_id` (the original Row ID) and is
written with an "upsert", so a second run updates documents instead of duplicating them.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pymongo import ASCENDING, MongoClient, ReplaceOne
from pymongo.collection import Collection
from pymongo.errors import ConfigurationError, OperationFailure, PyMongoError, ServerSelectionTimeoutError

from src import config
from src.data_cleaning import load_clean_data

INDEX_FIELDS = ["order_date", "category", "region", "customer_segment", "customer_id", "product_key"]
METRICS = ["total_sales", "total_profit", "total_quantity", "line_items"]


class DatabaseConnectionError(RuntimeError):
    """Raised when MongoDB cannot be reached or rejects the connection."""


# ------------------------------------------------------------ connection
def get_client(uri: str | None = None, timeout_ms: int | None = None) -> MongoClient:
    """Connect to MongoDB and verify the connection with a ping."""
    uri = uri or config.MONGO_URI
    timeout = timeout_ms or config.MONGO_TIMEOUT_MS
    client: MongoClient | None = None
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=timeout)
        client.admin.command("ping")
        return client
    except ServerSelectionTimeoutError as exc:
        if client is not None:
            client.close()
        raise DatabaseConnectionError(
            f"Could not reach MongoDB at '{uri}' within {timeout} ms.\n"
            "  - Is MongoDB running?  PowerShell:  Get-Service MongoDB   (start it with: net start MongoDB)\n"
            "  - Is MONGO_URI in your .env correct?  Default: mongodb://localhost:27017"
        ) from exc
    except (ConfigurationError, ValueError) as exc:
        raise DatabaseConnectionError(f"MONGO_URI '{uri}' is not a valid MongoDB connection string: {exc}") from exc
    except OperationFailure as exc:
        raise DatabaseConnectionError(f"MongoDB rejected the connection (check username/password): {exc}") from exc


def get_sales_collection(client: MongoClient, db_name: str | None = None) -> Collection:
    """Select the database and sales collection (MongoDB creates them on first insert)."""
    return client[db_name or config.MONGO_DB_NAME][config.SALES_COLLECTION]


def create_indexes(collection: Collection) -> list[str]:
    """Create indexes that speed up the aggregation queries. Safe to call repeatedly."""
    return [collection.create_index([(field, ASCENDING)]) for field in INDEX_FIELDS]


def reset_collection(collection: Collection) -> None:
    """Delete all documents (and indexes) from the collection."""
    collection.drop()


# --------------------------------------------------------------- loading
def make_record_ids(df: pd.DataFrame) -> list[Any]:
    """Stable ids: the original Row ID when unique, otherwise a hash of the core values."""
    if "row_id" in df.columns and df["row_id"].notna().all() and df["row_id"].is_unique:
        return [int(x) for x in df["row_id"]]
    cols = [c for c in config.CLEAN_CORE_COLUMNS if c in df.columns]
    keys = df[cols].astype(str).agg("|".join, axis=1)
    digest = keys.map(lambda s: hashlib.sha1(s.encode("utf-8")).hexdigest())
    occurrence = digest.groupby(digest).cumcount()          # keeps identical rows distinct
    return [f"{d}-{n}" for d, n in zip(digest, occurrence)]


def _to_python(value: Any) -> Any:
    """Convert pandas/NumPy values into types MongoDB (BSON) accepts; NaN/NaT -> None."""
    if value is None or value is pd.NaT or value is pd.NA:
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if np.isnan(value) else float(value)
    return value


def dataframe_to_documents(df: pd.DataFrame) -> list[dict]:
    ids = make_record_ids(df)
    docs = []
    for record_id, record in zip(ids, df.to_dict("records")):
        doc = {"_id": record_id}                       # _id first, as MongoDB stores it, so an
        doc.update({key: _to_python(val) for key, val in record.items()})   # identical rerun is "unchanged"
        docs.append(doc)
    return docs


def load_sales(df: pd.DataFrame, collection: Collection, batch_size: int = 5000) -> dict:
    """Upsert every row. Running this twice does NOT create duplicates."""
    docs = dataframe_to_documents(df)
    inserted = updated = matched = 0
    for start in range(0, len(docs), batch_size):
        batch = docs[start:start + batch_size]
        ops = [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in batch]
        result = collection.bulk_write(ops, ordered=False)
        inserted += result.upserted_count
        updated += result.modified_count
        matched += result.matched_count
    return {
        "documents_sent": len(docs), "newly_inserted": inserted, "updated": updated,
        "unchanged": matched - updated, "total_in_collection": collection.count_documents({}),
    }


def fetch_sales(collection: Collection, query: dict | None = None) -> pd.DataFrame:
    """Read documents back into a pandas DataFrame."""
    rows = list(collection.find(query or {}, {"_id": 0}))
    return pd.DataFrame(rows)


# ---------------------------------------------------------- aggregations
def _group_pipeline(keys: dict[str, str], first_fields: list[str] | None = None) -> list[dict]:
    """$group by the given fields and sum the metrics; $project flattens the result."""
    first_fields = first_fields or []
    group = {
        "_id": {out: f"${src}" for out, src in keys.items()},
        "total_sales": {"$sum": "$sales"},
        "total_profit": {"$sum": "$profit"},
        "total_quantity": {"$sum": "$quantity"},
        "line_items": {"$sum": 1},
    }
    group.update({f: {"$first": f"${f}"} for f in first_fields})
    project = {"_id": 0}
    project.update({out: f"$_id.{out}" for out in keys})
    project.update({f: 1 for f in first_fields})
    project.update({m: 1 for m in METRICS})
    return [{"$group": group}, {"$project": project}]


PRODUCT_COLUMNS = ["product_key", "product_name", "category", "sub_category", *METRICS, "profit_margin"]


def _finish(rows: list[dict], sort_by: list[str] | None = None, ascending: bool | list[bool] = True,
            empty_columns: list[str] | None = None) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=empty_columns) if empty_columns else df
    for col in ("total_sales", "total_profit"):
        df[col] = df[col].astype(float).round(2)
    df["profit_margin"] = (df["total_profit"] / df["total_sales"].where(df["total_sales"] > 0)).round(4)
    if sort_by:
        df = df.sort_values(sort_by, ascending=ascending, kind="stable")
    return df.reset_index(drop=True)


def total_sales_and_profit(collection: Collection) -> pd.DataFrame:
    """1. Overall KPIs: sales, profit, orders, customers, quantity."""
    pipeline = [
        {"$group": {"_id": None, "total_sales": {"$sum": "$sales"}, "total_profit": {"$sum": "$profit"},
                    "total_quantity": {"$sum": "$quantity"}, "line_items": {"$sum": 1},
                    "orders": {"$addToSet": "$order_id"}, "customers": {"$addToSet": "$customer_id"}}},
        {"$project": {"_id": 0, "total_sales": 1, "total_profit": 1, "total_quantity": 1, "line_items": 1,
                      "total_orders": {"$size": "$orders"}, "total_customers": {"$size": "$customers"}}},
    ]
    df = pd.DataFrame(list(collection.aggregate(pipeline)))
    if df.empty:
        return df
    df["total_sales"] = df["total_sales"].astype(float).round(2)
    df["total_profit"] = df["total_profit"].astype(float).round(2)
    df["profit_margin"] = (df["total_profit"] / df["total_sales"]).round(4)
    df["average_order_value"] = (df["total_sales"] / df["total_orders"]).round(2)
    return df


def sales_by_category(collection: Collection) -> pd.DataFrame:
    """2. Sales, profit and margin per category."""
    return _finish(list(collection.aggregate(_group_pipeline({"category": "category"}))),
                   ["total_sales"], False)


def profit_by_region(collection: Collection) -> pd.DataFrame:
    """3. Sales, profit and margin per region."""
    return _finish(list(collection.aggregate(_group_pipeline({"region": "region"}))),
                   ["total_profit"], False)


def monthly_sales(collection: Collection) -> pd.DataFrame:
    """4. Sales and profit per calendar month (year + month)."""
    rows = list(collection.aggregate(_group_pipeline({"year": "year", "month": "month"})))
    return _finish(rows, ["year", "month"], True)


def segment_performance(collection: Collection) -> pd.DataFrame:
    """5. Performance of the dataset's customer segments (Consumer / Corporate / Home Office)."""
    return _finish(list(collection.aggregate(_group_pipeline({"customer_segment": "customer_segment"}))),
                   ["total_sales"], False)


def top_selling_products(collection: Collection, n: int = 10) -> pd.DataFrame:
    """6. Top n products by sales (grouped by product_key because product_id is reused)."""
    pipeline = _group_pipeline({"product_key": "product_key"}, ["product_name", "category", "sub_category"])
    pipeline += [{"$sort": {"total_sales": -1}}, {"$limit": int(n)}]
    return _finish(list(collection.aggregate(pipeline)), ["total_sales"], False, PRODUCT_COLUMNS)


def low_profit_products(collection: Collection, n: int = 10, threshold: float = 0.0) -> pd.DataFrame:
    """7. Products whose total profit is below `threshold` (default 0 = loss-making), worst first."""
    pipeline = _group_pipeline({"product_key": "product_key"}, ["product_name", "category", "sub_category"])
    pipeline += [{"$match": {"total_profit": {"$lt": float(threshold)}}},
                 {"$sort": {"total_profit": 1}}, {"$limit": int(n)}]
    return _finish(list(collection.aggregate(pipeline)), ["total_profit"], True, PRODUCT_COLUMNS)


def run_all_aggregations(collection: Collection) -> dict[str, pd.DataFrame]:
    return {
        "mongodb_kpis": total_sales_and_profit(collection),
        "mongodb_sales_by_category": sales_by_category(collection),
        "mongodb_profit_by_region": profit_by_region(collection),
        "mongodb_monthly_sales": monthly_sales(collection),
        "mongodb_segment_performance": segment_performance(collection),
        "mongodb_top_products": top_selling_products(collection),
        "mongodb_low_profit_products": low_profit_products(collection),
    }


def save_aggregations(results: dict[str, pd.DataFrame], folder: Path = config.TABLES_DIR) -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, frame in results.items():
        path = folder / f"{name}.csv"
        frame.to_csv(path, index=False)
        paths.append(path)
    return paths


# ---------------------------------------------------------- verification
def verify_database(collection: Collection) -> dict:
    """Quick facts about what is stored."""
    first = collection.find_one(sort=[("order_date", 1)])
    last = collection.find_one(sort=[("order_date", -1)])
    return {
        "database": collection.database.name, "collection": collection.name,
        "document_count": collection.count_documents({}),
        "indexes": sorted(collection.index_information().keys()),
        "first_order_date": first["order_date"] if first else None,
        "last_order_date": last["order_date"] if last else None,
    }


def verify_against_dataframe(collection: Collection, df: pd.DataFrame, tolerance: float = 0.01) -> list[str]:
    """Compare MongoDB totals with pandas totals. Returns a list of mismatches (empty = all good)."""
    kpi = total_sales_and_profit(collection)
    if kpi.empty:
        return ["Collection is empty"]
    row = kpi.iloc[0]
    checks = {
        "documents": (collection.count_documents({}), len(df)),
        "total_sales": (row["total_sales"], round(float(df["sales"].sum()), 2)),
        "total_profit": (row["total_profit"], round(float(df["profit"].sum()), 2)),
        "total_orders": (row["total_orders"], df["order_id"].nunique()),
        "total_customers": (row["total_customers"], df["customer_id"].nunique()),
    }
    return [f"{name}: MongoDB={mongo} vs pandas={pandas_value}"
            for name, (mongo, pandas_value) in checks.items() if abs(float(mongo) - float(pandas_value)) > tolerance]


# ------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load cleaned sales data into MongoDB and run aggregations.")
    parser.add_argument("--ping", action="store_true", help="only test the MongoDB connection")
    parser.add_argument("--reset", action="store_true", help="empty the collection before loading")
    parser.add_argument("--skip-load", action="store_true", help="do not load; only verify and aggregate")
    args = parser.parse_args(argv)

    try:
        client = get_client()
    except DatabaseConnectionError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(f"[OK] Connected to MongoDB at {config.MONGO_URI}")
    if args.ping:
        return 0

    collection = get_sales_collection(client)
    df = None
    try:
        if args.reset:
            reset_collection(collection)
            print("[OK] Collection reset")
        if not args.skip_load:
            df = load_clean_data()
            create_indexes(collection)
            stats = load_sales(df, collection)
            print(f"[OK] Load finished: {stats}")
        else:
            create_indexes(collection)
            try:
                df = load_clean_data()
            except FileNotFoundError:
                df = None

        info = verify_database(collection)
        print(f"[OK] {info['database']}.{info['collection']}: {info['document_count']:,} documents, "
              f"orders from {info['first_order_date']} to {info['last_order_date']}")
        print(f"     indexes: {', '.join(info['indexes'])}")
        if df is not None:
            problems = verify_against_dataframe(collection, df)
            if problems:
                print("[WARNING] MongoDB and cleaned CSV disagree:\n  " + "\n  ".join(problems))
                return 1
            print("[OK] MongoDB totals match the cleaned CSV (rows, sales, profit, orders, customers)")

        results = run_all_aggregations(collection)
        paths = save_aggregations(results)
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            for name, frame in results.items():
                print(f"\n--- {name} ---")
                print(frame.head(10).to_string(index=False))
        print(f"\n[OK] {len(paths)} aggregation tables saved to {config.TABLES_DIR}")
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    except PyMongoError as exc:
        print(f"[ERROR] MongoDB operation failed: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
