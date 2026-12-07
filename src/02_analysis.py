"""02_analysis.py - Q1-Q5 icin tablolar (CSV). Grafikleri 05_charts_m2.py cizer.

Kullanim:
    python src/02_analysis.py data/clean/transport_clean.parquet outputs
    python src/02_analysis.py data/clean/transport_clean.parquet outputs 2024-03-04     (3. arguman istege bagli: Q5 ornek hafta Pazartesi'si)

Ciktilar (outputs/):
    q1_hourly_by_type_weekend.csv, q2_transfer_share.csv
    q3_monthly.csv          ay x tur: toplam, gun sayisi, gunluk ortalama, onceki aya ve gecen yila gore degisim
    q3_anomaly_days.csv     komsu ayni-gun degerlerine gore sapan gunler (+ resmi tatil / olay adi)
    q3_missing_days.csv     veride hic satiri olmayan gunler (eksik dosya kontrolu)
    q4_line_concentration.csv, q4_summary.csv
    q5_forecast_metrics.csv, q5_weekly_wape.csv, q5_example_week.csv
"""
import sys, pathlib, datetime as dt
import duckdb, numpy as np, pandas as pd, holidays

if len(sys.argv) < 3:
    raise SystemExit(__doc__)
src, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
EXAMPLE_MONDAY = sys.argv[3] if len(sys.argv) > 3 else None

con = duckdb.connect()
con.execute(f"CREATE VIEW t AS SELECT * FROM read_parquet('{src}')")
lo, hi = con.execute("SELECT min(date), max(date) FROM t").fetchone()
print(f"Veri: {lo} .. {hi}")

# ---------------------------------------------------------------- takvim
try:
    TR = holidays.Turkey(years=range(lo.year - 1, hi.year + 2), language="en_US")
except Exception:
    TR = holidays.Turkey(years=range(lo.year - 1, hi.year + 2))
# kutuphanenin bilmedigi idari izin kopruleri ve bilinen olaylar (etiket icin; listede olmayan sapmalar "unexplained" kalir)
BRIDGES = [("2024-04-06", "2024-04-14", "Eid al-Fitr 9-day holiday"),
           ("2024-06-15", "2024-06-23", "Eid al-Adha 9-day holiday")]
EVENTS = [("2023-04-20", "2023-04-20", "Eve of Eid al-Fitr (half-day)"),
          ("2023-06-27", "2023-06-27", "Eve of Eid al-Adha (half-day)"),
          ("2023-02-06", "2023-02-12", "Earthquake week (national mourning)"),
          ("2023-05-14", "2023-05-14", "General election day"),
          ("2023-05-28", "2023-05-28", "Presidential runoff day"),
          ("2024-03-31", "2024-03-31", "Local election day")]

def _expand(ranges):
    m = {}
    for a, b, name in ranges:
        for d in pd.date_range(a, b):
            m[d.date()] = name
    return m
BRIDGE_MAP, EVENT_MAP = _expand(BRIDGES), _expand(EVENTS)

def day_label(d: dt.date) -> str:
    parts = []
    if d in TR: parts.append(TR[d])
    if d in BRIDGE_MAP and BRIDGE_MAP[d] not in parts: parts.append(BRIDGE_MAP[d])
    if d in EVENT_MAP: parts.append(EVENT_MAP[d])
    return "; ".join(parts)

# ---------------------------------------------------------------- Q1, Q2
q1 = con.execute("""
    WITH h AS (SELECT date, hour, transport_type, isodow(date) >= 6 AS is_weekend, SUM(passengers) AS p
               FROM t GROUP BY ALL)
    SELECT transport_type, is_weekend, hour, AVG(p) AS avg_passengers FROM h GROUP BY ALL ORDER BY 1,2,3""").df()
q1.to_csv(out / "q1_hourly_by_type_weekend.csv", index=False)
q2 = con.execute("""
    SELECT transport_type, hour,
           100.0 * SUM(passengers) FILTER (transfer_type = 'Transfer') / SUM(passengers) AS transfer_share_pct
    FROM t GROUP BY ALL ORDER BY 1,2""").df()
q2.to_csv(out / "q2_transfer_share.csv", index=False)

# ---------------------------------------------------------------- Q3: aylik degisim
m = con.execute("""
    WITH d AS (SELECT date, transport_type, SUM(passengers) AS p FROM t GROUP BY ALL),
         a AS (SELECT date, 'All' AS transport_type, SUM(p) AS p FROM d GROUP BY date)
    SELECT date_trunc('month', date) AS month, transport_type, SUM(p) AS passengers, COUNT(DISTINCT date) AS days
    FROM (SELECT * FROM d UNION ALL SELECT * FROM a) GROUP BY ALL ORDER BY 2, 1""").df()
m["month"] = pd.to_datetime(m["month"])
m["avg_daily"] = m["passengers"] / m["days"]
m["days_in_month"] = m["month"].dt.days_in_month
m["complete"] = m["days"] == m["days_in_month"]
m = m.sort_values(["transport_type", "month"])
m["mom_pct"] = m.groupby("transport_type")["avg_daily"].pct_change() * 100
m["yoy_pct"] = m.groupby("transport_type")["avg_daily"].pct_change(12) * 100
m.to_csv(out / "q3_monthly.csv", index=False)

