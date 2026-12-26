# GitHub Guide

## Repository description (paste into the "About" box)
End-to-end retail sales analytics: pandas cleaning, MongoDB, EDA, Random Forest sales forecasting, K-Means customer
segmentation, Excel reports and a Power BI-ready data model.

**Topics:** `data-analytics`, `python`, `mongodb`, `power-bi`, `machine-learning`, `time-series-forecasting`,
`k-means`, `pandas`, `business-intelligence`.

## What goes to GitHub, and what does not
| Commit | Do not commit |
|---|---|
| `src/`, `tests/`, `docs/`, `powerbi/*.md`, `powerbi/theme.json`, `README.md`, `requirements.txt`, `.env.example`, `.gitignore` | `.env` (secrets), `.venv/`, the raw Kaggle CSV, generated CSV and Excel files, charts |
| `data/raw/data_source.md` (source and licence) | anything larger than 100 MB (GitHub's limit) |
| `docs/images/*.png` dashboard screenshots | |
| `powerbi/*.pbix` is allowed (a few MB) | |

`.gitignore` already excludes the unwanted items. Always run `git status` before committing and read the list.

## Suggested commit structure
1. `Phase 1: project structure, config, Kaggle dataset loader, tests`
2. `Phase 2: cleaning pipeline, feature engineering, data-quality reports`
3. `Phase 3: MongoDB integration with repeat-safe loading and aggregations`
4. `Phase 4: exploratory analysis, charts and findings report`
5. `Phase 5: sales forecasting with baselines and recursive backtest`
6. `Phase 6: K-Means customer segmentation`
7. `Phase 7: automated business insights`
8. `Phase 8: Excel workbook, Power BI data model and one-command pipeline`
9. `Phase 9: Power BI guide, DAX measures and data model documentation`
10. `Docs: README, project report, methodology and testing notes`
11. `Add Power BI dashboard file and screenshots`

(The first push may contain several phases at once; later changes can follow this style.)

## First upload
```powershell
git init
git add .
git status
git commit -m "Phases 1-9: pipeline, MongoDB, EDA, forecasting, segmentation, insights, Excel and Power BI data"
git branch -M main
git remote add origin https://github.com/lakshmipoorani-05/small-business-sales-analytics.git
git push -u origin main
```
Create the empty repository on github.com first (no README, `.gitignore` or licence).

## Later updates
```powershell
git status
git add .
git commit -m "Describe what changed"
git push
```

## Adding the Power BI file and screenshots
Save `Small_Business_Sales_Dashboard.pbix` in `powerbi/` and the five screenshots in `docs/images/`, then add the images to
the README table (replace "(to be added)" in each row with an image link to the matching file in `docs/images/`)
and commit.

## Licence of the data
Copy the dataset licence from the Kaggle page into `data/raw/data_source.md` before publishing. Decide on a licence for your own
code (for example MIT) only if you want others to reuse it.
