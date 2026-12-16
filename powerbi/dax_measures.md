# DAX Measures and Calculated Columns

These formulas use the **exact table and column names** of the CSV files in `powerbi/dashboard_data/`
(created by `python -m src.run_pipeline`). A test in the project checks that every column used below exists.

## 0. Rename the tables first

When you import a CSV, Power BI names the table after the file. Rename each table (right-click it in the
Data pane > Rename) so the formulas below work exactly as written:

| CSV file | Rename the table to |
|---|---|
| `fact_sales.csv` | `FactSales` |
| `dim_date.csv` | `DimDate` |
| `dim_product.csv` | `DimProduct` |
| `dim_customer.csv` | `DimCustomer` |
| `dim_region.csv` | `DimRegion` |
| `forecast_combined.csv` | `Forecast` |
| `model_metrics.csv` | `ModelMetrics` |
| `test_predictions.csv` | `TestPredictions` |
| `cluster_summary.csv` | `ClusterSummary` |
| `business_insights.csv` | `BusinessInsights` |

Column names stay as in the CSV files (for example `FactSales[sales]`, `DimDate[month_name]`).

## How to create a measure
Select the table **FactSales** in the Data pane, choose **Home > New measure**, paste ONE block below and
press Enter. Each block starts with the measure name, then `=`. Create calculated columns the same way with
**New column**. A `//` line is a comment.

## 1. Core measures

```dax
Total Sales = SUM(FactSales[sales])
```
```dax
Total Profit = SUM(FactSales[profit])
```
```dax
Total Orders = DISTINCTCOUNT(FactSales[order_id])
```
```dax
Total Customers = DISTINCTCOUNT(FactSales[customer_id])
```
```dax
Total Quantity = SUM(FactSales[quantity])
```
```dax
Average Order Value = DIVIDE([Total Sales], [Total Orders])
```
```dax
Profit Margin = DIVIDE([Total Profit], [Total Sales])
```
```dax
Order Lines = COUNTROWS(FactSales)
```
```dax
Average Discount = AVERAGE(FactSales[discount])
```

`DIVIDE` returns blank instead of an error when the denominator is zero.

## 2. Customer and loss measures

```dax
Sales per Customer = DIVIDE([Total Sales], [Total Customers])
```
```dax
Orders per Customer = DIVIDE([Total Orders], [Total Customers])
```
```dax
Loss-Making Lines = CALCULATE(COUNTROWS(FactSales), FactSales[is_loss_making] = TRUE())
```
```dax
Loss-Making Line % = DIVIDE([Loss-Making Lines], [Order Lines])
```
```dax
Loss-Making Products = COUNTROWS(FILTER(VALUES(DimProduct[product_key]), [Total Profit] < 0))
```
```dax
Sales Share % = DIVIDE([Total Sales], CALCULATE([Total Sales], ALLSELECTED()))
```

## 3. Time measures (need `DimDate` marked as the date table)

```dax
Sales Last Year = CALCULATE([Total Sales], SAMEPERIODLASTYEAR(DimDate[date]))
```
```dax
Sales YoY % = DIVIDE([Total Sales] - [Sales Last Year], [Sales Last Year])
```
```dax
Sales YTD = TOTALYTD([Total Sales], DimDate[date])
```

## 4. Calculated columns on FactSales (discount bands)

These match the discount bands used in the EDA (`0%`, `>0-10%`, ... `>50%`).

```dax
FactSales[Discount Band] =
SWITCH(
    TRUE(),
    ROUND(FactSales[discount], 4) = 0, "0%",
    ROUND(FactSales[discount], 4) <= 0.1, ">0-10%",
    ROUND(FactSales[discount], 4) <= 0.2, ">10-20%",
    ROUND(FactSales[discount], 4) <= 0.3, ">20-30%",
    ROUND(FactSales[discount], 4) <= 0.4, ">30-40%",
    ROUND(FactSales[discount], 4) <= 0.5, ">40-50%",
    ">50%"
)
```
```dax
FactSales[Discount Band Order] =
SWITCH(
    TRUE(),
    ROUND(FactSales[discount], 4) = 0, 1,
    ROUND(FactSales[discount], 4) <= 0.1, 2,
    ROUND(FactSales[discount], 4) <= 0.2, 3,
    ROUND(FactSales[discount], 4) <= 0.3, 4,
    ROUND(FactSales[discount], 4) <= 0.4, 5,
    ROUND(FactSales[discount], 4) <= 0.5, 6,
    7
)
```

