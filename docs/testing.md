# Testing

## How to run
From the project folder with the virtual environment active:

```powershell
python -m pytest -q       # short output
python -m pytest -v       # one line per test
```

The suite takes about 80 seconds and prints nothing while it works. Do not press Ctrl+C. A healthy run ends with a line
such as `NNN passed in 77.52s`.

## How to read the result
| Output | Meaning |
|---|---|
| `passed` only | Every check succeeded |
| `failed` | A check found a problem; the output shows which test and the line that failed |
| `error` | The test could not start (for example a missing module or wrong folder) |
| `KeyboardInterrupt` | You pressed Ctrl+C; the run was stopped, not failed |
| `ImportPathMismatchError` | You ran pytest from the wrong folder; `cd` into the project folder |

## What is tested
| File | Tests | Checks |
|---|---|---|
| `test_data_loader.py` | 9 | valid data, missing columns, too few rows, non-numeric values, bad dates, column spelling, encoding, missing file |
| `test_data_cleaning.py` | 15 | column names, day-first dates, duplicates, label case, invalid rows, missing-value policy, dropped empty column, profit margin and zero sales, features, outliers kept, output files |
| `test_database.py` | 15 | NaN and type conversion, stable IDs, repeat imports do not duplicate, updates, indexes, all seven aggregations against pandas, connection errors |
| `test_eda.py` | 12 | tables add up, yearly growth, seasonality uses full years, discount bands, correlations, findings follow the data, charts and files written |
| `test_forecasting.py` | 16 | monthly totals, partial month, features use only the past, chronological split, metrics, recursive forecast, no future actuals, backtest, Power BI labels |
| `test_segmentation.py` | 13 | customer features, scaling, k choice, cluster order, stability, label rules (including loss-making), reproducibility |
| `test_business_insights.py` | 12 | five parts per finding, wording follows the data, no overclaiming, forecast and cluster findings, clear errors |
| `test_export_excel.py` | 13 | required sheets, formats, KPIs, row-limit note, clean tables, star-schema keys, calendar, totals, files |
| `test_run_pipeline.py` | 6 | order of steps, stop on failure, skipped is not success, exit codes |
| `test_powerbi_docs.py` | 9 | every DAX table and column exists, required measures, literals match data, five pages in guide, data model matches export, theme file |
| `test_documentation.py` | 9 | README sections and links, report structure, AI/LLM declaration present, placeholders kept |

## Honest notes about the tests
- Tests use **small artificial data** written inside the tests. They check the code logic, not the business results.
- MongoDB tests use an in-memory test database (`mongomock`). The real MongoDB was exercised by running the full pipeline,
  which loads, verifies and reloads the real data.
- The Power BI `.pbix` cannot be tested by code. The documentation tests only check that the formulas and guide use real tables and columns.
- Run-time checks inside the pipeline also protect the results: MongoDB totals are compared with the cleaned data,
  and the Power BI tables are checked for duplicate keys, orphan rows and matching totals.

## Evidence recorded during development
- Full pipeline on the real Kaggle data: all 8 steps OK, `RESULT: SUCCESS`.
- A second load into MongoDB: 0 new, 0 updated, 51,290 unchanged.
- Pipeline without MongoDB running (checked on an artificial copy): stopped at step 3, later steps SKIPPED, exit code 1.
