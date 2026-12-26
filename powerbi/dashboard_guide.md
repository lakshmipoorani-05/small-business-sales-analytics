# Power BI Dashboard Guide (build it in about an hour)

> **Important:** the Power BI file (`.pbix`) is created by *you* in Power BI Desktop, a separate application.
> This project provides the data files, the data model, every DAX formula and the page layouts. No `.pbix`
> file is included, because nothing here can create one. Follow the steps below and save your own file.

You will build **5 pages** from the CSV files in `powerbi/dashboard_data/`:
1. Executive Overview 2. Sales Analysis 3. Profitability Analysis 4. Customer Analytics 5. Sales Forecast

Formulas are in `dax_measures.md`. The data model (and diagram) is in `docs/data_model.md`.

---

## Step 1. Create the data files

Open PowerShell in the project folder (the prompt must end in `...\small-business-sales-analytics>`):

```powershell
.venv\Scripts\Activate.ps1
python -m src.run_pipeline
dir powerbi\dashboard_data
```

You should see 10 CSV files: `fact_sales`, `dim_date`, `dim_product`, `dim_customer`, `dim_region`,
`forecast_combined`, `model_metrics`, `test_predictions`, `cluster_summary`, `business_insights`.

## Step 2. Install and open Power BI Desktop
Download **Power BI Desktop** (free) from the Microsoft Store or microsoft.com, install it, open it,
and choose **Blank report**.

## Step 3. Turn off automatic date tables
We provide our own date table. **File > Options and settings > Options > Current File > Data Load >
Time intelligence**, untick **Auto date/time**, press OK.

## Step 4. Import the 10 files
Repeat for each file: **Home > Get data > Text/CSV**, pick the file, check the preview (columns look right),
then press **Load**.

Then rename each table (right-click the table in the Data pane > **Rename**), exactly as in `dax_measures.md`:
`FactSales`, `DimDate`, `DimProduct`, `DimCustomer`, `DimRegion`, `Forecast`, `ModelMetrics`,
`TestPredictions`, `ClusterSummary`, `BusinessInsights`.

### Check the data types (Data view, select a column, **Column tools > Data type**)

| Table | Column | Type |
|---|---|---|
| FactSales | order_date | Date |
| FactSales | sales, profit, discount, discount_amount, shipping_cost | Decimal number |
| FactSales | quantity, geography_key, sales_line_id | Whole number |
| FactSales | is_loss_making | True/False |
| DimDate | date, month_start | Date |
| DimDate | year, quarter_number, month_number, day_of_month, day_of_week_number | Whole number |
| DimRegion | geography_key | Whole number |
| Forecast | month | Date |
| Forecast | sales, rough_lower, rough_upper | Decimal number |
| TestPredictions | month | Date |

If a date shows as text, change its type to **Date** (not Date/Time).

## Step 5. Build the data model (star schema)
Open **Model view** (the third icon on the left). A star schema has one central fact table (`FactSales`)
with dimension tables around it. Create these four relationships by dragging the dimension column onto the
fact column (or **Home > Manage relationships > New**):

| From (many) | To (one) | Cardinality | Filter direction |
|---|---|---|---|
| FactSales[order_date] | DimDate[date] | Many to one | Single |
| FactSales[product_key] | DimProduct[product_key] | Many to one | Single |
| FactSales[customer_id] | DimCustomer[customer_id] | Many to one | Single |
| FactSales[geography_key] | DimRegion[geography_key] | Many to one | Single |

Leave **Forecast, ModelMetrics, TestPredictions, ClusterSummary and BusinessInsights without relationships**.
They are small separate result tables. This means the Year/Category/Region slicers do **not** filter them.
(That is correct: the forecast is for the whole business.)

Why a star schema? One wide fact table plus small dimensions is fast, avoids repeated text, and makes
slicers such as Year or Category filter every sales visual in a predictable way. `product_key` is
`product_id | product_name` because the same `product_id` is used for different product names in this dataset.

### Model settings
1. **Mark the date table:** Data view > select `DimDate` > **Table tools > Mark as date table** > choose `date`.
2. **Sort columns:** select `DimDate[month_name]` > **Column tools > Sort by column > month_number**.
   Do the same for `month_short` (sort by `month_number`) and `day_name` (sort by `day_of_week_number`).
