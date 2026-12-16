# Small Business Sales Analytics Dashboard

End-to-end analytics project: data generation -> cleaning -> MongoDB -> EDA -> sales forecasting
(Random Forest) -> customer segmentation (K-Means) -> Excel reports -> Power BI dashboard.

> **Status:** Phases 1-9 of 12 complete (pipeline, Excel/Power BI data export, Power BI guide and DAX). The full README is written in Phase 11.

## Quick start (Windows PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
# Download Global_Superstore2.csv from Kaggle into data/raw/ (see "Dataset" below)
python -m src.data_loader
python -m src.data_cleaning
python -m src.database      # needs MongoDB running, see docs/mongodb_setup.md
python -m src.eda           # 16 charts, tables and outputs/reports/eda_findings.md
python -m src.forecasting   # results in outputs/predictions/ (see forecast_summary.md)
python -m src.segmentation  # K-Means customer segments, charts and outputs/reports/segmentation_findings.md
python -m src.business_insights   # needs the forecasting and segmentation steps first
python -m pytest -v
```

## Run everything with one command
```powershell
python -m src.run_pipeline                 # needs MongoDB running
python -m src.run_pipeline --skip-mongodb  # skips only the MongoDB step (reported as SKIPPED)
```
Outputs: `outputs/` (charts, tables, reports, predictions), `outputs/reports/sales_analytics_workbook.xlsx`, and `powerbi/dashboard_data/` (CSV files for Power BI).

## Dataset
Real data: **Global Superstore** from Kaggle (51,290 order lines, 24 columns).

1. Open https://www.kaggle.com/datasets/apoorvaappz/global-super-store-dataset (free login)
2. Click **Download**, unzip, and copy `Global_Superstore2.csv` into `data/raw/`
3. Run `python -m src.data_loader` to validate it and create `data/raw/dataset_summary.txt`

Licence, columns and limitations: see `data/raw/data_source.md`. The CSV itself is not committed to GitHub.
