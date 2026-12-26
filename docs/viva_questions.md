# Viva and Interview Preparation

Use this to understand your project, not to memorise it. Every answer matches the code and the results from the real
run on the Kaggle data. **Check each number against your own outputs** (`outputs/reports/*.md`, `outputs/tables/*.csv`)
before the viva, and say "in my run" when you quote them. If you are not sure of something, say so; do not invent figures.

## Numbers worth knowing (from the real run)

| Topic | Value |
|---|---|
| Data | 51,290 order lines, 24 columns, 25,035 orders, 1,590 customers, 1 Jan 2011 to 31 Dec 2014, USD |
| Totals | Sales $12,642,501.91; profit $1,467,457.29; margin 11.6%; average order value $504.99 |
| Cleaning | 0 rows removed; Postal Code 80.5% missing and dropped; 457 reused product IDs; 22,196 outlier flags kept |
| Categories | Technology 37.5% of sales and 45.2% of profit; Furniture margin 6.9% |
| Discounts | Spearman -0.67 with margin; margin 25.3% at no discount, -111% above 50% |
| Forecast (2014 test) | Random Forest RMSE 38,846, MAE 31,835, R² 0.894, MAPE 9.1%; best baseline RMSE 90,876 |
| Backtest | Recursive 1 to 6 months ahead: MAPE 8.2% to 10.7% (seasonal baseline 14.3% to 20.8%) |
| Segmentation | k = 3, silhouette 0.418, 819 / 517 / 254 customers, stability 1.00; cluster 3 profit share -6.3% |
| Pipeline | 8 steps, about 2 minutes, `RESULT: SUCCESS` |

## Introductions

**30 seconds.** "My project is a Small Business Sales Analytics Dashboard. It takes a real retail sales dataset from Kaggle,
cleans it in Python, stores it in MongoDB, analyses it, forecasts monthly sales with a Random Forest, segments customers
with K-Means, and presents the results in Excel and Power BI. One command runs the whole pipeline."

**60 seconds.** Add: "The data has 51,290 order lines from 2011 to 2014. I found that Technology drives sales and profit,
Furniture has the lowest margin, and heavy discounts go together with losses. The forecast model beat simple baselines on a
held-out year, and the customer clusters show one group of about 16% of customers that loses money. Everything is tested
with automated tests, and the results are written up in generated reports."

**2 minutes.** Walk through the architecture: validate, clean, MongoDB, EDA, forecasting, segmentation, insights, Excel and Power BI.
Mention one design decision per stage (outliers kept; upsert loading; time-ordered split with no leakage; scaling before K-Means;
star schema for Power BI), then the limits (public sample data, 48 months, associations not causes).

## A. Project basics

### Q1. What problem does the project solve?
Small businesses record sales but find it hard to see which products, regions and customers make money, how discounts affect
profit and what to expect next. The project turns raw sales records into answers to those questions automatically.

### Q2. Why did you choose this dataset?
It is a real, public retail dataset (Kaggle Global Superstore) with 51,290 order lines, above the 10,000 required, and it has
the fields needed: dates, products, customers, regions, sales, discount and profit. The popular US Superstore file has only
9,994 rows, so it would not have met the requirement.

### Q3. Is it your own company's data?
No. It is a public sample dataset, and I say so in the report. Its licence and download date are in `data/raw/data_source.md`.

### Q4. Explain the architecture.
Raw CSV, then validation, then cleaning and feature engineering. The cleaned data goes to MongoDB, to EDA, to forecasting and
to segmentation. Their results feed a generated insight report, an Excel workbook and star-schema CSV files for Power BI.
`run_pipeline.py` runs the steps in order.

### Q5. Why Python, pandas and NumPy?
Python has mature free libraries for every stage. pandas handles tabular data (grouping, dates, cleaning) and NumPy supplies
fast numerical arrays that pandas and scikit-learn rely on.

### Q6. Why MongoDB for tabular data?
The brief asked for it, and it gives a database with indexes and an aggregation pipeline that can recompute totals independently of
pandas. I used one flat collection because the data is already one row per order line. An honest limit: a relational database would
also suit this data, and MongoDB's flexible structure is not essential here.

