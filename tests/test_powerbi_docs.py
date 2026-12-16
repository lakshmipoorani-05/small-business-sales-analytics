"""Phase 9 tests: the Power BI documents must match the real exported tables and columns.

No Power BI file can be created by this project, so these tests check what CAN be checked: that every
table/column in the DAX formulas and the guide exists, that required measures are present and that the
data model document matches the exported star schema.
"""
import json
import re

import pytest

from src import config
from src.eda import DISCOUNT_LABELS
from src.export_excel import POWERBI_REQUIRED_COLUMNS, build_powerbi_tables, load_export_inputs
from src.forecasting import MODEL_LABELS

POWERBI = config.PROJECT_ROOT / "powerbi"
DOCS = config.PROJECT_ROOT / "docs"
TABLE_TO_CSV = {"FactSales": "fact_sales", "DimDate": "dim_date", "DimProduct": "dim_product",
                "DimCustomer": "dim_customer", "DimRegion": "dim_region", "Forecast": "forecast_combined",
                "ModelMetrics": "model_metrics", "TestPredictions": "test_predictions",
                "ClusterSummary": "cluster_summary", "BusinessInsights": "business_insights"}
TABLE_PATTERN = "|".join(TABLE_TO_CSV)
STAR_CSVS = set(POWERBI_REQUIRED_COLUMNS)
REQUIRED_MEASURES = ["Total Sales", "Total Profit", "Total Orders", "Total Customers", "Average Order Value",
                     "Profit Margin", "Total Quantity"]


def read(path):
    return path.read_text(encoding="utf-8")


def dax_definitions():
    """Return (name, is_calculated_column, table, body) for every ```dax block."""
    out = []
    for block in re.findall(r"```dax\n(.*?)```", read(POWERBI / "dax_measures.md"), flags=re.S):
        lines = [ln for ln in block.splitlines() if not ln.strip().startswith("//")]
        head, body = "\n".join(lines).strip().split("=", 1)
        head = head.strip()
        m = re.fullmatch(rf"({TABLE_PATTERN})\[([^\]]+)\]", head)
        out.append((m.group(2), True, m.group(1), body) if m else (head, False, None, body))
    return out


@pytest.fixture(scope="module")
def columns(df, workspace):
    inputs = load_export_inputs(workspace / "pred", workspace / "tables")
    frames = {**build_powerbi_tables(df, inputs["customer_segments"]),
              "forecast_combined": inputs["forecast_combined"], "model_metrics": inputs["model_metrics"],
              "test_predictions": inputs["test_predictions"], "cluster_summary": inputs["cluster_summary"],
              "business_insights": inputs["business_insights"]}
    cols = {table: set(frames[csv].columns) for table, csv in TABLE_TO_CSV.items()}
    for name, is_col, table, _ in dax_definitions():
        if is_col:
            cols[table].add(name)                                  # calculated columns created inside Power BI
    return cols, inputs


def test_dax_file_has_definitions_and_unique_measure_names():
    defs = dax_definitions()
    measures = [name for name, is_col, *_ in defs if not is_col]
    assert len(measures) >= 25 and len(measures) == len(set(measures))
    assert {name for name, is_col, *_ in defs if is_col} == {"Discount Band", "Discount Band Order"}


def test_required_measures_exist():
    measures = {name for name, is_col, *_ in dax_definitions() if not is_col}
    assert set(REQUIRED_MEASURES) <= measures


def test_every_table_column_reference_in_dax_exists(columns):
    cols, _ = columns
    for name, _is_col, _table, body in dax_definitions():
        for table, column in re.findall(rf"\b({TABLE_PATTERN})\[([^\]]+)\]", body):
            assert column in cols[table], f"{name}: {table}[{column}] does not exist in the exported data"


def test_every_measure_reference_is_defined():
    defs = dax_definitions()
    measures = {name for name, is_col, *_ in defs if not is_col}
    for name, _is_col, _table, body in defs:
        for ref in re.findall(r"(?<![\w\]])\[([^\]]+)\]", body):
            assert ref in measures, f"{name} uses [{ref}] which is not defined"


def test_every_reference_in_the_guide_exists(columns):
    cols, _ = columns
    refs = re.findall(rf"\b({TABLE_PATTERN})\[([^\]]+)\]", read(POWERBI / "dashboard_guide.md"))
    assert len(refs) > 40
    for table, column in refs:
        assert column in cols[table], f"guide mentions {table}[{column}] which does not exist"


def test_literal_values_in_dax_match_the_real_data(columns):
    _, inputs = columns
    dax = read(POWERBI / "dax_measures.md")
    assert MODEL_LABELS["random_forest"] in dax
    assert set(inputs["forecast_combined"]["record_type"]) == {"Actual", "Test prediction", "Future forecast"}
    for value in ("Actual", "Test prediction", "Future forecast"):
        assert f'"{value}"' in dax
    for label in DISCOUNT_LABELS:
        assert f'"{label}"' in dax                                  # same discount bands as the EDA


def test_guide_has_all_five_pages_and_is_honest_about_pbix():
    guide = read(POWERBI / "dashboard_guide.md")
    for heading in ("Page 1: Executive Overview", "Page 2: Sales Analysis", "Page 3: Profitability Analysis",
                    "Page 4: Customer Analytics", "Page 5: Sales Forecast"):
        assert f"### {heading}" in guide
    assert "No `.pbix`" in guide and "Save and screenshots" in guide
    for table in TABLE_TO_CSV:
        assert f"`{table}`" in guide                                # each table has a rename instruction
    for csv in TABLE_TO_CSV.values():
        assert f"`{csv}" in guide


def test_data_model_doc_matches_exported_star_schema(df, workspace):
    inputs = load_export_inputs(workspace / "pred", workspace / "tables")
    star = build_powerbi_tables(df, inputs["customer_segments"])
    text = read(DOCS / "data_model.md")
    assert text.count("```mermaid") == 2 and "erDiagram" in text and "flowchart" in text
    for table, csv in TABLE_TO_CSV.items():
        if csv not in STAR_CSVS:
            continue
        block = re.search(rf"{table} \{{(.*?)\}}", text, flags=re.S)
        assert block, f"{table} missing from the ER diagram"
        for column in star[csv].columns:
            assert re.search(rf"\b{column}\b", block.group(1)), f"{table}.{column} missing from the ER diagram"
    assert "small_business_sales" in text and "`sales`" in text


def test_theme_file_is_valid_json():
    theme = json.loads(read(POWERBI / "theme.json"))
    assert theme["name"] and len(theme["dataColors"]) >= 5
    assert all(re.fullmatch(r"#[0-9A-Fa-f]{6}", c) for c in theme["dataColors"])
