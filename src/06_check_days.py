"""06_check_days.py - aciklanamayan sapan gunleri inceler: veri eksikligi mi (saat/tur kaybi), gercek dusus mu?

Kullanim:
    python src/06_check_days.py data/clean/transport_clean.parquet outputs
Cikti: ekrana tablo + outputs/q3_unexplained_check.csv
Her gun icin: kac saatlik veri var (24 beklenir), ve her ulasim turunun yolcusu ayni haftanin gunu komsu 4+4 haftanin medyanindan % kac sapiyor.
Tek bir turde sert dusus + saat eksigi = veri sorunu olasiligi; tum turlerde birlikte dusus = gercek olay olasiligi.
"""
import sys, pathlib
import duckdb, pandas as pd

if len(sys.argv) < 3:
    raise SystemExit(__doc__)
src, out = sys.argv[1], pathlib.Path(sys.argv[2])
an = pd.read_csv(out / "q3_anomaly_days.csv", parse_dates=["date"])
an = an[~an["explained"].astype(bool)].sort_values("date")
if an.empty:
    raise SystemExit("Aciklanamayan sapan gun yok.")
con = duckdb.connect()
con.execute(f"CREATE VIEW t AS SELECT * FROM read_parquet('{src}')")
daily = con.execute("SELECT date, transport_type, SUM(passengers) p, count(DISTINCT hour) h FROM t GROUP BY ALL").df()
daily["date"] = pd.to_datetime(daily["date"])
hours_all = con.execute("SELECT date, count(DISTINCT hour) h FROM t GROUP BY date").df()
hours_all["date"] = pd.to_datetime(hours_all["date"]); hours_all = hours_all.set_index("date")["h"]
piv = daily.pivot(index="date", columns="transport_type", values="p")
rows = []
for d in an["date"]:
    r = {"date": d.date(), "weekday": d.day_name()[:3], "hours_present": int(hours_all.get(d, 0))}
    for typ in piv.columns:
        base = [piv[typ].get(d + pd.Timedelta(weeks=k)) for k in (-4, -3, -2, -1, 1, 2, 3, 4)]
        base = pd.Series(base).dropna()
        v = piv[typ].get(d)
        r[f"{typ}_pct"] = round(100 * (v - base.median()) / base.median(), 1) if len(base) and pd.notna(v) else None
    rows.append(r)
res = pd.DataFrame(rows)
res.to_csv(out / "q3_unexplained_check.csv", index=False)
pd.set_option("display.width", 200)
print(res.to_string(index=False))
sys.stdout.flush()
import os; os._exit(0)