### Q7. Why Power BI?
It is a standard business-intelligence tool with slicers, relationships and DAX measures, and it lets non-programmers explore
the results. It is free in the Desktop edition.

## B. Data cleaning

### Q8. What did the cleaning do on this dataset?
It standardised column names, parsed day-first dates, trimmed 273 text cells, checked duplicates, missing and invalid values
(none found), dropped the 80.5%-empty Postal Code column, kept the outliers, and added features. No rows were removed, so the stage
mostly proved the data was clean. Every decision is in `cleaning_log.csv`.

### Q9. Why did you drop Postal Code instead of filling it?
It was missing in 41,296 of 51,290 rows. Filling 80% of a field would invent data, and no analysis uses it (location comes from
region, state and city). The pipeline drops any non-essential column that is more than 50% missing.

### Q10. Why did you not delete the outliers?
Large orders and large losses are real business events. Deleting them would hide the biggest sales and the biggest problems. I
investigated them with the 1.5 x IQR rule and handled skew with medians, log scales and trimmed chart ranges.

### Q11. What is `product_key`?
`product_id | product_name`. In this data 457 product IDs are used for more than one product name, so the ID alone is not a reliable
identity. Product-level tables and the Power BI product dimension use `product_key`.

### Q12. How are dates handled?
The file uses day-first text (dd-mm-yyyy). The code tries that format first, then ISO (yyyy-mm-dd), then a general day-first parse. A
test caught an early bug where `2012-08-01` was read as 8 January; the ISO format is now tried before the fallback.

### Q13. How is profit margin defined?
Profit divided by sales for a line, left empty when sales are 0. For groups, margin is total profit divided by total sales, not the
average of line margins, so large sales are weighted correctly.

## C. MongoDB

### Q14. How do you avoid duplicates when loading twice?
Each document's `_id` is the original Row ID and loading uses an upsert (`ReplaceOne` with `upsert=True`). The second run reported
0 new, 0 updated and 51,290 unchanged documents.

### Q15. What is an upsert?
"Update if it exists, insert if it does not." It makes the load repeatable.

### Q16. Which indexes did you create and why?
`order_date`, `category`, `region`, `customer_segment`, `customer_id` and `product_key`, because the aggregation queries group and
filter on them. Indexes speed up reads at the cost of a little storage.

### Q17. What happens when the database does not exist yet?
MongoDB creates the database and collection lazily on the first insert, so nothing needs to be created by hand.

### Q18. Give an example aggregation.
Sales by category: `$group` by `category`, `$sum` of `sales`, `profit` and `quantity`, then `$project` to flatten and sort descending. The
code also compares MongoDB's totals (rows, sales, profit, orders, customers) with the cleaned data after every load.

## D. Exploratory analysis

### Q19. What are the main findings?
Technology leads in sales (37.5%) and profit (45.2%); Furniture has the lowest margin (6.9%); only the Tables sub-category loses
money overall; sales grew 18.5%, 27.2% and 26.2% a year and peak in September, November and December; 28% of products lose money overall.

### Q20. Do discounts cause losses?
I cannot say that. Margin falls as discounts rise (Spearman -0.67) and turns negative above about 20%, but discounts may be given on
products that were already low-margin, and the data has no cost information. It is an association that justifies reviewing the discount policy.

### Q21. Correlation versus causation, briefly?
Two things moving together does not prove one makes the other happen; a third factor, or the reverse direction, may explain it.

### Q22. Why trimmed or log-scale charts?
Sales are very skewed (median $85, maximum $22,638). A log axis shows the shape, and the profit histogram is trimmed to the 1st to 99th
percentile (stated on the chart) so a few extremes do not flatten it.

### Q23. How is seasonality measured?
Average sales for each calendar month over the four complete years, divided by the average month, giving an index where 1.00 is
average. December (1.50), November (1.47) and September (1.36) are strongest. With only four years it is indicative.

## E. Forecasting

### Q24. Why aggregate to monthly totals?
The goal is business-level monthly demand. Transaction rows are too noisy and irregular for time-series forecasting.

### Q25. Why Random Forest?
It handles non-linear patterns, needs little tuning and is hard to overfit badly. It was the required main model, and I compared it
with two baselines and Linear Regression so its value is measured, not assumed.

