"""inspect_raw.py - ham CSV'lerin yapisini ozetler (hangi kolon ne iceriyor, hatlar nasil).
Kullanim: python src/inspect_raw.py data/raw
Sonucu aynen sohbete yapistir.
"""
import sys, pathlib
import duckdb

raw = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
files = sorted(raw.glob("*.csv"))
if not files:
    sys.exit("data/raw icinde csv yok")
f = files[0]                                              # ilk dosyaya bakmak yeter
print("DOSYA:", f.name, f"({f.stat().st_size / 1e6:.0f} MB)")
con = duckdb.connect()
con.execute(f"CREATE TABLE r AS SELECT * FROM read_csv('{f.as_posix()}', all_varchar=true, header=true)")
cols = [c for (c,) in con.execute("SELECT column_name FROM (DESCRIBE r)").fetchall()]
print("KOLONLAR:", cols)
print("SATIR SAYISI:", f"{con.execute('SELECT count(*) FROM r').fetchone()[0]:,}")

def has(c): return c in cols
pd = lambda sql: con.execute(sql).df().to_string(index=False)

print("\n--- ULASIM TURU BAZINDA OZET ---")
sel = ["transport_type_id", "count(*) AS satir", "count(DISTINCT line) AS farkli_line"]
for c, alias in (("line_name", "farkli_line_name"), ("town", "farkli_town"), ("station_poi_desc_cd", "farkli_istasyon")):
    if has(c): sel.append(f"count(DISTINCT {c}) AS {alias}")
sel.append("sum(TRY_CAST(number_of_passenger AS BIGINT)) AS toplam_yolcu")
print(pd(f"SELECT {', '.join(sel)} FROM r GROUP BY 1 ORDER BY 1"))

for c in ("road_type", "transfer_type", "product_kind", "transaction_type_desc"):
    if has(c):
        print(f"\n--- {c} DEGERLERI (ilk 10) ---")
        print(pd(f"SELECT {c}, count(*) AS satir FROM r GROUP BY 1 ORDER BY 2 DESC LIMIT 10"))

print("\n--- HER ULASIM TURUNDEN 4 ORNEK SATIR ---")
for t in [x for (x,) in con.execute("SELECT DISTINCT transport_type_id FROM r ORDER BY 1").fetchall()]:
    print(f"\n[transport_type_id = {t}]")
    print(pd(f"SELECT * FROM (SELECT * FROM r WHERE transport_type_id = '{t}') USING SAMPLE 4 ROWS"))

print("\n--- EN KALABALIK 8 'line' DEGERI (turlere gore) ---")
print(pd("""SELECT transport_type_id, line, sum(TRY_CAST(number_of_passenger AS BIGINT)) AS yolcu
           FROM r GROUP BY 1, 2 QUALIFY row_number() OVER (PARTITION BY transport_type_id ORDER BY yolcu DESC) <= 8
           ORDER BY 1, 3 DESC"""))
if has("line_name"):
    print("\n--- EN KALABALIK 8 'line_name' DEGERI (turlere gore) ---")
    print(pd("""SELECT transport_type_id, line_name, sum(TRY_CAST(number_of_passenger AS BIGINT)) AS yolcu
               FROM r GROUP BY 1, 2 QUALIFY row_number() OVER (PARTITION BY transport_type_id ORDER BY yolcu DESC) <= 8
               ORDER BY 1, 3 DESC"""))

print("\n--- AYNI (tarih, saat, tur, line, transfer) ANAHTARINA DUSEN SATIR SAYISI ---")
print(pd("""SELECT count(*) AS anahtar_sayisi, max(n) AS en_cok_satir, round(avg(n), 2) AS ortalama_satir
           FROM (SELECT count(*) AS n FROM r GROUP BY transition_date, transition_hour, transport_type_id, line, transfer_type)"""))
