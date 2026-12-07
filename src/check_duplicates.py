"""check_duplicates.py - bir ham CSV'de birebir tekrar eden satirlar nasil satirlar? Silmek dogru mu?
Kullanim: python src/check_duplicates.py data/raw/<dosya>.csv
"""
import sys
import duckdb

f = sys.argv[1]
con = duckdb.connect()
con.execute("SET memory_limit='4GB'")
con.execute("SET preserve_insertion_order=false")
con.execute(f"CREATE TABLE r AS SELECT * FROM read_csv('{f}', all_varchar=true, header=true)")
cols = [c for (c,) in con.execute("SELECT column_name FROM (DESCRIBE r)").fetchall()]
q = ", ".join(f'"{c}"' for c in cols)
con.execute(f"""CREATE TABLE g AS SELECT {q}, count(*) AS n,
                TRY_CAST(any_value("number_of_passenger") AS BIGINT) AS pax,
                TRY_CAST(any_value("number_of_passage") AS BIGINT) AS trips
                FROM r GROUP BY {q}""")
pd = lambda sql: con.execute(sql).df().to_string(index=False)

print("DOSYA:", f)
print("\n--- GENEL ---")
print(pd("""SELECT sum(n) AS toplam_satir, count(*) AS farkli_satir, sum(n) - count(*) AS tekrar_eden_fazla_satir,
                  round(100.0 * (sum(n) - count(*)) / sum(n), 1) AS tekrar_yuzdesi,
                  sum(pax * n) AS yolcu_hepsi_dahil, sum(pax) AS yolcu_tekrarlar_silinirse,
                  round(100.0 * (sum(pax * n) - sum(pax)) / sum(pax * n), 1) AS yolcu_farki_yuzde
           FROM g"""))
print("\n--- TEKRAR EDEN SATIRLAR HANGI 'yolcu sayisi' DEGERLERINDE? (fazla satir sayisina gore) ---")
print(pd("SELECT pax AS yolcu_sayisi, sum(n - 1) AS fazla_satir FROM g WHERE n > 1 GROUP BY 1 ORDER BY 2 DESC LIMIT 8"))
print("\n--- TUM SATIRLARIN yolcu_sayisi DAGILIMI (ilk 8) ---")
print(pd("SELECT pax AS yolcu_sayisi, sum(n) AS satir FROM g GROUP BY 1 ORDER BY 2 DESC LIMIT 8"))
print("\n--- AYNI SATIR KAC KEZ TEKRARLANMIS? ---")
print(pd("SELECT n AS tekrar_sayisi, count(*) AS grup_sayisi FROM g WHERE n > 1 GROUP BY 1 ORDER BY 2 DESC LIMIT 8"))
print("\n--- EN COK TEKRARLANAN 4 SATIR ---")
print(pd(f"SELECT n, transition_date, transition_hour, line_name, transfer_type, product_kind, town, station_poi_desc_cd, pax FROM g ORDER BY n DESC LIMIT 4"))