### Q26. Why predict a ratio instead of sales directly?
Sales grew about 25% a year and trees cannot predict values beyond those seen in training. So the models predict sales divided by the
average of the previous 12 months and the result is converted back to dollars, which lets the model follow growth.

### Q27. How did you split the data, and how did you prevent leakage?
Chronologically: training Jan 2012 to Dec 2013, test all of 2014; no shuffling. Features use only earlier months (lags 1, 2, 3 and 12, a
rolling mean shifted by one month, the calendar month). A test changes a month's own sales and later months and checks that its features
do not change.

### Q28. What do MAE, RMSE, R² and MAPE mean?
MAE: average error in dollars. RMSE: like MAE but punishes large errors more. R²: share of variation explained (1 is perfect, 0 is no better
than the average). MAPE: average percentage error, skipping months with zero sales.

### Q29. How good is the model?
On 2014 the Random Forest had RMSE 38,846 and MAPE 9.1%, against 90,876 for the best baseline, a 57% lower error. But there are only 12 test
months and 24 training rows, so I call it promising and indicative, not proven.

### Q30. What are the baselines for?
They show whether the model adds value. "Last month" and "same month last year" are simple rules; a model that cannot beat them is not worth
using. The same-month-last-year rule does badly here because sales grew each year.

### Q31. What is the difference between the test predictions and the future forecast?
Test predictions are compared with real sales and each uses the real previous months (one month ahead). The future forecast has no real values
and is recursive: later months use earlier forecasts, so errors can accumulate. I measured that with a backtest: 8.2% to 10.7% error one to six
months ahead.

### Q32. Is the June 2015 forecast ($536,783) believable?
It follows a repeated pattern: June 2014 was a genuine spike ($401,814 versus $288,401 in May). It is still a forecast with a wide rough range
(about $460,645 to $612,921), so I would use the first months with more confidence.

### Q33. Where does the forecast range come from?
Forecast plus or minus 1.96 times the Random Forest's test RMSE. It is a simple guide, not a statistical guarantee.

## F. Customer segmentation

### Q34. How does K-Means work?
It places k centres, assigns every customer to the nearest centre, moves each centre to the mean of its customers, and repeats until the
assignments stop changing.

### Q35. Why scale and log-transform?
K-Means uses distances, so a feature in thousands of dollars would dominate a discount fraction. A signed log transform reduces the skew
(and handles negative profit) and standardising puts every feature on the same scale.

### Q36. How did you choose k = 3?
I tried k = 2 to 8 and compared inertia (elbow) and silhouette. k = 2 scored 0.420 and k = 3 scored 0.418, almost identical, but two clusters is
too coarse for business use, so I chose the best silhouette among 3 to 6. A silhouette near 0.42 means reasonable but overlapping groups.

### Q37. How were the clusters labelled?
By simple rules on measured values: lapsed (no order for over 365 days), loss-making (negative total profit), high-value (median spend at least
1.5 times the overall median), low-activity (at most 0.67 times with few orders), otherwise regular. I did not use "at-risk" because the data
cannot show future behaviour.

### Q38. What does the loss-making cluster mean?
254 customers (16%) have negative total profit, about -6.3% of all profit, on 2.8% of sales. It is an association with their buying pattern, so
the recommendation is to review the discounts and products sold to them, not to drop them.

### Q39. How are the clusters different from the dataset's Segment column?
Segment (Consumer, Corporate, Home Office) is a label supplied by the dataset. The clusters are learned from behaviour. Both appear in
the Power BI customer dimension in separate columns.

### Q40. How do you know the clusters are stable?
Re-running K-Means from five other random starts gave the same groups (adjusted Rand index 1.00).

## G. Insights, Excel and Power BI

### Q41. How are the business insights produced?
`business_insights.py` reads the calculated tables and writes findings with an observation, evidence, meaning, recommendation and caution. The
wording depends on the data (for example a category is only called the profit leader if it is), and tests check that it avoids claims of cause.

### Q42. Why a star schema in Power BI?
One fact table (`FactSales`) with date, product, customer and region dimensions is fast, avoids repeated text and makes slicers filter all
visuals predictably. The export code checks for duplicate keys, orphan rows and matching totals before saving.