3. **Stop number columns being summed:** select `DimDate[year]` > **Column tools > Summarization > Don't summarize**.
   Do the same for `kmeans_cluster`, `geography_key`, `quarter_number`, `month_number`.
4. **Hide technical columns:** in Model view, right-click `FactSales[geography_key]`, `FactSales[product_key]`,
   `FactSales[customer_id]`, `FactSales[sales_line_id]` > **Hide in report view**.

## Step 6. Create the measures and calculated columns
Open `powerbi/dax_measures.md` and create every measure (sections 1 to 7) and the two calculated columns
(section 4). Format them as in section 8. Then set the sort order of `FactSales[Discount Band]` as described there.

## Step 7. Apply the colour theme (optional)
**View > Themes > Browse for themes** and choose `powerbi/theme.json`.

## Step 8. Check your numbers (do this before building pages)
Create a **Card** for each measure and compare with the values from your own pipeline output. If they differ,
stop and see Troubleshooting.

| Measure / view | Expected value |
|---|---|
| Total Sales | 12,642,501.91 |
| Total Profit | 1,467,457.29 |
| Profit Margin | 11.6% |
| Total Orders | 25,035 |
| Total Customers | 1,590 |
| Total Quantity | 178,312 |
| Order Lines | 51,290 |
| Average Order Value | 504.99 |
| Sales by category | Technology 4,744,557.50; Furniture 4,110,874.19; Office Supplies 3,787,070.23 |
| Profit by category | Technology 663,778.73; Furniture 285,204.72; Office Supplies 518,473.83 |
| Sales by dataset segment | Consumer 6,507,949.42; Corporate 3,824,697.52; Home Office 2,309,854.97 |
| Sales by year | 2011: 2,259,451; 2012: 2,677,439; 2013: 3,405,746; 2014: 4,299,866 |
| RF RMSE / RF R2 / RF MAPE % | 38,846 / 0.894 / 9.1% |

(These match `outputs/tables/mongodb_*.csv`, the EDA report and `forecast_summary.md`. They apply to the
Global Superstore file you downloaded; use your own outputs if you use different data.)

---

## Step 9. Build the pages

General steps: **Insert > New page**, double-click the page tab to rename it. For each visual, click an empty
area of the canvas, pick the visual type in the **Visualizations** pane, then drag the fields into the field
wells. Give every visual a title (**Format visual > General > Title**).

> **Time axis tip (important):** when you drag a date field into an axis (`DimDate[month_start]`, `Forecast[month]`,
> `TestPredictions[month]`), click the small arrow next to it and choose the field itself, for example `month`
> (not *Date Hierarchy*). If the axis says *Year*, the chart adds up whole years and shows only one point per year.

### Page 1: Executive Overview

| Visual | Type | Fields |
|---|---|---|
| Total Sales | Card | `Total Sales` |
| Total Profit | Card | `Total Profit` |
| Total Orders | Card | `Total Orders` |
| Total Customers | Card | `Total Customers` |
| Average Order Value | Card | `Average Order Value` |
| Monthly Sales Trend | Line chart | X-axis `DimDate[month_start]`; Y-axis `Total Sales` |
| Revenue by Category | Donut or bar chart | Axis/Legend `DimProduct[category]`; Values `Total Sales` |
| Sales by Region | Bar chart (horizontal) | Y-axis `DimRegion[region]`; X-axis `Total Sales` (sort descending) |

### Page 2: Sales Analysis

| Visual | Type | Fields |
|---|---|---|
| Slicers (4) | Slicer | `DimDate[year]`, `DimDate[month_name]`, `DimProduct[category]`, `DimRegion[region]` |
| Monthly sales trend | Line chart | X `DimDate[month_start]`; Y `Total Sales` |
| Yearly sales | Column chart | X `DimDate[year]`; Y `Total Sales`, tooltip `Sales YoY %` |
| Category and sub-category sales | Bar chart with drill | Y `DimProduct[category]` then `DimProduct[sub_category]`; X `Total Sales` |
| Top products | Bar chart | Y `DimProduct[product_key]`; X `Total Sales`; Filters pane: **Top N**, show Top 10 by `Total Sales`. Use `product_key` (not `product_name`) so the ranking matches the EDA report |
| Sales by customer segment | Column chart | X `DimCustomer[dataset_segment]`; Y `Total Sales` |

