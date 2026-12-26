# Small Business Saes Analytics Dashboard
### Project Report

> **How to use this file:** adapt the layout to your college's format. Replace every item in [square brackets].
> All numbers come from a real run of the project's pipeline on the Kaggle dataset. Before submitting, run
> `python -m src.run_pipeline` yourself, check that the numbers in your own outputs match this report, and make sure
> you understand every part of the code.

## 1. Project Title

**Small Business Sales Analytics Dashboard**: a data analytics, business intelligence and machine-learning decision
support system.

## 2. Student Details

| Item | Details |
|---|---|
| Student name | Lakshmi Poorani S |
| Register number | 95072312088 |
| Degree and branch | B.E. Computer Science Engineering |
| Institution | Francis Xavier Engineering College |
| Academic year | 2026-2027 |
| Project guide | Jenifer P |
| Department | CSE |
| Date of submission | [Date] |

## 3. Abstract

Small businesses record sales transactions every day but often lack the tools to turn them into decisions about
pricing, inventory, marketing and customer retention. This project presents an end-to-end analytics pipeline that
converts raw sales records into cleaned data, business insights, predictions and an interactive dashboard.

The system uses the Global Superstore retail dataset from Kaggle: 51,290 order lines from 25,035 orders and 1,590
customers between January 2011 and December 2014. A Python pipeline using pandas validates and cleans the data,
standardises columns and dates, handles missing and invalid values, and engineers features such as profit margin
and quarter. The cleaned records are stored in MongoDB through PyMongo with indexes and repeat-safe loading, and
aggregation queries cross-check the totals.

Exploratory analysis examines performance by category, region, customer segment, product, month and discount level.
Total sales were about USD 12.64 million with a profit margin of about 11.6%. Technology led in sales and profit,
while Furniture had the lowest margin (6.9%). Monthly sales are forecast with a Random Forest compared against
simple baselines on a chronological test year (2014): RMSE 38,846, R² 0.894 and MAPE 9.1%, against an RMSE of 90,876 for
the best baseline. K-Means clustering divides the 1,590 customers into three behaviour-based groups, one of which has
negative total profit. Results are exported to a 14-sheet Excel workbook and to a star-schema data set for a
five-page Power BI dashboard.

**Keywords:** sales analytics, data cleaning, MongoDB, exploratory data analysis, sales forecasting, Random Forest,
K-Means clustering, Power BI.

## 4. Introduction

Retail businesses generate a transaction record for every sale. Each record holds the product, customer, place,
quantity, discount, revenue and profit. Together these records can show which products earn money, which customers
matter most, how discounts affect profit and how demand changes through the year. Business intelligence turns such
data into reports and dashboards, and machine learning adds predictions, such as expected sales next month, and
groupings, such as customer segments.

This project builds all of these parts as one connected, reproducible system rather than a set of separate scripts.

## 5. Problem Statement

Small businesses generate sales transactions daily but often lack an effective way to analyse product performance,
customer purchasing behaviour, regional profitability, discounts and future sales trends. Manual spreadsheets and
basic reports make it hard to find patterns and make informed decisions about inventory, pricing, marketing and
customer retention.

## 6. Objectives

1. Collect and validate a realistic retail sales data set of at least 10,000 transactions.
2. Clean and preprocess the data with Python.
3. Store and query the processed data in MongoDB.
4. Perform exploratory data analysis and identify trends and patterns.
5. Forecast monthly sales with machine learning.
6. Segment customers with K-Means clustering.
7. Export results to Excel.
8. Present insights in an interactive Power BI dashboard.
9. Generate a business insight report from the calculated results.

## 7. Existing System and Limitations

In many small businesses, sales are recorded in spreadsheets or billing software and reviewed by hand. Typical
limitations are:

- Reports are manual, slow and repeated each month, so mistakes creep in.
- Totals are shown, but links between discounts, margins, products and regions are hard to see.
- Unusual records (duplicates, missing values) go unnoticed and distort the figures.
- There is no forecasting, so stock and cash planning rely on guesswork.
- Customers are treated alike, so valuable customers and unprofitable customers are not separated.

## 8. Proposed System