After creating both, select `Discount Band`, then **Column tools > Sort by column > Discount Band Order**,
so the bands appear in the correct order on charts.

## 5. Forecast measures (tables `Forecast`, `TestPredictions`)

`Forecast[record_type]` has exactly three values: `Actual`, `Test prediction`, `Future forecast`.

```dax
Actual Sales (Forecast Table) = CALCULATE(SUM(Forecast[sales]), Forecast[record_type] = "Actual")
```
```dax
Test Prediction = CALCULATE(SUM(Forecast[sales]), Forecast[record_type] = "Test prediction")
```
```dax
Future Forecast = CALCULATE(SUM(Forecast[sales]), Forecast[record_type] = "Future forecast")
```
```dax
Forecast Lower = CALCULATE(SUM(Forecast[rough_lower]), Forecast[record_type] = "Future forecast")
```
```dax
Forecast Upper = CALCULATE(SUM(Forecast[rough_upper]), Forecast[record_type] = "Future forecast")
```
```dax
Test Actual = SUM(TestPredictions[actual_sales])
```
```dax
Test Random Forest = SUM(TestPredictions[random_forest])
```
```dax
Test Linear Regression = SUM(TestPredictions[linear_regression])
```
```dax
Test Seasonal Naive = SUM(TestPredictions[seasonal_naive])
```

## 6. Model metric measures (table `ModelMetrics`)

The model name in the data is exactly `Random Forest (main model)`.

```dax
RF RMSE = CALCULATE(MAX(ModelMetrics[RMSE]), ModelMetrics[model] = "Random Forest (main model)")
```
```dax
RF MAE = CALCULATE(MAX(ModelMetrics[MAE]), ModelMetrics[model] = "Random Forest (main model)")
```
```dax
RF R2 = CALCULATE(MAX(ModelMetrics[R2]), ModelMetrics[model] = "Random Forest (main model)")
```
```dax
RF MAPE % = CALCULATE(MAX(ModelMetrics[MAPE_pct]), ModelMetrics[model] = "Random Forest (main model)")
```

## 7. K-Means cluster measures (table `ClusterSummary`)

The `_pct` columns already hold percentages as numbers (for example 88.0 means 88.0%).

```dax
Cluster Customers = SUM(ClusterSummary[customers])
```
```dax
Cluster Sales Share % = SUM(ClusterSummary[sales_share_pct])
```
```dax
Cluster Profit Share % = SUM(ClusterSummary[profit_share_pct])
```

## 8. Formatting each measure

Select the measure, then **Measure tools > Format**:

| Measure | Format |
|---|---|
| Total Sales, Total Profit, Average Order Value, Sales per Customer, Sales Last Year, Sales YTD | Currency, 0 or 2 decimals (`$#,0.00`) |
| Profit Margin, Loss-Making Line %, Sales Share %, Sales YoY %, Average Discount | Percentage, 1 decimal |
| Total Orders, Total Customers, Total Quantity, Order Lines, Loss-Making Lines, Loss-Making Products | Whole number with thousands separator |
| Orders per Customer | Decimal, 1 decimal |
| Actual Sales (Forecast Table), Test ..., Future Forecast, Forecast Lower/Upper, RF RMSE, RF MAE | Currency, 0 decimals |
| RF R2 | Decimal, 3 decimals |
| RF MAPE %, Cluster Sales Share %, Cluster Profit Share % | Custom format `0.0"%"` (the value is already a percentage) |