Slicer style: select the slicer > **Format visual > Slicer settings > Style** (Dropdown or Tile).

### Page 3: Profitability Analysis

| Visual | Type | Fields |
|---|---|---|
| Total Profit | Card | `Total Profit` |
| Profit Margin | Card | `Profit Margin` |
| Profit by Category | Column chart | X `DimProduct[category]`; Y `Total Profit` |
| Profit by Region | Bar chart | Y `DimRegion[region]`; X `Total Profit` |
| Discount versus Profit | Column chart | X `FactSales[Discount Band]`; Y `Profit Margin` |
| Discount versus Profit (detail) | Scatter chart | X `Average Discount`; Y `Profit Margin`; Details `DimProduct[sub_category]`; Size `Total Sales` |
| Loss-making products | Table | Columns `DimProduct[product_key]`, `Total Sales`, `Total Profit`, `Average Discount`, `Order Lines` |

For the **Loss-making products** table: in the **Filters** pane drag `Total Profit` to *Filters on this visual*,
choose **Advanced filtering > is less than > 0**; then also filter `DimProduct[product_key]` as **Top N >
Bottom 10 > By value `Total Profit`**. Many of these products have only a few order lines, so add `Order Lines`
as a column to show this.

Use `product_key` (not `product_name`): several product IDs share one name, so a name-based table adds different
products together and will not match the pipeline's loss-making product list.

Add a text box: *"Discount and profit move together here, but this does not prove that discounts cause losses."*

### Page 4: Customer Analytics

| Visual | Type | Fields |
|---|---|---|
| Customer Count | Card | `Total Customers` |
| Customer Segment Distribution | Donut chart | Legend `DimCustomer[kmeans_segment_label]`; Values `Total Customers` |
| K-Means Cluster Analysis | Table | `ClusterSummary[cluster]`, `ClusterSummary[segment_label]`, `ClusterSummary[customers]`, `ClusterSummary[sales_share_pct]`, `ClusterSummary[profit_share_pct]`, `ClusterSummary[profit_margin_pct]`, `ClusterSummary[median_n_orders]`, `ClusterSummary[median_recency_days]` |
| Customer Value | Column chart | X `DimCustomer[kmeans_segment_label]`; Y `Sales per Customer` |
| Orders per Customer | Column chart | X `DimCustomer[kmeans_segment_label]`; Y `Orders per Customer` |
| Segment Profitability | Combo chart | X `DimCustomer[kmeans_segment_label]`; columns `Total Profit`; line `Profit Margin` |
| Dataset segment (for contrast) | Column chart | X `DimCustomer[dataset_segment]`; Y `Total Sales` |

Add a text box clearly separating the two classifications: *"K-Means segments are behaviour-based clusters
created by this project. Consumer, Corporate and Home Office are the dataset's own labels."*
In the cluster table, select the `_pct` columns > **Column tools > Format > Custom `0.0"%"`**
(their values are already percentages).

### Page 5: Sales Forecast

| Visual | Type | Fields |
|---|---|---|
| Historical, test and future sales | Line chart | X `Forecast[month]`; Y `Actual Sales (Forecast Table)`, `Test Prediction`, `Future Forecast`, `Forecast Lower`, `Forecast Upper` |
| Test period: actual vs predicted | Line chart | X `TestPredictions[month]`; Y `Test Actual`, `Test Random Forest`, `Test Linear Regression`, `Test Seasonal Naive` |
| Forecast table | Table | `Forecast[month]`, `Forecast[sales]`, `Forecast[rough_lower]`, `Forecast[rough_upper]`; visual filter `Forecast[record_type]` = **Future forecast**. Do not add `Forecast[model]`, or the rows collapse into one total. |
| Model evaluation metrics | Table | `ModelMetrics[model]`, `[RMSE]`, `[MAE]`, `[R2]`, `[MAPE_pct]`; turn **Totals off** (Format visual > Totals) and make the visual tall enough to show all 4 models |
| Key metrics | Cards | `RF RMSE`, `RF MAE`, `RF R2`, `RF MAPE %` |

