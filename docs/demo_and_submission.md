# Demo Script and Submission Guide

## 1. Before the demo (do this the day before and again 30 minutes before)

1. Start MongoDB: `Get-Service MongoDB` should say Running (`net start MongoDB` in an Administrator PowerShell if it does not).
2. Open PowerShell in the project folder (prompt ends in `...\small-business-sales-analytics>`), then `.venv\Scripts\Activate.ps1`.
3. Run the pipeline once so every output is fresh: `python -m src.run_pipeline` (about 2 minutes). Confirm `RESULT: SUCCESS`.
4. Open these in separate windows, ready to show: the GitHub repository, `outputs\charts`, `outputs\reports`,
   `outputs\reports\sales_analytics_workbook.xlsx`, MongoDB Compass (connected to `mongodb://localhost:27017`), and
   `Small_Business_Sales_Dashboard.pbix` in Power BI Desktop (all slicers cleared).
5. Close anything unrelated and turn off notifications.

## 2. Demo script (about 8 minutes)

| Time | Show | Say |
|---|---|---|
| 0:00 | README on GitHub | The problem, the dataset (Kaggle Global Superstore, 51,290 order lines), and that one command runs everything. |
| 0:45 | Folder structure in VS Code | One module per stage in `src/`, tests in `tests/`, documents in `docs/`. |
| 1:15 | Terminal: `python -m src.run_pipeline` | Eight steps run in order. If one fails, the rest are skipped and the summary says FAILED. (Use the saved summary if time is short.) |
| 2:30 | `cleaning_log.csv` | Every cleaning decision is logged: no rows removed, Postal Code dropped (80.5% empty), outliers kept on purpose. |
| 3:00 | MongoDB Compass: `small_business_sales` > `sales` | 51,290 documents; loading twice creates no duplicates (upsert). |
| 3:30 | Two or three charts and `eda_findings.md` | Technology leads; Furniture has the lowest margin; margins fall as discounts rise (an association, not proof of cause). |
| 4:30 | `forecast_summary.md` and `actual_vs_predicted.png` | Time-ordered split with no leakage; Random Forest RMSE 38,846 versus 90,876 for the best baseline; only 12 test months, so indicative. |
| 5:30 | `segmentation_findings.md` | Three behaviour-based clusters; one has negative total profit; different from the dataset's own segment labels. |
| 6:15 | Excel workbook | Nine required sheets plus extras, formatted for Power BI. |
| 6:45 | Power BI: pages 1 to 5 | Star schema, DAX measures, and the checked numbers; page 5 clearly separates actual, test prediction and future forecast. |
| 7:45 | `python -m pytest -q` result or `docs/testing.md` | Automated tests cover every module. |
| 8:00 | Close | Limitations and what you would improve next. |

## 3. If something goes wrong

| Problem | What to do |
|---|---|
| MongoDB is not running | `net start MongoDB`; if you cannot, run `python -m src.run_pipeline --skip-mongodb` and say honestly that the MongoDB step was skipped and show Compass with the earlier load. |
| Pipeline is slow | Show the earlier summary output and the generated files; explain the steps. |
| Power BI will not open | Show the screenshots in `docs/images`. |
| You are asked about something you did not do | Say so. Do not claim work you did not do. |

## 4. Final checklist before submission

**Code and data**
- [ ] `python -m src.run_pipeline` ends with `RESULT: SUCCESS`.
- [ ] `python -m pytest -q` passes (record your count).
- [ ] `data/raw/data_source.md` has the dataset licence and download date.
- [ ] No `.env`, `.venv` or other secrets in what you submit or push.

**Documents**
- [ ] `docs/project_report.md` placeholders are all replaced: student details, licence, screenshots, your own contribution in the AI/LLM Declaration.
- [ ] Every number in the report matches your own outputs.
- [ ] The report is in your college's format (copy into Word, check page limit, add title page, certificate, acknowledgement if required).
- [ ] The mermaid diagrams are included as images (see below).
- [ ] README screenshot table has the five real images.

**Dashboard**
- [ ] `Small_Business_Sales_Dashboard.pbix` is saved in the `powerbi` folder.
- [ ] The five pages match the guide, with slicers cleared when screenshotted.
- [ ] Cards agree with the check table in `powerbi/dashboard_guide.md`.

**GitHub**
- [ ] Latest code pushed (`git status` is clean), repository description and topics added (`docs/github_guide.md`).
- [ ] The README shows correctly on github.com, including the diagrams.

**Viva**
- [ ] You can explain each stage in your own words (`docs/viva_questions.md`).
- [ ] You have practised the demo once from start to finish.

## 5. Packaging the submission ZIP (Windows PowerShell)

From the folder that contains the project folder:

```powershell
cd "D:\family\poorani\projects\final yr project\small-business-sales-analytics-phase1-kaggle"
Get-ChildItem small-business-sales-analytics -Exclude .venv,.git,.pytest_cache |
  Compress-Archive -DestinationPath "$HOME\Desktop\Small_Business_Sales_Analytics_Submission.zip" -Force
```

This leaves out the virtual environment, the Git history and the test cache. Check the size of the zip: with the dataset, outputs and the
`.pbix` it should be a few tens of megabytes. Include the Kaggle CSV only if your college asks for the data (it is a public file). Also send the
GitHub link.

## 6. Turning the report into Word or PDF

1. Open `docs/project_report.md` in VS Code, copy the text into Word, and apply your college's heading styles.
2. The mermaid diagrams do not render in Word. Open the diagram code on https://mermaid.live (or view the file on GitHub), export as PNG, and
   insert the images under sections 9 and 13 (the data-model diagram is in `docs/data_model.md`).
3. Insert the five dashboard screenshots in section 18 and selected charts from `outputs/charts` in sections 14 and 16.
4. Replace every [bracketed placeholder], then export to PDF.

## 7. After you submit

Tag the final version so it is easy to find:

```powershell
git tag v1.0
git push origin v1.0
```
