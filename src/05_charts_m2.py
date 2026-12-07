"""05_charts_m2.py - 2. toplanti grafikleri (Q3, Q4, Q5). Once 02_analysis.py calismis olmali.
Kullanim: python src/05_charts_m2.py outputs
Ciktilar: outputs/q3_monthly.png, q3_daily_anomalies.png, q4_pareto.png, q4_top_lines.png, q5_example_week.png, q5_wape.png
"""
import sys, pathlib
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

out = pathlib.Path(sys.argv[1])
SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e6e5e1"
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
TYPES = ["Highway", "Rail", "Marine"]
TYPE_COLOR = {"Highway": BLUE, "Rail": ORANGE, "Marine": AQUA}
METHOD_COLOR = {"seasonal_naive": ORANGE, "profile_4w": BLUE}
METHOD_NAME = {"seasonal_naive": "Same hour last week", "profile_4w": "Average of last 4 weeks"}
plt.rcParams.update({"figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
                     "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.edgecolor": GRID, "font.size": 10})
def style(ax, grid="y"):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.grid(axis=grid, color=GRID, linewidth=0.8); ax.set_axisbelow(True); ax.tick_params(length=0)
def human(v, _=None):
    return f"{v/1e6:.1f}M" if abs(v) >= 1e6 else (f"{v/1e3:.0f}k" if abs(v) >= 1e3 else f"{v:.0f}")
HUM = FuncFormatter(human)
def save(fig, name):
    fig.savefig(out / name, dpi=200); plt.close(fig)

# ------------------------------------------------ Q3: aylik
m = pd.read_csv(out / "q3_monthly.csv", parse_dates=["month"])
fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.2))
for ax, typ in zip(axes, TYPES):
    d = m[m.transport_type == typ].sort_values("month")
    ax.plot(d.month, d.avg_daily, color=TYPE_COLOR[typ], linewidth=2)
    inc = d[~d.complete]
    if len(inc):
        ax.scatter(inc.month, inc.avg_daily, s=36, facecolor=SURFACE, edgecolor=INK2, zorder=3)
    style(ax); ax.yaxis.set_major_formatter(HUM)
    ax.set_title({"Highway": "Highway (bus/metrobus)", "Rail": "Rail", "Marine": "Marine"}[typ], loc="left", fontsize=11)
    ax.set_ylim(bottom=0)
    ticks = d.month.iloc[::4]
    ax.set_xticks(ticks); ax.set_xticklabels([t.strftime("%b %y") for t in ticks])
axes[0].set_ylabel("Average passengers per day")
fig.suptitle("Monthly demand: average passengers per day", x=0.01, ha="left", fontsize=13)
if (~m.complete).any():
    fig.text(0.99, 0.01, "Hollow dot = month with missing days", ha="right", fontsize=9, color=INK2)
fig.tight_layout(rect=(0, 0.02, 1, 0.93)); save(fig, "q3_monthly.png")

# ------------------------------------------------ Q3: sapan gunler
dz = pd.read_csv(out / "q3_daily_baseline.csv", parse_dates=["date"])
an = pd.read_csv(out / "q3_anomaly_days.csv", parse_dates=["date"]).fillna({"label": ""})
fig, ax = plt.subplots(figsize=(12.5, 4.6))
ax.plot(dz.date, dz.passengers, color=BLUE, linewidth=1.4, label="Daily total (all modes)")
ax.scatter(an.date, an.passengers, s=22, color=ORANGE, zorder=3, label="Unusual day")
# bitisik sapan gunleri bir donem say, her doneme tek etiket
an = an.sort_values("date").reset_index(drop=True)
an["ep"] = (an.date.diff().dt.days.fillna(99) > 2).cumsum()
SHORT = {"Democracy and National Unity Day": "15 Jul", "National Sovereignty and Children's Day": "23 Apr",
         "Labor and Solidarity Day": "1 May", "Eid al-Fitr 9-day holiday": "Eid al-Fitr", "Eid al-Adha 9-day holiday": "Eid al-Adha",
         "Earthquake week (national mourning)": "Earthquake week", "Commemoration of Atat\u00fcrk, Youth and Sports Day": "19 May",
         "Victory Day": "30 Aug", "Eve of Eid al-Fitr (half-day)": "Eid eve", "Eve of Eid al-Adha (half-day)": "Eid eve", "Republic Day": "29 Oct", "New Year's Day": "1 Jan"}