Do **not** add the Year, Category or Region slicers to this page (they do not filter the forecast tables).
In the line chart, rename the series in the legend so the three kinds are clear: *Actual*, *Test prediction
(model tested on known months)*, *Future forecast (not actual data)*. Add this text box:
*"Future values are forecasts, not actual sales. The rough range is the forecast plus or minus 1.96 times the
test RMSE. With only 48 months of history and 12 test months, treat the forecast as a planning guide."*

---

## Step 10. Slicers, navigation and polish

1. **Sync slicers:** **View > Sync slicers**. Select a slicer, tick the pages (1 to 4) where it should apply.
2. **Navigation:** on each page, **Insert > Buttons > Navigator > Page navigator**. Place it along the top;
   the buttons list your pages automatically.
3. **Titles:** give each page a heading text box (for example "Small Business Sales Analytics - Executive Overview")
   and give every visual a title.
4. **Formatting:** select a visual > **Format visual**. Turn on **Data labels** for bar charts, and set
   axis titles (for example "Sales (USD)"). Dollar amounts use the measure formats from `dax_measures.md`.
5. **Alt text:** **Format visual > General > Alt text** (good practice for accessibility).
6. **Check interactions:** click a bar in one visual and make sure the others filter as expected.
7. **Friendly titles:** replace automatic titles such as *Total Sales by month_start* with plain names such as
   *Monthly Sales Trend*. Rename table columns with "Sum of" in front (right-click the field in the visual's well > Rename for this visual).
8. **Tables:** switch **Totals off** for tables where a total makes no sense (cluster numbers, model metrics).
   Select `cluster` and `kmeans_cluster` > **Column tools > Summarization > Don't summarize**.
9. **Line charts over categories:** turn off **Smooth** (Format visual > Lines) so a line between clusters is not drawn as a curve.

## Step 11. Save and screenshots

1. **File > Save as**, name it `Small_Business_Sales_Dashboard.pbix`, save in the `powerbi` folder.
2. **Screenshots:** first clear every slicer (click the eraser icon), so the page shows all the data. Then open each page, press **Windows + Shift + S**, drag over the report, and save in `docs/images/`:
   `dashboard_page1_executive_overview.png`, `dashboard_page2_sales_analysis.png`,
   `dashboard_page3_profitability.png`, `dashboard_page4_customer_analytics.png`,
   `dashboard_page5_forecast.png`. (Or **File > Export > Export to PDF** for a full PDF.)
3. Add the images to the README's screenshot section (Phase 11). The `.pbix` is allowed in Git
   (`.gitignore` does not exclude it). It should be only a few megabytes; if it is very large, upload it to your
   drive and link it instead.

---

## Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| A card shows a different value than the table above | Wrong data type, a slicer is active, or a relationship is missing | Clear slicers; check Step 4 types; check the 4 relationships in Model view |
| Dates look like text, no `DimDate` link | `order_date` loaded as text or Date/Time | Change to **Date**; reload |
| Months sort alphabetically (April, August...) | Sort by column not set | `month_name` > Sort by column > `month_number` |
| Year column is summed as a number | Summarization is Sum | Column tools > Summarization > Don't summarize |
| Measure shows an error about a column | Table not renamed | Rename tables exactly as in `dax_measures.md` |
| `Sales Last Year` is blank | `DimDate` not marked as date table, or the axis is not a date | Mark `DimDate` as the date table; use `DimDate[date]` or the date hierarchy |
| Forecast page shows nothing for a month | The series has no value in that month (normal for Actual vs Future) | Expected: each series only exists in its own months |
| "Many-to-many" warning on a relationship | The "one" side column has duplicates | Check you used `DimProduct[product_key]`, not `product_id` |
| Slicers do not change the forecast visuals | Forecast tables have no relationships by design | Keep forecast visuals on their own page without these slicers |
| CSV loads with one column | Wrong delimiter or encoding | In the import dialog set Delimiter = Comma, File origin = 65001 UTF-8 |
| Report is slow | Large visuals | Use Top N filters on product and city charts |
| Auto date hierarchy still appears | Auto date/time still on | Repeat Step 3 and reload |
| Forecast chart shows only one or two points | The axis uses *Year* from the date hierarchy | Click the arrow next to the axis field and pick `month` itself |
| Loss-making products differ from `eda_low_profit_products.csv` | Table grouped by `product_name` instead of `product_key` | Use `DimProduct[product_key]` |