# ---------------------------------------------------------------- Q3: sapan gunler
daily = con.execute("SELECT date, SUM(passengers) AS passengers FROM t GROUP BY date ORDER BY date").df()
daily["date"] = pd.to_datetime(daily["date"])
s = daily.set_index("date")["passengers"].astype(float)
all_days = pd.date_range(s.index.min(), s.index.max())
missing = [d.date() for d in all_days if d not in s.index]
pd.DataFrame({"date": missing}).to_csv(out / "q3_missing_days.csv", index=False)

rows = []
for d, v in s.items():
    nb = [s.get(d + pd.Timedelta(weeks=k)) for k in (-4, -3, -2, -1, 1, 2, 3, 4)]
    nb = np.array([x for x in nb if x is not None and not np.isnan(x)])
    if len(nb) < 4:
        continue
    med = np.median(nb)
    scale = max(np.median(np.abs(nb - med)) / 0.6745, 0.02 * med)      # tabanli sapma, en az %2
    rows.append({"date": d.date(), "weekday": d.day_name(), "passengers": v, "baseline": med,
                 "pct_diff": 100 * (v - med) / med, "robust_z": (v - med) / scale})
dz = pd.DataFrame(rows)
dz["label"] = dz["date"].map(day_label)
anom = dz[(dz.robust_z.abs() > 3.5) & (dz.pct_diff.abs() >= 10)].copy()
anom["explained"] = anom["label"] != ""
anom = anom.sort_values("robust_z", key=abs, ascending=False)
anom.to_csv(out / "q3_anomaly_days.csv", index=False)
dz.to_csv(out / "q3_daily_baseline.csv", index=False)

# ---------------------------------------------------------------- Q4: hat yogunlasmasi
lines = con.execute("""SELECT transport_type_id, transport_type, line, SUM(passengers) AS passengers
                       FROM t GROUP BY ALL ORDER BY passengers DESC""").df()
dl = pathlib.Path(src).parent / "dim_line.csv"
if dl.exists():
    names = pd.read_csv(dl, dtype={"line": str})
    if "passengers" in names.columns:
        names = names.sort_values("passengers", ascending=False)
    names = names.drop_duplicates(["transport_type_id", "line"])
    lines["line"] = lines["line"].astype(str)
    lines = lines.merge(names[["transport_type_id", "line", "line_desc"]], on=["transport_type_id", "line"], how="left")
else:
    lines["line_desc"] = ""
lines["rank_all"] = np.arange(1, len(lines) + 1)
lines["share_all"] = lines["passengers"] / lines["passengers"].sum()
lines["cum_share_all"] = lines["share_all"].cumsum()
lines["rank_in_type"] = lines.groupby("transport_type").cumcount() + 1
lines["share_in_type"] = lines["passengers"] / lines.groupby("transport_type")["passengers"].transform("sum")
lines["cum_share_in_type"] = lines.groupby("transport_type")["share_in_type"].cumsum()
lines.to_csv(out / "q4_line_concentration.csv", index=False)

def gini(x):
    x = np.sort(np.asarray(x, dtype=float)); n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum())) if n and x.sum() else float("nan")

def summarize(scope, d):
    p = d["passengers"].to_numpy(); tot = p.sum(); c = np.cumsum(np.sort(p)[::-1]) / tot
    return {"scope": scope, "n_lines": len(d), "passengers": tot,
            "top1_share": c[0], "top5_share": c[min(4, len(c) - 1)], "top10_share": c[min(9, len(c) - 1)],
            "lines_for_50pct": int(np.searchsorted(c, 0.5) + 1), "lines_for_80pct": int(np.searchsorted(c, 0.8) + 1),
            "gini": gini(p)}
summ = [summarize("All", lines)] + [summarize(k, g) for k, g in lines.groupby("transport_type")]
pd.DataFrame(summ).to_csv(out / "q4_summary.csv", index=False)

# ---------------------------------------------------------------- Q5: tahmin
hourly = con.execute("""SELECT date + hour * INTERVAL 1 HOUR AS ts, transport_type, SUM(passengers) AS y
                        FROM t GROUP BY ALL""").df()
# Satiri olmayan saat = o saatte yolcu yok (ornegin deniz hatti gece calismaz) -> 0 yazilir.
# Ama verisi hic olmayan gunler (eksik dosya/gun) NaN kalir, o haftalar teste alinmaz.
full_idx = pd.date_range(hourly["ts"].min().normalize(), hourly["ts"].max().normalize() + pd.Timedelta(hours=23), freq="h")
days_with_data = set(hourly["ts"].dt.normalize().unique())
has_data = pd.Series(full_idx.normalize().isin(list(days_with_data)), index=full_idx)
def to_hourly(y):
    y = y.groupby(level=0).sum().reindex(full_idx).astype(float)
    return y.where(~(y.isna() & has_data), 0.0)
