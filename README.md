# Hourly Demand Patterns in Istanbul Public Transport

YBS405 Big Data Management, Piri Reis University. Team: Batuhan Algan, Caner Kurt, Teoman Çelik.

A big data analysis of the IBB Open Data "Hourly Public Transport Data Set": 24 months (August 2022 – July 2024), 381.9 million raw rows, 4.82 billion passengers. Python and DuckDB process one monthly file at a time; Power BI shows the results.

## Research questions
1. Hourly demand by transport type, weekday vs weekend
2. Transfer share by hour and transport type
3. Monthly change and unusual days
4. Line concentration
5. Forecasting with simple methods (seasonal naive vs 4-week profile)

## Repository
| Folder | Content |
|---|---|
| `src/` | Pipeline scripts, numbered in run order |
| `outputs/` | Result tables (CSV) for Q3, Q4 and Q5 |
| `figures/` | Charts used in the report |
| `powerbi/` | Theme, DAX measures and set-up guide for the dashboard |
| `docs/` | Final report |

The raw and clean data are not in the repository because of their size (1.3–1.7 GB per month). `00_download.py` downloads them from the portal.

## Run order
```
pip install -r requirements.txt
python src/00_download.py --from 2022-08 --to 2024-07 --clean   # download + clean month by month
python src/01_clean.py data/raw data/clean                      # merge into data/clean/transport_clean.parquet
python src/02_analysis.py data/clean/transport_clean.parquet outputs   # Q3, Q4, Q5
python src/04_charts.py data/clean/transport_clean.parquet outputs     # Q1, Q2 + charts
python src/05_charts_m2.py outputs                                     # Q3, Q4, Q5 charts
python src/06_check_days.py data/clean/transport_clean.parquet outputs # unexplained days by mode
python src/03_facts.py data/clean/transport_clean.parquet powerbi outputs/q3_anomaly_days.csv  # Power BI tables
```

## Main findings
- Highway and Rail have two commuting peaks on weekdays; Marine does not (weekend demand 1.06× a weekday).
- Transfer share is highest on Marine (18.7%) and peaks mid-morning.
- Demand follows the school year and holidays; 31 of 731 days are unusual.
- 10 of 1,016 lines carry 50.6% of all passengers.
- "Same hour last week" beats the 4-week average in normal weeks (WAPE 4.9% vs 6.9%); errors double around holidays.
