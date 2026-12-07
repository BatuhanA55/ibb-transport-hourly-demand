"""03_facts.py - Power BI icin yildiz sema.
Kullanim: python src/03_facts.py data/clean/transport_clean.parquet powerbi [outputs/q3_anomaly_days.csv]
Uretir: fact_hourly (.csv + .parquet), fact_line_daily (.csv + .parquet), dim_date.csv, dim_transport.csv, dim_line.csv
"""
import sys, pathlib, shutil
import duckdb, holidays, pandas as pd

src, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
anom_csv = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else None
con = duckdb.connect()
con.execute(f"CREATE VIEW t AS SELECT * FROM read_parquet('{src}')")

def export(name, sql):
    for ext, fmt in (("parquet", "PARQUET"), ("csv", "CSV, HEADER")):
        con.execute(f"COPY ({sql}) TO '{(out / f'{name}.{ext}').as_posix()}' (FORMAT {fmt})")

# fact 1: tarih x saat x tur x transfer (hat toplanmis) -> Q1, Q2, Q3, Q5
export("fact_hourly", """SELECT date, hour, transport_type_id, transfer_type, SUM(trips) AS trips, SUM(passengers) AS passengers
                         FROM t GROUP BY ALL""")
# fact 2: tarih x hat (saat toplanmis) -> Q4
export("fact_line_daily", """SELECT date, transport_type_id, line, CAST(transport_type_id AS VARCHAR) || '|' || line AS line_key, SUM(trips) AS trips, SUM(passengers) AS passengers
                             FROM t GROUP BY ALL""")
# dim_line
dl = pathlib.Path(src).parent / "dim_line.csv"
if dl.exists():
    dim = pd.read_csv(dl, dtype={"line": str})
    dim["line_key"] = dim.transport_type_id.astype(str) + "|" + dim.line
    dim.to_csv(out / "dim_line.csv", index=False)
# dim_transport
pd.DataFrame({"transport_type_id": [1, 2, 3], "transport_type": ["Highway", "Rail", "Marine"]}).to_csv(out / "dim_transport.csv", index=False)
# dim_date (resmi tatil + 02_analysis'in buldugu olagandisi gunler)
lo, hi = con.execute("SELECT min(date), max(date) FROM t").fetchone()
d = pd.DataFrame({"date": pd.date_range(lo, hi)})
tr = holidays.Turkey(years=range(lo.year, hi.year + 1))
d["year"], d["month"], d["month_name"] = d.date.dt.year, d.date.dt.month, d.date.dt.month_name()
d["year_month"] = d.date.dt.strftime("%Y-%m")
d["iso_week"], d["weekday_no"], d["weekday"] = d.date.dt.isocalendar().week, d.date.dt.dayofweek + 1, d.date.dt.day_name()
d["is_weekend"] = d.weekday_no >= 6
d["day_type"] = d.is_weekend.map({True: "Weekend", False: "Weekday"})
d["is_holiday"] = d.date.dt.date.map(lambda x: x in tr)
d["holiday_name"] = d.date.dt.date.map(lambda x: tr.get(x, ""))
d["is_unusual"], d["unusual_pct"], d["unusual_label"] = False, None, ""
if anom_csv is not None and anom_csv.exists():
    a = pd.read_csv(anom_csv, parse_dates=["date"]).set_index("date")
    m = d.date.isin(a.index)
    d.loc[m, "is_unusual"] = True
    d.loc[m, "unusual_pct"] = d.loc[m, "date"].map(a["pct_diff"]).values
    d.loc[m, "unusual_label"] = d.loc[m, "date"].map(a["label"].fillna("Not on our calendar")).values
d.to_csv(out / "dim_date.csv", index=False)
print(d[d.is_unusual].shape[0], "olagandisi gun isaretlendi")
print(con.execute(f"SELECT count(*) FROM read_parquet('{(out / 'fact_hourly.parquet').as_posix()}')").fetchone(), "satir fact_hourly")
print(con.execute(f"SELECT count(*) FROM read_parquet('{(out / 'fact_line_daily.parquet').as_posix()}')").fetchone(), "satir fact_line_daily")
