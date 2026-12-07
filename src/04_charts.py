"""04_charts.py - 1. meeting grafikleri: saatlik talep (Soru 1), aktarma payi (Soru 2), gunluk toplam (kontrol).
Kullanim: python src/04_charts.py data/clean/transport_clean.parquet outputs
Ciktilar: outputs/q1_hourly.png, q2_transfer_share.png, daily_total.csv ve ozet sayilar (ekrana + outputs/summary.txt)
"""
import sys, pathlib
import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

src, out = sys.argv[1], pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
con = duckdb.connect()
con.execute(f"CREATE VIEW t AS SELECT * FROM read_parquet('{src}')")

# renkler: dogrulanmis kategorik palet (ilk 3 slot), sabit sirayla
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e6e5e1"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
TYPES = ["Highway", "Rail", "Marine"]                       # sabit sira: otoyol, rayli, deniz
TYPE_COLOR = {"Highway": BLUE, "Rail": ORANGE, "Marine": AQUA}
thousands = FuncFormatter(lambda v, _: f"{round(v / 1000, 1):g}k" if v >= 1000 else f"{v:.0f}")
pct = FuncFormatter(lambda v, _: f"{v:.0f}%")

plt.rcParams.update({"figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
                     "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.edgecolor": GRID, "font.size": 10})

def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)

lines = []
rng = con.execute("SELECT min(date), max(date), count(DISTINCT date) FROM t").fetchone()
lines.append(f"Veri araligi: {rng[0]} .. {rng[1]} ({rng[2]} gun)")

# ---------------- Soru 1: saatlik talep ----------------
q1 = con.execute("""
    WITH h AS (SELECT date, hour, transport_type, SUM(passengers) AS p FROM t GROUP BY ALL)
    SELECT transport_type, isodow(date) >= 6 AS is_weekend, hour, AVG(p) AS avg_passengers
    FROM h GROUP BY ALL ORDER BY 1, 2, 3""").df()
q1.to_csv(out / "q1_hourly_by_type_weekend.csv", index=False)

fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.2), sharex=True)
for ax, typ in zip(axes, TYPES):
    for weekend, color, name in ((False, BLUE, "Weekday (Mon-Fri)"), (True, ORANGE, "Weekend (Sat-Sun)")):
        d = q1[(q1.transport_type == typ) & (q1.is_weekend == weekend)]
        ax.plot(d.hour, d.avg_passengers, color=color, linewidth=2, label=name)
    style(ax)
    ax.set_title({"Highway": "Highway (bus/metrobus)", "Rail": "Rail", "Marine": "Marine"}[typ], loc="left", color=INK, fontsize=11)
    ax.yaxis.set_major_formatter(thousands)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xlabel("Hour of day")
axes[0].set_ylabel("Average passengers per hour")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="upper right", ncol=2, frameon=False, labelcolor=INK2)
fig.suptitle("Hourly demand by transport type: weekday vs weekend", x=0.01, ha="left", fontsize=13, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.92))
fig.savefig(out / "q1_hourly.png", dpi=200); plt.close(fig)

lines.append("\nSORU 1 - saatlik talep (ortalama yolcu/saat); sabah pik = 05-11, aksam pik = 15-21")
for typ in TYPES:
    row = []
    for weekend, name in ((False, "hafta ici"), (True, "hafta sonu")):
        d = q1[(q1.transport_type == typ) & (q1.is_weekend == weekend)]
        if d.empty: continue
        dam, dpm = d[d.hour.between(5, 11)], d[d.hour.between(15, 21)]
        if dam.empty or dpm.empty: continue
        am = dam.sort_values("avg_passengers", ascending=False).iloc[0]
        pm = dpm.sort_values("avg_passengers", ascending=False).iloc[0]
        row.append(f"{name}: sabah pik {int(am.hour):02d}:00 ({am.avg_passengers:,.0f}), aksam pik {int(pm.hour):02d}:00 ({pm.avg_passengers:,.0f})")
    tot = q1[q1.transport_type == typ].groupby("is_weekend").avg_passengers.sum()
    ratio = f" | hafta sonu/hafta ici gunluk toplam orani {tot[True] / tot[False]:.2f}" if len(tot) == 2 else ""
    lines.append(f"  {typ}: " + " | ".join(row) + ratio)

# ---------------- Soru 2: aktarma payi ----------------
q2 = con.execute("""
    SELECT transport_type, hour,
           100.0 * SUM(passengers) FILTER (transfer_type = 'Transfer') / SUM(passengers) AS transfer_share_pct
    FROM t GROUP BY ALL ORDER BY 1, 2""").df()
q2.to_csv(out / "q2_transfer_share.csv", index=False)

fig, ax = plt.subplots(figsize=(10, 4.4))
for typ in TYPES:
    d = q2[q2.transport_type == typ]
    ax.plot(d.hour, d.transfer_share_pct, color=TYPE_COLOR[typ], linewidth=2, label=typ)
    ax.text(23.25, d.transfer_share_pct.iloc[-1], typ, color=INK2, va="center", fontsize=10)   # dogrudan etiket
style(ax)
ax.yaxis.set_major_formatter(pct); ax.set_xticks(range(0, 24, 2)); ax.set_xlim(0, 25.6)
ax.set_xlabel("Hour of day"); ax.set_ylabel("Share of passengers who transferred")
ax.legend(loc="upper left", ncol=3, frameon=False, labelcolor=INK2)
ax.set_title("Transfer share by hour and transport type", loc="left", fontsize=13, color=INK, pad=14)
fig.tight_layout(); fig.savefig(out / "q2_transfer_share.png", dpi=200); plt.close(fig)

overall = con.execute("""SELECT transport_type, 100.0 * SUM(passengers) FILTER (transfer_type = 'Transfer') / SUM(passengers) AS p
                         FROM t GROUP BY 1 ORDER BY 1""").fetchall()
lines.append("\nSORU 2 - aktarma payi")
lines.append("  Genel (tum saatler): " + ", ".join(f"{k} %{v:.1f}" for k, v in overall))
for typ in TYPES:
    d = q2[q2.transport_type == typ]
    if d.empty: continue
    hi, lo = d.loc[d.transfer_share_pct.idxmax()], d.loc[d.transfer_share_pct.idxmin()]
    lines.append(f"  {typ}: en yuksek saat {int(hi.hour):02d}:00 (%{hi.transfer_share_pct:.1f}), en dusuk saat {int(lo.hour):02d}:00 (%{lo.transfer_share_pct:.1f})")

# ---------------- gunluk toplam (kontrol grafigi) ----------------
dd = con.execute("SELECT date, SUM(passengers) AS passengers FROM t GROUP BY date ORDER BY date").df()
dd.to_csv(out / "daily_total.csv", index=False)
# (gunluk grafik artik 05_charts_m2.py icindeki q3_daily_anomalies.png; burada sadece sayilar)
lines.append("\nGUNLUK TOPLAM (tum turler)")
lines.append(f"  ortalama {dd.passengers.mean():,.0f} yolcu/gun, en dusuk {dd.loc[dd.passengers.idxmin(), 'date']} ({dd.passengers.min():,.0f}), "
             f"en yuksek {dd.loc[dd.passengers.idxmax(), 'date']} ({dd.passengers.max():,.0f})")

con.close()
text = "\n".join(lines)
(out / "summary.txt").write_text(text, encoding="utf-8")
print(text)
print("\nGrafikler:", ", ".join(str(out / f) for f in ("q1_hourly.png", "q2_transfer_share.png")))

sys.stdout.flush()
import os; os._exit(0)   # duckdb cikista zararsiz "nanobind leaked" uyarisi vermesin
