# Power BI dashboard

Data model and report for the five research questions. Power BI reads the small tables that `src/03_facts.py` creates (about 100k rows for `fact_hourly`), not the 382 million raw rows.

## 1. Create the tables

```
python src/03_facts.py data/clean/transport_clean.parquet powerbi outputs/q3_anomaly_days.csv
```

This writes `fact_hourly`, `fact_line_daily`, `dim_date`, `dim_transport` and `dim_line` (CSV and Parquet) to `powerbi/`.

## 2. Load and relate

Load the five CSV files plus `outputs/q5_forecast_metrics.csv`. `line_key` is already in `fact_line_daily` and `dim_line`. Mark `dim_date` as the date table.

| From (one) | To (many) |
|---|---|
| dim_date[date] | fact_hourly[date], fact_line_daily[date] |
| dim_transport[transport_type_id] | fact_hourly[transport_type_id], fact_line_daily[transport_type_id] |
| dim_line[line_key] | fact_line_daily[line_key] |

Import `theme.json` (View > Themes > Browse for themes) and paste the measures from `measures.dax`.

## 3. Pages

| Page | Visuals | Question |
|---|---|---|
| Overview | Cards: Passengers, Avg Passengers, Transfer Share. Line chart: Avg Passengers by month, legend transport type. Slicers: year, transport type | Q3 |
| Hourly demand | Line chart: Avg Passengers by hour, legend `day_type`. Line chart: Transfer Share by hour, legend transport type. Slicer: transport type | Q1, Q2 |
| Lines | Bar chart: top 10 lines by Line Passengers. Table: Line Share, Cumulative Line Share. Slicer: transport type | Q4 |
| Unusual days | Line chart: Passengers by date. Table of days where `is_unusual` is true with `unusual_pct` and `unusual_label` | Q3 |
| Forecast | Clustered bar: WAPE_mean by transport type, legend method, filter group (from `q5_forecast_metrics`) | Q5 |

Colours follow the report: Highway blue, Rail orange, Marine green.