def short_label(text, fallback):
    first = text.split(";")[0].strip() if text else ""
    if not first: return fallback
    return SHORT.get(first, first if len(first) <= 16 else first[:14] + "..")
eps = []
for _, g in an.groupby("ep"):
    r = g.loc[g.pct_diff.abs().idxmax()]
    lab = next((x for x in g.label if x), "")
    eps.append((abs(g.pct_diff).mean() * len(g) ** 0.5, g.date.min(), g.date.max(), r.passengers,
                short_label(lab, g.date.min().strftime("%d %b %Y")), len(g), r.pct_diff))
eps = sorted(eps, reverse=True)[:8]
ymin, ymax = dz.passengers.min(), dz.passengers.max()
n_neg = n_pos = 0
for (_, d0, d1, y, lab, n, pdiff) in sorted(eps, key=lambda e: e[1]):
    mid = d0 + (d1 - d0) / 2
    if pdiff >= 0:
        ty, va = ymax * (1.05 + 0.05 * (n_pos % 2)), "bottom"; n_pos += 1
    else:
        ty, va = ymin * (0.86 - 0.17 * (n_neg % 3)), "top"; n_neg += 1
    ax.annotate(lab, (mid, y), xytext=(mid, ty), textcoords="data", ha="center", va=va, fontsize=8.5, color=INK2,
                arrowprops=dict(arrowstyle="-", color="#b9b8b3", lw=0.7, shrinkA=1, shrinkB=3))
style(ax); ax.yaxis.set_major_formatter(HUM); ax.set_ylim(max(0, ymin * 0.45), ymax * 1.16)
ax.set_ylabel("Passengers per day")
ax.legend(loc="upper left", ncol=2, frameon=False, labelcolor=INK2)
ax.set_title("Daily totals and unusual days (vs same weekday in the 4 weeks before and after)", loc="left", fontsize=12, pad=12)
fig.autofmt_xdate(); fig.tight_layout(); save(fig, "q3_daily_anomalies.png")

# ------------------------------------------------ Q4: pareto
ln = pd.read_csv(out / "q4_line_concentration.csv", dtype={"line": str}).fillna({"line_desc": ""})
fig, ax = plt.subplots(figsize=(9, 4.8))
for typ in TYPES:
    d = ln[ln.transport_type == typ].sort_values("rank_in_type")
    if d.empty: continue
    x = np.r_[0, np.arange(1, len(d) + 1) / len(d) * 100]; y = np.r_[0, d.cum_share_in_type.to_numpy() * 100]
    ax.plot(x, y, color=TYPE_COLOR[typ], linewidth=2, label=f"{typ} ({len(d)} lines)")
style(ax, "both"); ax.set_xlim(0, 100); ax.set_ylim(0, 102)
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%")); ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
ax.set_xlabel("Share of lines (busiest first)"); ax.set_ylabel("Cumulative share of passengers")
ax.legend(loc="lower right", frameon=False, labelcolor=INK2)
ax.set_title("A few lines carry most passengers", loc="left", fontsize=13, pad=12)
fig.tight_layout(); save(fig, "q4_pareto.png")

# ------------------------------------------------ Q4: en kalabalik 10 hat
top = ln.sort_values("passengers", ascending=False).head(10).iloc[::-1]
def lab(r):
    d = str(r.line_desc)[:34].title() if isinstance(r.line_desc, str) and r.line_desc else ""
    return f"{r.line}  {d}".strip()
fig, ax = plt.subplots(figsize=(10, 4.8))
ax.barh([lab(r) for r in top.itertuples()], top.share_all * 100, color=[TYPE_COLOR[t] for t in top.transport_type], height=0.62)
for i, v in enumerate(top.share_all * 100):
    ax.text(v + 0.15, i, f"{v:.1f}%", va="center", fontsize=9, color=INK2)
