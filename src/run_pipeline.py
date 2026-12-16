"""Run the whole project in the correct order with one command.

    python -m src.run_pipeline                     # full pipeline (MongoDB must be running)
    python -m src.run_pipeline --skip-mongodb      # same, but skip the MongoDB step (shown as SKIPPED)
    python -m src.run_pipeline --file "C:/path/Global_Superstore2.csv"

Steps: 1 validate raw data -> 2 clean + save -> 3 MongoDB -> 4 EDA -> 5 forecasting -> 6 segmentation
       -> 7 business insights -> 8 Excel workbook + Power BI files.

If a step fails, the pipeline stops, the later steps are marked SKIPPED (not run), and the final summary
says FAILED. A failed step is never reported as success. Every step can also be run on its own
(for example `python -m src.eda`) when you want to debug one part.
"""
from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass
from typing import Callable

from src import config


class StepSkipped(Exception):
    """Raised by a step that was skipped on purpose (for example by a command-line option)."""


@dataclass
class StepResult:
    name: str
    status: str            # OK, FAILED or SKIPPED
    seconds: float
    detail: str


# ------------------------------------------------------------------ steps
def step_validate(ctx: dict) -> str:
    from src.data_loader import load_raw_data, validate_dataset
    raw = load_raw_data(ctx.get("file"))
    info = validate_dataset(raw)
    return f"{info['rows']:,} rows x {info['columns']} columns, all required columns present"


def step_clean(ctx: dict) -> str:
    from src.data_cleaning import load_clean_data, run_cleaning
    result = run_cleaning(ctx.get("file"))
    ctx["df"] = load_clean_data()
    return f"{result['rows_before']:,} -> {result['rows_after']:,} rows; saved to data/processed/"


def step_mongodb(ctx: dict) -> str:
    if ctx.get("skip_mongodb"):
        raise StepSkipped("skipped because --skip-mongodb was given")
    from src import database
    client = database.get_client()
    try:
        collection = database.get_sales_collection(client)
        database.create_indexes(collection)
        stats = database.load_sales(ctx["df"], collection)
        problems = database.verify_against_dataframe(collection, ctx["df"])
        if problems:
            raise RuntimeError("MongoDB totals do not match the cleaned data: " + "; ".join(problems))
        database.save_aggregations(database.run_all_aggregations(collection))
    finally:
        client.close()
    return (f"{stats['total_in_collection']:,} documents ({stats['newly_inserted']:,} new, {stats['updated']:,} updated, "
            f"{stats['unchanged']:,} unchanged); totals match the cleaned data")


def step_eda(ctx: dict) -> str:
    from src.eda import run_eda
    result = run_eda(ctx["df"])
    return f"{len(result['charts'])} charts, {len(result['tables'])} tables, findings report"


def step_forecasting(ctx: dict) -> str:
    from src.forecasting import MODEL_LABELS, run_forecasting
    result = run_forecasting(ctx["df"])
    m = result["metrics"].set_index("model")
    rf = m.loc[MODEL_LABELS["random_forest"]]
    return f"Random Forest test RMSE {rf['RMSE']:,.0f}, R2 {rf['R2']:.3f}; {len(result['future'])}-month forecast"


def step_segmentation(ctx: dict) -> str:
    from src.segmentation import run_segmentation
    result = run_segmentation(ctx["df"])
    return f"{result['check']['customers']:,} customers in {result['chosen_k']} clusters"


def step_insights(ctx: dict) -> str:
    from src.business_insights import run_insights
    result = run_insights(ctx["df"])
    return f"{len(result['insights'])} findings written"


def step_export(ctx: dict) -> str:
    from src.export_excel import export_all
    result = export_all(ctx["df"])
    return f"workbook with {len(result['sheets'])} sheets; {len(result['csv_rows'])} Power BI CSV files"


STEPS: list[tuple[str, Callable[[dict], str]]] = [
    ("1. Validate raw data", step_validate),
    ("2. Clean data and engineer features", step_clean),
    ("3. Load into MongoDB and verify", step_mongodb),
    ("4. Exploratory data analysis", step_eda),
    ("5. Sales forecasting", step_forecasting),
    ("6. Customer segmentation", step_segmentation),
    ("7. Business insights", step_insights),
    ("8. Excel workbook and Power BI files", step_export),
]


# ----------------------------------------------------------- orchestration
def run_steps(steps: list[tuple[str, Callable[[dict], str]]], ctx: dict) -> list[StepResult]:
    """Run steps in order. After a failure, the remaining steps are SKIPPED and not executed."""
    results: list[StepResult] = []
    failed = False
    for name, func in steps:
        if failed:
            results.append(StepResult(name, "SKIPPED", 0.0, "not run because an earlier step failed"))
            continue
        start = time.perf_counter()
        try:
            detail = func(ctx)
            results.append(StepResult(name, "OK", time.perf_counter() - start, detail))
        except StepSkipped as skip:
            results.append(StepResult(name, "SKIPPED", time.perf_counter() - start, str(skip)))
        except Exception as exc:                                     # noqa: BLE001 - report every failure clearly
            results.append(StepResult(name, "FAILED", time.perf_counter() - start, f"{type(exc).__name__}: {exc}"))
            failed = True
    return results


def overall_status(results: list[StepResult]) -> str:
    if any(r.status == "FAILED" for r in results):
        return "FAILED"
    if any(r.status == "SKIPPED" for r in results):
        return "COMPLETED WITH SKIPPED STEPS"
    return "SUCCESS"


def format_summary(results: list[StepResult]) -> str:
    lines = ["", "=" * 78, "PIPELINE SUMMARY", "=" * 78]
    for r in results:
        lines.append(f"[{r.status:<7}] {r.name:<42} {r.seconds:6.1f}s")
        lines.append(f"           {r.detail}")
    status = overall_status(results)
    lines += ["-" * 78, f"RESULT: {status}"]
    failed = [r for r in results if r.status == "FAILED"]
    if failed:
        lines.append(f"Fix the problem in '{failed[0].name}', then run the pipeline again. "
                     "Earlier steps' files are still saved.")
        if "MongoDB" in failed[0].name:
            lines.append("No MongoDB available? Run:  python -m src.run_pipeline --skip-mongodb")
    elif status != "SUCCESS":
        lines.append("Skipped steps were not run; the project is not fully executed.")
    else:
        lines.append(f"Workbook: {config.EXCEL_FILE}")
        lines.append(f"Power BI files: {config.POWERBI_DATA_DIR}")
    return "\n".join(lines)


def main(argv: list[str] | None = None, steps=None) -> int:
    parser = argparse.ArgumentParser(description="Run the complete Small Business Sales Analytics pipeline.")
    parser.add_argument("--file", help="path to Global_Superstore2.csv/.xlsx (default: data/raw/)")
    parser.add_argument("--skip-mongodb", action="store_true", help="skip the MongoDB step (reported as SKIPPED)")
    args = parser.parse_args(argv)
    config.ensure_directories()
    ctx = {"file": args.file, "skip_mongodb": args.skip_mongodb}
    results = run_steps(steps or STEPS, ctx)
    print(format_summary(results))
    return 1 if overall_status(results) == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
