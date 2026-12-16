"""Central configuration: paths, constants and MongoDB settings.

Every other module imports from here so that file names, column names and
paths stay consistent across the whole project.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Project root = the folder that contains "src/"
PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]

# Read variables from .env (if it exists) into the environment
load_dotenv(PROJECT_ROOT / ".env")

# ---------------------------------------------------------------- folders
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
CHARTS_DIR = OUTPUTS_DIR / "charts"
PREDICTIONS_DIR = OUTPUTS_DIR / "predictions"
REPORTS_DIR = OUTPUTS_DIR / "reports"
TABLES_DIR = OUTPUTS_DIR / "tables"
POWERBI_DIR = PROJECT_ROOT / "powerbi"
POWERBI_DATA_DIR = POWERBI_DIR / "dashboard_data"
DOCS_DIR = PROJECT_ROOT / "docs"

ALL_DIRS = [
    RAW_DIR, PROCESSED_DIR, CHARTS_DIR, PREDICTIONS_DIR,
    REPORTS_DIR, TABLES_DIR, POWERBI_DATA_DIR, DOCS_DIR,
]

# ------------------------------------------------------------ file names
# Real dataset downloaded from Kaggle (Global Superstore) - see data/raw/data_source.md
RAW_SALES_FILE = RAW_DIR / "Global_Superstore2.csv"
RAW_SALES_FILE_XLSX = RAW_DIR / "Global_Superstore2.xlsx"   # accepted as an alternative
RAW_SUMMARY_FILE = RAW_DIR / "dataset_summary.txt"

KAGGLE_DATASET_SLUG = "apoorvaappz/global-super-store-dataset"
KAGGLE_DATASET_URL = "https://www.kaggle.com/datasets/apoorvaappz/global-super-store-dataset"

# ----------------------------------------------------------- data schema
# Canonical RAW column names (as in the Kaggle file). The loader maps small
# spelling variants (e.g. "order_id", "sub_category") onto these names.
RAW_REQUIRED_COLUMNS = [
    "Order ID", "Order Date", "Product ID", "Product Name", "Category",
    "Sub-Category", "Customer ID", "Segment", "Region", "State",
    "City", "Quantity", "Sales", "Discount", "Profit",
]
NUMERIC_COLUMNS = ["Quantity", "Sales", "Discount", "Profit"]

# ----------------------------------------------------- processed outputs
CLEAN_SALES_FILE = PROCESSED_DIR / "sales_clean.csv"
EXCEL_FILE = REPORTS_DIR / "sales_analytics_workbook.xlsx"
QUALITY_BEFORE_FILE = PROCESSED_DIR / "data_quality_before.csv"
QUALITY_AFTER_FILE = PROCESSED_DIR / "data_quality_after.csv"
QUALITY_OVERALL_FILE = PROCESSED_DIR / "data_quality_overall.csv"
CLEANING_LOG_FILE = PROCESSED_DIR / "cleaning_log.csv"
OUTLIER_SUMMARY_FILE = PROCESSED_DIR / "outlier_summary.csv"
DATA_DICTIONARY_FILE = PROCESSED_DIR / "data_dictionary.csv"

# Column names of the CLEANED data (snake_case). Every later phase uses these names.
CLEAN_CORE_COLUMNS = [
    "order_id", "order_date", "product_id", "product_name", "category",
    "sub_category", "customer_id", "customer_segment", "region", "state",
    "city", "quantity", "sales", "discount", "profit",
]
CLEAN_FEATURE_COLUMNS = [
    "year", "month", "month_name", "quarter", "order_month", "profit_margin",
    "sales_per_unit", "discount_amount", "is_loss_making", "product_key",
]
CLEAN_REQUIRED_COLUMNS = CLEAN_CORE_COLUMNS + CLEAN_FEATURE_COLUMNS
CLEAN_DATE_COLUMNS = ["order_date", "ship_date", "order_month"]

MIN_ROWS = 10_000          # project requirement
RANDOM_SEED = 42           # used later for ML models (reproducible results)
CURRENCY = "USD"

# ---------------------------------------------------------------- MongoDB
MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME: str = os.getenv("MONGO_DB_NAME", "small_business_sales")
MONGO_TIMEOUT_MS: int = int(os.getenv("MONGO_TIMEOUT_MS", "3000"))
SALES_COLLECTION = "sales"


def ensure_directories() -> None:
    """Create all project folders if they do not exist."""
    for folder in ALL_DIRS:
        folder.mkdir(parents=True, exist_ok=True)