style(ax, "x"); ax.grid(axis="y", visible=False)
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%")); ax.set_xlim(0, top.share_all.max() * 100 * 1.15)
ax.set_xlabel("Share of all passengers")
handles = [plt.Rectangle((0, 0), 1, 1, color=TYPE_COLOR[t]) for t in TYPES if t in set(top.transport_type)]
ax.legend(handles, [t for t in TYPES if t in set(top.transport_type)], loc="lower right", frameon=False, labelcolor=INK2)
ax.set_title("Ten busiest lines", loc="left", fontsize=13, pad=12)
fig.tight_layout(); save(fig, "q4_top_lines.png")

# ------------------------------------------------ Q5: ornek hafta
ex = pd.read_csv(out / "q5_example_week.csv", parse_dates=["ts"])
fig, ax = plt.subplots(figsize=(12.5, 4.4))
ax.plot(ex.ts, ex.actual, color=INK, linewidth=2, label="Actual")
ax.plot(ex.ts, ex.seasonal_naive, color=ORANGE, linewidth=1.6, label=METHOD_NAME["seasonal_naive"])
ax.plot(ex.ts, ex.profile_4w, color=BLUE, linewidth=1.6, label=METHOD_NAME["profile_4w"])
style(ax); ax.yaxis.set_major_formatter(HUM)
days = ex.ts.dt.normalize().drop_duplicates()
ax.set_xticks(days + pd.Timedelta(hours=12)); ax.set_xticklabels([d.strftime("%a %d %b") for d in days])
for d in days[1:]:
    ax.axvline(d, color=GRID, linewidth=0.8, zorder=0)
ax.set_xlim(ex.ts.min(), ex.ts.max()); ax.set_ylim(0, np.nanmax(ex[["actual", "seasonal_naive", "profile_4w"]].to_numpy()) * 1.22)
ax.set_ylabel("Passengers per hour (all modes)")
ax.legend(loc="upper right", ncol=3, frameon=False, labelcolor=INK2)
ax.set_title(f"Forecast vs actual, week starting {ex.ts.min().strftime('%d %b %Y')}", loc="left", fontsize=13, pad=12)
fig.tight_layout(); save(fig, "q5_example_week.png")

# ------------------------------------------------ Q5: WAPE
mt = pd.read_csv(out / "q5_forecast_metrics.csv")
order = ["All", "Highway", "Rail", "Marine"]
groups = [g for g in ("normal_week", "holiday_or_unusual_week") if g in set(mt.group)]
gtitle = {"normal_week": "Normal weeks", "holiday_or_unusual_week": "Weeks with a holiday or unusual day"}
fig, axes = plt.subplots(1, len(groups), figsize=(6.2 * len(groups) + 1, 4.4), sharey=True, squeeze=False)
ymax = mt.WAPE_mean.max() * 100 * 1.2
for ax, g in zip(axes[0], groups):
    d = mt[mt.group == g]
    w = 0.36
    for j, meth in enumerate(("seasonal_naive", "profile_4w")):
        vals = [d[(d.transport_type == t) & (d.method == meth)].WAPE_mean.mean() * 100 for t in order]
        xs = np.arange(len(order)) + (j - 0.5) * w
        ax.bar(xs, vals, width=w - 0.04, color=METHOD_COLOR[meth], label=METHOD_NAME[meth])
        for x, v in zip(xs, vals):
            if not np.isnan(v): ax.text(x, v + ymax * 0.015, f"{v:.1f}%", ha="center", fontsize=9, color=INK2)
    n = int(d.n_weeks.max())
    ax.set_title(f"{gtitle[g]} (n = {n})", loc="left", fontsize=11)
    ax.set_xticks(range(len(order))); ax.set_xticklabels(order); style(ax); ax.set_ylim(0, ymax)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))
axes[0][0].set_ylabel("WAPE (lower is better)")
h, l = axes[0][0].get_legend_handles_labels()
fig.legend(h, l, loc="upper right", ncol=2, frameon=False, labelcolor=INK2)
fig.suptitle("Forecast error by transport type", x=0.01, ha="left", fontsize=13)
fig.tight_layout(rect=(0, 0, 1, 0.92)); save(fig, "q5_wape.png")

print("Grafikler:", ", ".join(f for f in ("q3_monthly.png", "q3_daily_anomalies.png", "q4_pareto.png", "q4_top_lines.png", "q5_example_week.png", "q5_wape.png")))
sys.stdout.flush()