The proposed system is an automated pipeline: raw data is validated and cleaned, stored in MongoDB, analysed
(statistics and charts), modelled (forecasting and clustering), summarised into a written insight report, and exported
to Excel and to a Power BI data model. A single command runs every step and reports clearly if one fails. Because
all text findings are generated from the calculated results, the reports stay consistent with the data.

## 9. System Architecture

```mermaid
flowchart LR
    A[Kaggle Global Superstore CSV] --> B[Validate raw data]
    B --> C[Clean data and engineer features]
    C --> D[(MongoDB)]
    C --> F[EDA]
    C --> G[Forecasting]
    C --> H[Segmentation]
    F --> I[Business insights]
    G --> I
    H --> I
    C --> J[Excel workbook]
    I --> J
    C --> K[Power BI CSV files]
    G --> K
    H --> K
    K --> L[Power BI dashboard]
```

Technology stack: Python, pandas, NumPy, Matplotlib, Seaborn, scikit-learn, PyMongo, MongoDB Community Server,
openpyxl, pytest, Power BI Desktop, Git and GitHub.

## 10. Dataset Description

- **Source:** Global Superstore, Kaggle (https://www.kaggle.com/datasets/apoorvaappz/global-super-store-dataset),
  file `Global_Superstore2.csv`. Licence: [licence shown on the Kaggle page]. Downloaded on: [date].
- **Size:** 51,290 rows and 24 columns; 25,035 orders; 1,590 customers; 10,292 product IDs.
- **Period:** 1 January 2011 to 31 December 2014. Currency: USD.
- **Main columns:** Order ID, Order Date, Product ID, Product Name, Category, Sub-Category, Customer ID, Segment,
  Region, State, City, Quantity, Sales, Discount, Profit (plus Ship Date, Ship Mode, Country, Market, Shipping Cost,
  Order Priority and others).
- **Observations before cleaning:** no fully duplicated rows; 12,544 loss-making lines; Postal Code missing in 80.5%
  of rows; 457 product IDs map to more than one product name.
- **Nature of the data:** a public sample data set, not a real company's confidential data.

## 11. Methodology

The work was done in twelve phases: setup and dataset, cleaning, MongoDB, EDA, forecasting, segmentation, insight
generation, Excel export, Power BI design, testing, documentation and viva preparation. Each step is a separate
Python module with its own tests, and `run_pipeline.py` runs them in order. Main principles:

- Reproducibility: fixed random seed (42), relative paths, one configuration module.
- Honest reporting: results are calculated, not assumed; limitations are stated.
- Fail loudly: a failed step stops the pipeline and the summary says FAILED.

Details: `docs/methodology.md`.

## 12. Data Preprocessing

Implemented in `src/data_cleaning.py`; every decision is written to `cleaning_log.csv`.

| Step | Finding in this data set | Action |
|---|---|---|
| Column names | Spaces, hyphens, capitals | Converted to snake_case |
| Empty columns | Postal Code 80.5% missing (41,296 of 51,290) | Dropped (not used) |
| Text | 273 cells with extra spaces | Trimmed |
| Labels | No case variants found | Rule kept for reuse |
| Dates | All parsed (day-first) | None needed |
| Numbers | No non-numeric values | None needed |
| Duplicates | 0 | None needed |
| Missing critical values | 0 | None needed |
| Invalid values (quantity, sales, discount, profit) | 0 | None needed |
| Outliers | 22,196 values outside the 1.5 x IQR fences | Investigated and kept |
| Product identity | 457 reused product IDs | Added `product_key` |

Rows: 51,290 before and 51,290 after, so this public data set was already clean and the stage mainly verified
its quality. Features created: year, month, month name, quarter, order month, profit margin (empty when sales are 0),
sales per unit, estimated discount amount (assuming sales are after discount) and a loss-making flag.

## 13. MongoDB Database Design

- Database `small_business_sales`, collection `sales`: one flat document per order line (51,290 documents).
- `_id` is the original Row ID, and loading uses an upsert, so a second run produced 0 new documents and
  51,290 unchanged documents.
- Indexes on `order_date`, `category`, `region`, `customer_segment`, `customer_id` and `product_key`.
- Seven aggregation pipelines (totals, category, region, monthly, segment, top products, low-profit products).
- A built-in check compares MongoDB totals (rows, sales, profit, orders, customers) with the cleaned data.

The relational-style model used for Power BI (star schema) is described and drawn in `docs/data_model.md`.

## 14. Exploratory Data Analysis

Implemented in `src/eda.py`, which answers 12 business questions and saves 16 charts (`outputs/charts/`),
13 tables (`outputs/tables/eda_*.csv`) and a findings report (`outputs/reports/eda_findings.md`).

| Question | Result (calculated from the data) |
|---|---|
| Overall | Sales $12,642,502; profit $1,467,457; margin 11.6% |
| Category with highest revenue | Technology: $4,744,558 (37.5%); Furniture $4,110,874; Office Supplies $3,787,070 |
| Category with highest profit | Technology: $663,779 (45.2% of profit); margins: Technology 14.0%, Office Supplies 13.7%, Furniture 6.9% |
| Region with most sales / profit | Central: $2,822,303 (22.3%) and $311,404 (21.2%); 13 regions in total |
| Region margins | Highest Canada 26.6%; lowest Southeast Asia 2.0%; no region has negative profit |
| Customer segment with most revenue | Consumer: $6,507,949 (51.5%); margins Consumer 11.5%, Corporate 11.5%, Home Office 12.0% |
| Sales by year | 2011: $2,259,451; 2012: $2,677,439 (+18.5%); 2013: $3,405,746 (+27.2%); 2014: $4,299,866 (+26.2%) |
| Seasonality (4 full years) | Strongest: December (index 1.50), November (1.47), September (1.36); weakest: February (0.52), January (0.64), April (0.66) |
| Top products | Top 10 products are only 2.1% of sales; they have 1 to 12 order lines each |
| Low or negative profit products | 3,031 of 10,768 products (28.1%) lose money overall, $558,758 combined |
| Discount and profit | Spearman correlation with margin -0.67 (Pearson -0.85); margin 25.3% with no discount and -111.0% above 50%; bands above 20% lose money overall |
| Distributions | Sales per line: median $85, mean $246, maximum $22,638; profit per line: median $9; 24.5% of lines lose money |
| Sub-categories | Best: Copiers $258,568, Phones $216,717, Bookcases $161,924; only Tables loses money (-$64,083) |

Correlation is not causation: discounts may be given on products that were already low-margin, so the discount result
is an association that justifies reviewing the discount policy, not proof that discounts caused the losses.

[Insert selected charts here: monthly sales trend, category profit, discount versus profit, discount bands.]

## 15. Machine Learning Methodology

**Random Forest regression** builds many decision trees on random samples of the data and averages their predictions.
It copes with non-linear patterns and needs little tuning, but it cannot predict values outside the range it has seen,
which matters because sales grew every year.

**Linear Regression** is a simple model used for comparison. **Baselines** (last month's sales, and the same month last
year) show whether a model adds value.

**K-Means** places k centres in feature space and assigns each customer to the nearest centre, repeating until stable.
Because it uses distances, features must be scaled; otherwise dollar amounts would dominate the discount fraction.
The number of clusters is judged with the elbow method (inertia) and the silhouette score (how well separated the
groups are).

**Evaluation measures:** MAE (average error in dollars), RMSE (like MAE but penalises large errors), R² (share of
variation explained) and MAPE (average percentage error, ignoring months with zero sales).

## 16. Sales Forecasting

Implemented in `src/forecasting.py`.

- **Data:** transactions are summed into 48 monthly totals.
- **Split:** chronological, with no shuffling. Training months are Jan 2012 to Dec 2013 (24 rows; the first 12 months
  only supply lag history). The test period is Jan to Dec 2014.
- **Leakage prevention:** each month is predicted only from earlier months (lags 1, 2, 3 and 12, a 3-month rolling mean,
  and the calendar month). Tests confirm that changing a month's own sales or any later month does not change its features.
- **Handling growth:** the target is sales divided by the average of the previous 12 months, then converted back to
  dollars, so the trees can follow a growing business.

| Model (test year 2014) | MAE | RMSE | R² | MAPE % |
|---|---|---|---|---|
| Random Forest | 31,835 | 38,846 | 0.894 | 9.1 |
| Linear Regression | 46,561 | 56,408 | 0.777 | 12.5 |
| Seasonal naive baseline | 74,510 | 90,876 | 0.422 | 19.4 |
| Last-month naive baseline | 90,571 | 106,287 | 0.210 | 27.7 |

The Random Forest's RMSE is 57% lower than the better baseline's.

**Test predictions versus future forecasts.** Test predictions are compared with sales that really happened and each is
based on the real previous months. Future forecasts (below) have no actual values and are recursive: later months use
earlier forecasts as inputs, so errors can build up. To check this mode, the model was re-trained at seven start points
inside 2014 and forecast six months ahead each time:

| Months ahead | Random Forest MAE | Random Forest MAPE % | Seasonal naive MAPE % |
|---|---|---|---|
| 1 | 21,104 | 8.7 | 14.3 |
| 2 | 30,171 | 10.7 | 15.9 |
| 3 | 29,217 | 8.4 | 17.7 |
| 4 | 29,802 | 8.2 | 18.5 |
| 5 | 40,876 | 10.1 | 19.4 |
| 6 | 37,775 | 8.8 | 20.8 |

| Month | Forecast sales | Rough range (± 1.96 × test RMSE) |
|---|---|---|
| Jan 2015 | 296,267 | 220,129 to 372,405 |
| Feb 2015 | 242,130 | 165,992 to 318,268 |
| Mar 2015 | 320,261 | 244,123 to 396,399 |
| Apr 2015 | 311,429 | 235,291 to 387,567 |
| May 2015 | 362,066 | 285,928 to 438,204 |
| Jun 2015 | 536,783 | 460,645 to 612,921 |

June 2015 is high because June 2014 was a genuine spike ($401,814 against $288,401 in May). Each backtest row averages only
seven forecasts, and the range is a simple guide, not a statistical guarantee. Only 48 months of data and 12 test months
were available, so the accuracy figures are indicative rather than proven.

[Insert charts: actual versus predicted (`actual_vs_predicted.png`), future forecast (`future_forecast.png`), feature importance.]

## 17. Customer Segmentation

Implemented in `src/segmentation.py`. Customer identifiers are reliable (1,590 customers, median 14 orders, only 0.6%
with a single order), and four years of history allow a recency measure.

- **Features per customer:** total sales, total profit, total quantity, number of orders, average order value,
  average discount, and days since the last order.
- **Preprocessing:** signed log transform (profit can be negative), then standardisation.
- **Choosing k:** silhouette scores were 0.420 (k = 2), 0.418 (3), 0.414 (4), 0.374 (5), 0.375 (6), 0.267 (7) and
  0.273 (8). k = 3 was chosen as the best among k = 3 to 6, because two clusters is too coarse for a business split.
  A score of about 0.42 means the groups are reasonable but overlap. Re-running from five other random starts gave
  identical groups (adjusted Rand index 1.00).

| Cluster | Customers | Share of sales | Share of profit | Median sales | Median orders | Median days since last order |
|---|---|---|---|---|---|---|
| 1 | 819 (52%) | 88.0% | 91.2% | $12,987 | 26 | 22 |
| 2 | 517 (33%) | 9.2% | 15.1% | $1,858 | 6 | 93 |
| 3 | 254 (16%) | 2.8% | -6.3% | $1,090 | 6 | 107 |

Labels are assigned by simple rules from these measured values (high-value: median spend at least 1.5 times the
all-customer median; low-activity: spend at most 0.67 times the median with no more than the median orders;
loss-making: negative total profit; lapsed: no order for over 365 days). Under these rules cluster 1 is High-Value,
cluster 2 Low-Activity and cluster 3 Loss-Making. No cluster
was lapsed, and "at-risk" is not used because the data cannot show future behaviour.

These behaviour-based clusters are different from the dataset's own Segment column (Consumer, Corporate, Home Office),
which is kept separately.

## 18. Power BI Dashboard

The dashboard is built in Power BI Desktop from the CSV files in `powerbi/dashboard_data/`:

- **Data model:** star schema with `FactSales` and the dimensions `DimDate`, `DimProduct`, `DimCustomer` and
  `DimRegion` (many-to-one, single direction); the forecast, model-metric, cluster and insight tables stand alone.
- **Measures:** Total Sales, Total Profit, Total Orders, Total Customers, Average Order Value, Profit Margin,
  Total Quantity and others, with exact DAX in `powerbi/dax_measures.md`.
- **Pages:** (1) Executive Overview, (2) Sales Analysis with year, month, category and region slicers,
  (3) Profitability Analysis including discount versus profit and loss-making products, (4) Customer Analytics
  with the K-Means clusters, (5) Sales Forecast with actual, test-prediction and future values clearly labelled.
- **Checks:** the guide lists the values each card should show (for example, total sales 12,642,501.91) so the report
  can be reconciled with the pipeline output.

The dashboard file (`.pbix`) is created manually in Power BI Desktop: the code produces the data tables, the model design and the DAX formulas,
but it cannot create the `.pbix` file itself.

[Insert the five dashboard screenshots here, and state that the dashboard was built in Power BI Desktop by you.]
[If you did not complete the dashboard, say so; do not describe it as finished.]

## 19. Results

| Area | Main result |
|---|---|
| Data quality | 51,290 rows; no duplicates or invalid values; Postal Code (80.5% missing) dropped |
| Storage | 51,290 documents in MongoDB; totals match the cleaned data; a second load changed nothing |
| Profitability | Margin 11.6%; Technology 14.0%; Furniture 6.9% |
| Discounts | Margins fall as discounts rise and are negative above a 20% discount (association) |
| Growth | Sales rose about 18% to 27% per year; peaks in September, November and December |
| Forecast | Random Forest RMSE 38,846 versus 90,876 for the best baseline; R² 0.894; MAPE 9.1% |
| Customers | 52% of customers give 88% of sales; 16% of customers have negative total profit |
| Outputs | 16 EDA charts, 14-sheet Excel workbook, 10 Power BI CSV files, 12 generated insights |

## 20. Business Recommendations

Each recommendation is a suggestion to investigate, based on the measured evidence and its caution.

1. **Review the discount policy**, especially above 20%. Evidence: margins turn negative above that level. Caution: this is
   an association; the data has no cost breakdown to prove cause.
2. **Investigate Furniture pricing and costs**, starting with Tables, the only sub-category that loses money overall
   ($64,083). Caution: category margins also reflect product mix.
3. **Review the 28% of products that lose money**, beginning with the largest losses, before deciding to remove any.
   Caution: many have few order lines.
4. **Examine the loss-making customer cluster** (254 customers) for discounts and product mix. Caution: clusters describe past
   behaviour and the labels are rule-based.
5. **Plan stock and campaigns ahead of September, November and December.** Caution: four years of history.
6. **Use the six-month forecast with its rough range** for inventory and cash planning and compare it with actual sales
   each month. Caution: small data set, recursive errors and no external factors.
7. **Protect the high-value customers** (52% of customers, 88% of sales).

The full list of 12 generated findings is in `outputs/reports/business_insights.md`.

## 21. Testing

The project has 129 automated pytest tests. On Windows with Python 3.13.12 the first 120 passed in 77.5 s; documentation tests were added afterwards, so run `python -m pytest -q` yourself and record your own count: [number] passed.

| Area | Tests | Examples of what is checked |
|---|---|---|
| Data loading | 9 | missing columns, too few rows, non-numeric values, encoding |
| Cleaning | 15 | duplicates, date conversion, labels, invalid rows, profit margin, features |
| MongoDB | 15 | repeat imports do not duplicate, indexes, aggregation totals, connection errors |
| EDA | 12 | tables add up to totals, seasonality, findings follow the data |
| Forecasting | 16 | chronological split, no leakage, metrics, recursive forecast, backtest |
| Segmentation | 13 | customer features, scaling, choice of k, label rules, reproducibility |
| Business insights | 12 | five parts per finding, wording follows the data, no overclaiming |
| Excel and Power BI export | 13 | sheets, formats, KPIs, row limit, keys and totals |
| Pipeline | 6 | stops on failure, never reports failure as success |
| Documentation | 18 | DAX and guide use real tables and columns; README and report structure, links, honest placeholders |

The full pipeline also ran on the real data with every step OK and a final `RESULT: SUCCESS`.
The MongoDB tests use an in-memory test database; the real MongoDB was exercised by running the pipeline.

## 22. Limitations

- A public sample data set from 2011 to 2014; patterns may not carry over to another business.
- Forecasting rests on 48 months (24 training rows, 12 test months); the test period is also the most recent, so accuracy may vary.
- The model uses past sales and the calendar only; multi-month forecasts accumulate error and the range is a rough guide.
- Discount and customer findings are associations, not proof of cause.
- Region and segment labels are the dataset's own and mix countries and wider areas.
- Customer labels use adjustable rules; the clusters overlap (silhouette about 0.42).
- The Power BI file is created manually.

## 23. Future Enhancements

- Tune hyper-parameters with time-series cross-validation and test more models.
- Add statistical prediction intervals, and promotion and holiday features.
- Study customer retention over time, and add product-level forecasts.
- Add a small Streamlit viewer and a scheduled refresh of the Power BI data.
- Apply the pipeline to a small business's own sales records.

## 24. Conclusion

The project delivers a working, tested analytics pipeline from raw sales data to cleaned records, MongoDB storage, business
findings, a validated sales forecast, customer segments, an Excel report and a Power BI data model. On the Global Superstore data
it found that Technology drives sales and profit, that margins fall sharply with deep discounts, that sales peak
late in the year, and that a Random Forest predicts monthly sales much better than simple baselines on the
held-out year. It also shows the limits of the evidence, which helps decisions stay realistic.

## 25. References

1. Global Superstore dataset, Kaggle. https://www.kaggle.com/datasets/apoorvaappz/global-super-store-dataset (accessed [date]; licence: [licence]).
2. McKinney, W. (2010). Data structures for statistical computing in Python. *Proceedings of the 9th Python in Science Conference*.
3. Harris, C. R. et al. (2020). Array programming with NumPy. *Nature*, 585, 357-362.
4. Pedregosa, F. et al. (2011). Scikit-learn: machine learning in Python. *Journal of Machine Learning Research*, 12, 2825-2830.
5. Breiman, L. (2001). Random forests. *Machine Learning*, 45(1), 5-32.
6. Lloyd, S. P. (1982). Least squares quantization in PCM. *IEEE Transactions on Information Theory*, 28(2), 129-137.
7. Rousseeuw, P. J. (1987). Silhouettes: a graphical aid to the interpretation and validation of cluster analysis. *Journal of Computational and Applied Mathematics*, 20, 53-65.
8. Hyndman, R. J. and Athanasopoulos, G. (2021). *Forecasting: Principles and Practice* (3rd ed.). OTexts. https://otexts.com/fpp3/
9. Hunter, J. D. (2007). Matplotlib: a 2D graphics environment. *Computing in Science & Engineering*, 9(3), 90-95.
10. Waskom, M. L. (2021). seaborn: statistical data visualization. *Journal of Open Source Software*, 6(60), 3021.
11. MongoDB documentation and PyMongo documentation. https://www.mongodb.com/docs/
12. Microsoft Power BI documentation. https://learn.microsoft.com/power-bi/

## AI/LLM Declaration

AI tools were used in this project, and I declare this honestly.

- **Tool used:** Claude, an AI assistant made by Anthropic.
- **What the AI helped with:** designing the project structure and pipeline; writing the Python source code and the
  automated tests; explaining concepts (cleaning, MongoDB, forecasting, clustering, Power BI); finding and fixing
  errors that I reported while running the code; and drafting the documentation, the README and this report.
- **How the code was checked:** the assistant ran the tests during development on small artificial data sets. I ran the
  complete pipeline and the full test suite on my own computer with the real Kaggle data.
- **My own contribution:** [Describe in your own words what you did. For example: chose the topic and dataset, installed the tools,
  ran each phase and reported errors, checked results against the outputs, built the Power BI dashboard, pushed the project to
  GitHub. Edit this list so it matches only what you actually did.]
- **Understanding and verification:** I must review the implementation, understand the code, run the pipeline and verify
  every result before submission. [Confirm this only when it is true.]

## Appendix: Checklist before you submit

- [ ] I ran `python -m src.run_pipeline` and it ended with `RESULT: SUCCESS`.
- [ ] I ran `python -m pytest -q` and every test passed (my count: [number] passed).
- [ ] Every number in this report matches my own outputs (`outputs/reports/*.md`, `outputs/tables/*.csv`).
- [ ] I filled the dataset licence and download date (section 10, 25 and `data/raw/data_source.md`).
- [ ] I built the Power BI dashboard, checked its numbers against the guide, and inserted real screenshots (section 18).
- [ ] I replaced every [bracketed placeholder], including student details and my own contribution.
- [ ] I can explain the code, the models and the limitations in my own words.