### Q43. Give an example DAX measure.
`Profit Margin = DIVIDE([Total Profit], [Total Sales])`. `DIVIDE` returns blank instead of an error when sales are zero, and the measure
recalculates for whatever slicers are active.

### Q44. How did you check the dashboard numbers?
I compared cards with the pipeline outputs: total sales 12,642,501.91, profit 1,467,457.29, 25,035 orders, 1,590 customers, and the cluster
table (819, 517 and 254 customers). While building it I found that grouping by product name merged different product IDs, and switched the
tables to `product_key` so they match the report.

### Q45. Why do the forecast visuals ignore the slicers?
The forecast tables have no relationships to the sales model because they describe the whole business, so I kept them on their own page.

## H. Testing and pipeline

### Q46. How did you test the project?
About 129 pytest tests (all passing in my run) cover loading, cleaning, MongoDB, EDA, forecasting, segmentation, insights, exports, the pipeline
and the documents. They use small artificial data. The real data was checked by running the full pipeline.

### Q47. What happens if a step fails?
The pipeline stops, the remaining steps are marked SKIPPED (not run) and the summary says FAILED with exit code 1. `--skip-mongodb` is the only
way to skip a step, and the summary then says it completed with skipped steps, never plain success.

### Q48. How is it reproducible?
Fixed random seed (42), relative paths, one configuration module, a `requirements.txt` and no secrets in Git (`.env` is ignored).

## I. Code tracing and debugging

### Q49. What happens when I run `python -m src.run_pipeline`?
It builds the context, then `run_steps` calls eight functions in order: validate raw data, `run_cleaning`, load into MongoDB, `run_eda`,
`run_forecasting`, `run_segmentation`, `run_insights`, `export_all`. Each returns a short summary; the first exception marks FAILED.

### Q50. Trace what happens to one order line from the CSV to the dashboard.
It is read by `load_raw_data`, renamed and typed in `clean_sales_data`, written to `sales_clean.csv`, upserted into MongoDB, included in the EDA
tables and in the monthly totals for forecasting, grouped under its customer for clustering, and finally written to `fact_sales.csv` with keys
to the date, product, customer and region tables.

### Q51. Tell me about a bug you found and fixed.
Examples from development: tests caught ISO dates being read day-first; a second MongoDB load reported 51,290 "updated" documents because `_id` was
written last, fixed by putting `_id` first; a cluster label printed as "Cluster 2.0" because of a float conversion; and an empty query result returned a table
with no columns. I also fixed Power BI charts that grouped dates by year instead of month.

### Q52. How does the no-leakage test work?
It builds the feature table, then multiplies the sales for one month and every month after it, and checks that the features for that month are
identical. If a feature used the month's own or future sales, the values would change.

### Q53. What would break if new data arrived?
Nothing structural: put the new file in `data/raw/`, run the pipeline, and every output is regenerated. The forecast needs at least 36 months and the
code refuses to run with less.

## J. Limitations, improvements and AI use

### Q54. What are the limitations?
Public sample data from 2011 to 2014; only 48 months (24 training rows, 12 test months); the forecast uses past sales and the calendar only;
multi-month errors accumulate; discount findings are associations; clusters overlap and use simple labelling rules; the Power BI file is built by hand.

### Q55. What would you improve?
Tune models with time-series cross-validation, add promotions and holiday features, use proper prediction intervals, study retention over time,
add a small web viewer, and schedule automatic refreshes of the Power BI data.

### Q56. Did you use AI, and how do you know the code works?
Yes, I used an AI assistant (Claude) for code, tests and documentation, and I declare it in the report. I ran the full pipeline and the test suite on my
own computer with the real data, compared the results with the generated reports, and can explain each stage. [Say only what is true for you:
describe what you ran, what errors you reported and what you checked yourself.]

### Q57. What would you do differently?
Start with the Power BI model earlier, tune the forecast on a longer history, and test the pipeline on a second dataset to check it generalises.

## Phrases to avoid
"Proves", "guarantees", "99% accurate", "the model is perfect", "discounts cause losses", "at-risk customers", and any number you did
not see in your own output.
