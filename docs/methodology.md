# Methodology and Design Decisions

This document explains *why* each step is done the way it is. It is written to help you explain the project in a viva.

## 1. Dataset
- A **real public dataset** (Kaggle Global Superstore) is used: 51,290 order lines, well above the 10,000 required.
  The popular US Superstore file has only 9,994 rows, so it would not meet the requirement.
- The CSV is not stored in Git; `data/raw/data_source.md` records the source, licence and limitations.
- `src/data_loader.py` reads it with an encoding fallback (the file is not UTF-8), accepts small column-name variants,
  and refuses to continue if required columns are missing, there are fewer than 10,000 rows, numbers are not numeric
  or dates cannot be parsed.

## 2. Cleaning (`src/data_cleaning.py`)
Principle: **log every decision and never delete something just because it is unusual.**
- Names become snake_case; `Segment` becomes `customer_segment` so it is never confused with K-Means clusters.
- Dates are day-first (dd-mm-yyyy). ISO dates are tried before the day-first fallback so `2012-08-01` is never read as 8 January.
- Exact duplicates are removed; rows missing a critical field are removed; missing discount becomes 0; missing labels become "Unknown".
- Validity rules: quantity above 0 and whole, sales not negative, discount between 0 and 1, profit not above sales.
- Columns more than 50% empty and not needed are dropped (Postal Code was 80.5% missing).
- **Outliers are investigated, not deleted.** Large orders and large losses are real events. They are handled by using
  medians, log scales and trimmed chart ranges instead.
- `product_key = product_id | product_name` because one product ID can belong to several names.
- Profit margin is profit divided by sales and is left empty when sales are 0. Estimated discount amount assumes
  sales are after discount.
- On this data set no rows were removed, so the stage mostly proved the data was clean.

## 3. MongoDB (`src/database.py`)
- One flat `sales` collection: the analysis needs reads and aggregations, not frequent updates to products or customers.
- `_id` is the original Row ID and loading uses an **upsert**, so reruns never duplicate (second run: 51,290 unchanged).
- Fields are converted to plain Python types and NaN becomes null, because BSON cannot store NaN reliably.
- Indexes support the grouped queries. After loading, MongoDB totals are compared with the cleaned data.

## 4. Exploratory analysis (`src/eda.py`)
- Every statement in `eda_findings.md` is built from calculated tables, so wording changes if the data changes.
- Profit distribution charts are trimmed to the 1st to 99th percentile (stated on the chart); sales are shown on a log axis.
- Discount analysis uses seven bands and two correlation measures. Spearman is more robust to skew than Pearson.
- Seasonality uses complete calendar years only, with an index where 1.00 is the average month.

## 5. Forecasting (`src/forecasting.py`)
**Aggregation.** Order lines are summed into one value per month (48 months).

**Split.** The last 12 months are the test set. Time series must never be shuffled because that would let the model
see the future.

**No leakage.** Features for month t use only months before t (lags 1, 2, 3 and 12, a rolling mean built with a one-month
shift, calendar month). A test changes month t and later values and checks that month t's features do not change.
Future forecasts never use actual future sales (there are none); they use earlier forecasts.

**Handling growth.** A Random Forest can only predict values inside the range it has seen, but sales grew about 25% a year.
So the models predict `sales / average of previous 12 months` and the result is multiplied back. This is the main design
decision in the forecasting step.

**Models.** Two baselines (last month; same month last year), Linear Regression and Random Forest (500 trees,
`min_samples_leaf = 2`, seed 42). No tuning was done because the 24 training rows are too few to tune honestly.

**Evaluation.** MAE, RMSE, R² and MAPE (zero months skipped). The test table is one month ahead. Because the
real forecast is recursive, a **recursive backtest** re-trains at seven start points inside the test year and forecasts
six months ahead, giving error by horizon.

**Rough range.** Forecast plus or minus 1.96 times the Random Forest test RMSE. It is simple and approximate.

**Safeguards.** The step refuses to run with fewer than 36 months, drops a partly recorded last month, and fills missing
months with 0.

## 6. Segmentation (`src/segmentation.py`)
- Customer identifiers are checked first (no missing IDs, at least 30 customers; a warning if most customers bought only once).
- Seven features per customer; recency is days from the customer's last order to the day after the last order in the data.
- Signed log transform (handles negative profit) then standardisation, because K-Means uses distances.
- k is tried from 2 to 8; the choice is the best silhouette in 3 to 6 (k = 2 usually splits only big from small).
- Clusters are numbered by median spend. Labels follow documented rules on measured values; "at-risk" is never used because
  the data cannot show future behaviour. Stability is checked with the adjusted Rand index over five restarts.
- PCA is used only to draw the cluster map.

## 7. Business insights (`src/business_insights.py`)
Each finding has Observation, Evidence, What it may mean, Recommendation and Caution. The text is generated from the
results, so a category is only called the profit leader if it is, a loss-making cluster appears only if one exists, and a small
forecast improvement is called "marginal". Tests check that wording follows the data and avoids claims of causation.

## 8. Excel and Power BI (`src/export_excel.py`)
- The workbook has clean one-header tables with no merged cells, so Power BI can import every sheet.
- Power BI uses a star schema (`FactSales` plus date, product, customer and region dimensions). Before saving, the code checks
  for duplicate keys, orphan rows and matching totals, and stops if any check fails.
- Results tables (forecast, metrics, clusters, insights) stay separate without relationships.

## 9. Pipeline (`src/run_pipeline.py`)
Eight steps run in order. If a step fails, later steps are marked SKIPPED (not run) and the final line says FAILED.
`--skip-mongodb` is the only way to skip a step; the summary then says "COMPLETED WITH SKIPPED STEPS" and never "SUCCESS".

## 10. Reproducibility
Fixed seed (42), relative paths through `pathlib` and `src/config.py`, pinned minimum library versions in `requirements.txt`,
no secrets in Git (`.env` is ignored, `.env.example` is provided) and automated tests for every module.