series = {typ: to_hourly(g.set_index("ts")["y"]) for typ, g in hourly.groupby("transport_type")}
series["All"] = to_hourly(hourly.groupby("ts")["y"].sum())

bad_days = set(BRIDGE_MAP) | set(EVENT_MAP) | {d for d in TR} | set(anom["date"])
def bad_in(a, b):
    return any(d.date() in bad_days for d in pd.date_range(a, b))

def forecasts(y, mon):
    idx = pd.date_range(mon, periods=168, freq="h")
    actual = y.reindex(idx).to_numpy()
    naive = y.reindex(idx - pd.Timedelta(weeks=1)).to_numpy()
    prof = np.mean([y.reindex(idx - pd.Timedelta(weeks=k)).to_numpy() for k in (1, 2, 3, 4)], axis=0)
    return idx, actual, naive, prof

def score(actual, f):
    return np.mean(np.abs(actual - f)), np.sum(np.abs(actual - f)) / np.sum(actual)

mondays = pd.date_range(s.index.min() + pd.Timedelta(days=28), s.index.max() - pd.Timedelta(days=6))
mondays = [d for d in mondays if d.day_of_week == 0]
recs, groups = [], {}
n_hist_bad = n_nan = 0
for mon in mondays:
    history_clean = not bad_in(mon - pd.Timedelta(days=28), mon - pd.Timedelta(days=1))
    week_has_bad = bad_in(mon, mon + pd.Timedelta(days=6))
    if not history_clean:
        n_hist_bad += 1
        continue
    group = "holiday_or_unusual_week" if week_has_bad else "normal_week"
    ok = True
    row = {"monday": mon.date(), "group": group}
    for typ, y in series.items():
        _, a, n, p = forecasts(y, mon)
        if np.isnan(a).any() or np.isnan(n).any() or np.isnan(p).any():
            ok = False; break
        for name, f in (("seasonal_naive", n), ("profile_4w", p)):
            mae, wape = score(a, f)
            recs.append({"monday": mon.date(), "group": group, "transport_type": typ, "method": name, "MAE": mae, "WAPE": wape})
    if ok:
        groups[mon] = group
    else:
        n_nan += 1
        recs = [r for r in recs if r["monday"] != mon.date()]
print(f"Q5 kontrol: {len(mondays)} Pazartesi | gecmisi tatil/sapma icerdigi icin elenen: {n_hist_bad} | eksik saat yuzunden elenen: {n_nan} | kullanilan: {len(groups)}")
wk = pd.DataFrame(recs)
wk.to_csv(out / "q5_weekly_wape.csv", index=False)
if wk.empty:
    raise SystemExit("Q5: uygun test haftasi bulunamadi (eksik saat veya cok fazla tatil)")
metrics = (wk.groupby(["group", "transport_type", "method"])
             .agg(n_weeks=("WAPE", "size"), MAE_mean=("MAE", "mean"), WAPE_mean=("WAPE", "mean"), WAPE_median=("WAPE", "median"))
             .reset_index())
metrics.to_csv(out / "q5_forecast_metrics.csv", index=False)

normal = wk[(wk.group == "normal_week") & (wk.transport_type == "All") & (wk.method == "profile_4w")]
if EXAMPLE_MONDAY:
    ex = pd.Timestamp(EXAMPLE_MONDAY)
    if ex.day_of_week != 0:
        raise SystemExit("Ornek hafta Pazartesi olmali")
else:
    med = normal["WAPE"].median()
    ex = pd.Timestamp(normal.iloc[(normal["WAPE"] - med).abs().argsort().iloc[0]]["monday"])
idx, a, n, p = forecasts(series["All"], ex)
pd.DataFrame({"ts": idx, "actual": a, "seasonal_naive": n, "profile_4w": p}).to_csv(out / "q5_example_week.csv", index=False)

# ---------------------------------------------------------------- ozet
pd.set_option("display.width", 200)
print("\nQ3 aylik (All), gunluk ortalama:")
mm = m[m.transport_type == "All"][["month", "days", "avg_daily", "mom_pct", "yoy_pct", "complete"]].copy()
mm["month"] = mm["month"].dt.strftime("%Y-%m")
print(mm.round(1).to_string(index=False))
print("\nQ3 eksik gun sayisi:", len(missing), "| sapan gun sayisi:", len(anom),
      "| aciklanamayan:", int((~anom.explained).sum()) if len(anom) else 0)
print(anom.head(12)[["date", "weekday", "passengers", "pct_diff", "robust_z", "label"]].round(1).to_string(index=False))
print("\nQ4 ozet:"); print(pd.DataFrame(summ).round(3).to_string(index=False))
print("\nQ5 (normal haftalar) ortalama sonuclar:")
print(metrics[metrics.group == "normal_week"].round(3).to_string(index=False))
print(f"\nQ5 ornek hafta: {ex.date()} | normal hafta sayisi: {int((wk.group=='normal_week').sum() / (4*2))} | tatilli hafta: {int((wk.group!='normal_week').sum() / (4*2))}")
sys.stdout.flush()
import os; os._exit(0)   # duckdb cikis uyarisi cikmasin
