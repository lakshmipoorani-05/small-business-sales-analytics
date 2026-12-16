# Data Model and System Architecture

## 1. System architecture

```mermaid
flowchart LR
    A[Kaggle Global Superstore CSV] --> B[Validate raw data]
    B --> C[Clean data and engineer features]
    C --> D[(MongoDB: small_business_sales.sales)]
    D --> E[Aggregation queries and total checks]
    C --> F[Exploratory data analysis]
    C --> G[Sales forecasting]
    C --> H[Customer segmentation]
    F --> I[Business insights]
    G --> I
    H --> I
    C --> J[Excel workbook]
    G --> J
    H --> J
    I --> J
    C --> K[Power BI CSV files]
    G --> K
    H --> K
    K --> L[Power BI dashboard]
```

## 2. MongoDB model (storage)

- **Database:** `small_business_sales` (created automatically on the first insert).
- **Collection:** `sales`, one **document per order line**, so 51,290 documents for the Kaggle file.
- **Shape:** a flat document with every cleaned column (for example `order_id`, `order_date`, `product_key`,
  `customer_id`, `category`, `region`, `quantity`, `sales`, `discount`, `profit`, `profit_margin`, `year`, `month`).
  MongoDB documents can nest data, but a flat shape suits this project because the data is already one row per line.
- **`_id`:** the original `row_id`, so loading again **updates** documents instead of duplicating them (an "upsert").
- **Indexes:** `order_date`, `category`, `region`, `customer_segment`, `customer_id`, `product_key`
  (they speed up the aggregation queries).
- **Why one collection?** It keeps the design simple. Products and customers are not stored separately because
  the analysis does not need updates to them.

## 3. Power BI model (analysis)

Power BI works best with a **star schema**: one fact table in the middle and small dimension tables around it.

```mermaid
erDiagram
    DimDate ||--o{ FactSales : "date = order_date"
    DimProduct ||--o{ FactSales : "product_key"
    DimCustomer ||--o{ FactSales : "customer_id"
    DimRegion ||--o{ FactSales : "geography_key"
    FactSales {
        int sales_line_id PK
        string order_id
        date order_date FK
        string product_key FK
        string customer_id FK
        int geography_key FK
        int quantity
        float sales
        float discount
        float profit
        float discount_amount
        bool is_loss_making
        float shipping_cost
    }
    DimDate {
        date date PK
        int year
        int quarter_number
        string quarter
        int month_number
        string month_name
        string month_short
        string year_month
        date month_start
        int day_of_month
        int day_of_week_number
        string day_name
        bool is_weekend
    }
    DimProduct {
        string product_key PK
        string product_id
        string product_name
        string category
        string sub_category
    }
    DimCustomer {
        string customer_id PK
        string customer_name
        string dataset_segment
        int kmeans_cluster
        string kmeans_segment_label
    }
    DimRegion {
        int geography_key PK
        string region
        string market
        string country
        string state
        string city
    }
```

### Keys and relationships

| Dimension | Key | Joins to | Type |
|---|---|---|---|
| DimDate | `date` (one row per calendar day) | `FactSales[order_date]` | one to many, single direction |
| DimProduct | `product_key` = `product_id \| product_name` | `FactSales[product_key]` | one to many |
| DimCustomer | `customer_id` | `FactSales[customer_id]` | one to many |
| DimRegion | `geography_key` (one per region, market, country, state, city combination) | `FactSales[geography_key]` | one to many |

Separate result tables (`Forecast`, `ModelMetrics`, `TestPredictions`, `ClusterSummary`, `BusinessInsights`)
are loaded **without relationships** because they describe the business as a whole, not individual sales lines.

### Design choices and trade-offs

- `product_id` is reused for different product names in this dataset, so the product key combines both.
- `DimCustomer` keeps the dataset's own labels (`dataset_segment`: Consumer, Corporate, Home Office) and the
  project's K-Means result (`kmeans_cluster`, `kmeans_segment_label`) in separate columns so they are not confused.
  The K-Means label was computed over the whole period, so it does not change when a year slicer is used.
- A full calendar table (`DimDate`) is generated so time calculations such as "same period last year" work.
- The star schema is built by the pipeline (`src/export_excel.py`) and checked for duplicate keys, missing
  links and matching totals before the CSV files are saved.

## 4. MongoDB model versus Power BI model

| | MongoDB | Power BI |
|---|---|---|
| Purpose | Store cleaned records and run aggregation queries | Interactive reporting |
| Structure | One flat collection of documents | Star schema of related tables |
| Keys | `_id` = original row ID | Surrogate and natural keys across tables |
| Where it is used | `src/database.py` | `powerbi/dashboard_data/*.csv` |
