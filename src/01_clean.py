"""01_clean.py - ham CSV'leri tek tek temizler, aylik Parquet parcalari uretir, sonra birlestirir.

Kullanim:
  python src/01_clean.py data/raw data/clean                 # raw klasorundeki tum CSV'ler
  python src/01_clean.py data/raw data/clean --delete-raw    # temizlenen ham dosyayi siler (disk tasarrufu)

Her CSV (yaklasik 1 GB) ayri islenir, boylece bellek sismez. Zaten islenmis dosyalar atlanir.
NOT (tekrar eden satirlar): Birebir ayni satirlar SILINMEZ. Veri, gorunmeyen ek kirilimlari olan gruplanmis kayitlardan olusuyor;
ornek ay (Temmuz 2024) kontrolunde tekrarlarin %76'si 1 yolculu satir, en cok tekrar eden satirlar yogun istasyon-saatlerde.
Yani bunlar kopya degil, ayni gorunen ayri kayitlar. Silmek yolcu sayisini eksik hesaplatir.
Cikti: data/clean/transport_clean.parquet, data_quality_report.csv, data_quality_by_file.csv, dim_line.csv
"""
import argparse, csv, os, pathlib, sys
import duckdb

MEM = os.environ.get("IBB_MEM", "4GB")        # DuckDB bellek siniri (RAM'in yarisini gecme)
REQUIRED = ["transition_date", "transition_hour", "transport_type_id",
            "transfer_type", "number_of_passage", "number_of_passenger"]
NULLISH = "('', 'none', 'null', 'nan')"
DQ_FIELDS = ["file", "rows_raw", "removed_missing_or_unparseable", "removed_invalid_hour",
             "removed_invalid_transport_type", "removed_negative_value",
             "merged_same_key_rows", "rows_clean", "min_date", "max_date"]


def process_file(csv_path, parts_dir, delete_raw=False):
    csv_path, parts_dir = pathlib.Path(csv_path), pathlib.Path(parts_dir)
    parts_dir.mkdir(parents=True, exist_ok=True)
    stem = csv_path.stem
    fact_out, lines_out, dq_out = (parts_dir / f"{stem}.parquet", parts_dir / f"{stem}.lines.parquet",
                                   parts_dir / f"{stem}.dq.csv")
    if dq_out.exists() and fact_out.exists():
        print(f"  atlandi (zaten islenmis): {stem}")
        if delete_raw and csv_path.exists():
            csv_path.unlink()
        return
    if csv_path.stat().st_size < 1000:
        print(f"  bos dosya (sadece baslik), atlandi: {csv_path.name}")
        if delete_raw:
            csv_path.unlink()
        return
    print(f"  temizleniyor: {csv_path.name} ({csv_path.stat().st_size / 1e6:.0f} MB)")
    tmp = parts_dir / ".duckdb_tmp"
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{MEM}'")
    con.execute("SET preserve_insertion_order=false")
    con.execute(f"SET temp_directory='{tmp.as_posix()}'")
    src = f"read_csv('{csv_path.as_posix()}', all_varchar=true, header=true)"

    # kolon adlarini standartlastir (kucuk harf, bosluk -> _, BOM at)
    cols = {c.strip().lower().replace(" ", "_").lstrip("﻿"): c
            for (c,) in con.execute(f"SELECT column_name FROM (DESCRIBE SELECT * FROM {src})").fetchall()}
    missing = [c for c in REQUIRED if c not in cols] + ([] if ("line_name" in cols or "line" in cols) else ["line_name/line"])
    if missing:
        raise SystemExit(f"{csv_path.name}: su kolonlar yok: {missing}. Bulunanlar: {list(cols)}")
    if "line_name" not in cols:
        print("  UYARI: line_name kolonu yok, 'line' (aciklama) kullanilacak, hat kodlari diger aylarla tutmayabilir")

    def c(name):                      # kolon varsa ifade, yoksa NULL
        return f'"{cols[name]}"' if name in cols else "NULL"
    def txt(name):                    # bos / 'None' / 'NaN' metinleri NULL yap
        return f"CASE WHEN lower(trim({c(name)})) IN {NULLISH} THEN NULL ELSE trim({c(name)}) END"

    # 1) tipleri cevir. Hat kodu = line_name (M2, 34, 500T), yoksa line. transfer: Normal -> Direct, Aktarma/Transfer -> Transfer
    con.execute(f"""
        CREATE TABLE typed AS SELECT
            TRY_CAST(TRY_CAST(trim({c('transition_date')}) AS TIMESTAMP) AS DATE) AS date,
            TRY_CAST(trim({c('transition_hour')}) AS INTEGER)                      AS hour,
            TRY_CAST(trim({c('transport_type_id')}) AS INTEGER)                    AS transport_type_id,
            COALESCE({txt('line_name')}, {txt('line')})                            AS line,
            {txt('line')}                                                          AS line_desc,
            CASE lower(trim({c('transfer_type')}))
                 WHEN 'normal' THEN 'Direct' WHEN 'aktarma' THEN 'Transfer' WHEN 'transfer' THEN 'Transfer' END AS transfer_type,
            TRY_CAST(trim({c('number_of_passage')}) AS BIGINT)                     AS trips,
            TRY_CAST(trim({c('number_of_passenger')}) AS BIGINT)                   AS passengers,
            {txt('product_kind')} AS product_kind, {txt('town')} AS town,
            {txt('station_poi_desc_cd')} AS station, {txt('transaction_type_desc')} AS transaction_type
        FROM {src}
    """)
    # taniyamadigimiz transfer_type degerleri varsa goster (sessizce satir kaybetmeyelim)
    unknown = con.execute(f"""SELECT lower(trim({c('transfer_type')})) v, count(*) FROM {src}
                              WHERE lower(trim({c('transfer_type')})) NOT IN ('normal','aktarma','transfer') OR {c('transfer_type')} IS NULL
                              GROUP BY 1 ORDER BY 2 DESC LIMIT 5""").fetchall()
    if unknown:
        print("  UYARI: taninmayan transfer_type degerleri (bu satirlar atilacak):", unknown)

    # 2) gecersiz satirlari isaretle (her satira tek sebep)
    con.execute("""
        CREATE VIEW flagged AS SELECT *, CASE
            WHEN date IS NULL OR hour IS NULL OR transport_type_id IS NULL OR line IS NULL
                 OR transfer_type IS NULL OR trips IS NULL OR passengers IS NULL THEN 'missing_or_unparseable'
            WHEN hour NOT BETWEEN 0 AND 23           THEN 'invalid_hour'
            WHEN transport_type_id NOT IN (1, 2, 3)  THEN 'invalid_transport_type'
            WHEN trips < 0 OR passengers < 0         THEN 'negative_value'
        END AS reject_reason FROM typed
    """)
    # 3) gecerli satirlar (tekrar eden satirlar KASITLI olarak silinmiyor, bkz. dosya basindaki not)
    con.execute("CREATE VIEW valid AS SELECT * EXCLUDE (reject_reason) FROM flagged WHERE reject_reason IS NULL")
    # 4) istasyon, ilce, bilet turu kirilimlarini topla -> (tarih, saat, tur, hat, transfer)
    con.execute("""CREATE TABLE fact AS SELECT date, hour, transport_type_id, line, transfer_type,
                          SUM(trips) AS trips, SUM(passengers) AS passengers
                   FROM valid GROUP BY date, hour, transport_type_id, line, transfer_type""")
    con.execute("""CREATE TABLE lines AS SELECT transport_type_id, line, line_desc, SUM(passengers) AS passengers
                   FROM valid GROUP BY transport_type_id, line, line_desc""")

    n = lambda sql: con.execute(sql).fetchone()[0]
    rej = dict(con.execute("SELECT reject_reason, count(*) FROM flagged WHERE reject_reason IS NOT NULL GROUP BY 1").fetchall())
    rows_raw, n_valid, rows_clean = n("SELECT count(*) FROM typed"), n("SELECT count(*) FROM valid"), n("SELECT count(*) FROM fact")
    mn, mx = con.execute("SELECT min(date), max(date) FROM fact").fetchone()
    row = {"file": csv_path.name, "rows_raw": rows_raw,
           **{f"removed_{k}": rej.get(k, 0) for k in ("missing_or_unparseable", "invalid_hour", "invalid_transport_type", "negative_value")},
           "merged_same_key_rows": n_valid - rows_clean,
           "rows_clean": rows_clean, "min_date": mn, "max_date": mx}
    removed = sum(v for k, v in row.items() if k.startswith("removed_"))
    assert rows_raw - removed - row["merged_same_key_rows"] == rows_clean, "satir sayilari tutmuyor!"
    if rows_raw and removed / rows_raw > 0.01:
        print(f"  UYARI: satirlarin %{100 * removed / rows_raw:.1f} kadari atildi, nedenini kontrol et: {row}")

    con.execute(f"COPY fact TO '{fact_out.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    con.execute(f"COPY lines TO '{lines_out.as_posix()}' (FORMAT PARQUET)")
    con.close()
    with open(dq_out, "w", newline="", encoding="utf-8") as f:           # en son yazilir: varsa dosya tamam demek
        w = csv.DictWriter(f, fieldnames=DQ_FIELDS); w.writeheader(); w.writerow(row)
    print(f"  tamam: {rows_raw:,} ham satir -> {rows_clean:,} temiz satir ({mn} .. {mx})")
    if delete_raw:
        csv_path.unlink()
    for p in (tmp,):
        if p.exists():
            for q in p.glob("*"): q.unlink()


def merge(parts_dir, out_dir):
    parts_dir, out_dir = pathlib.Path(parts_dir), pathlib.Path(out_dir)
    facts = sorted(p for p in parts_dir.glob("*.parquet") if not p.name.endswith(".lines.parquet"))
    if not facts:
        raise SystemExit("birlestirilecek parca yok")
    flist = "[" + ", ".join(f"'{p.as_posix()}'" for p in facts) + "]"
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{MEM}'")
    # ayni tarih birden fazla dosyada varsa toplamlar ikiye katlanir -> dur
    dup_days = con.execute(f"""SELECT count(*) FROM (SELECT date FROM read_parquet({flist}, filename=true)
                               GROUP BY date HAVING count(DISTINCT filename) > 1)""").fetchone()[0]
    if dup_days:
        raise SystemExit(f"{dup_days} tarih birden fazla dosyada var (dosyalar cakisiyor). Cakisan ayi sil ve tekrar calistir.")
    final = out_dir / "transport_clean.parquet"
    con.execute(f"""COPY (SELECT date, hour, transport_type_id,
                           CASE transport_type_id WHEN 1 THEN 'Highway' WHEN 2 THEN 'Rail' ELSE 'Marine' END AS transport_type,
                           line, transfer_type, trips, passengers
                    FROM read_parquet({flist}) ORDER BY date, hour, transport_type_id, line, transfer_type)
                    TO '{final.as_posix()}' (FORMAT PARQUET, COMPRESSION ZSTD)""")
    llist = "[" + ", ".join(f"'{p.as_posix()}'" for p in sorted(parts_dir.glob("*.lines.parquet"))) + "]"
    con.execute(f"""COPY (SELECT transport_type_id, line, line_desc FROM (
                        SELECT transport_type_id, line, line_desc, SUM(passengers) p FROM read_parquet({llist}) GROUP BY ALL)
                    QUALIFY row_number() OVER (PARTITION BY transport_type_id, line ORDER BY p DESC) = 1
                    ORDER BY transport_type_id, line) TO '{(out_dir / "dim_line.csv").as_posix()}' (HEADER)""")

    rows = []
    for p in sorted(parts_dir.glob("*.dq.csv")):
        with open(p, encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    with open(out_dir / "data_quality_by_file.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=DQ_FIELDS); w.writeheader(); w.writerows(rows)
    total = [(k, sum(int(r[k]) for r in rows)) for k in DQ_FIELDS[1:-2]]
    with open(out_dir / "data_quality_report.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([("step", "rows")] + total)
    print("\nVERI KALITESI (tum dosyalar):")
    for k, v in total:
        print(f"  {k:34s}{v:>14,}")
    mn, mx, nl, nr = con.execute(f"SELECT min(date), max(date), count(DISTINCT (transport_type_id, line)), count(*) FROM read_parquet('{final.as_posix()}')").fetchone()
    print(f"\n{len(rows)} dosya, {nr:,} temiz satir, {mn} .. {mx}, {nl} farkli hat -> {final}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw_dir"); ap.add_argument("out_dir")
    ap.add_argument("--delete-raw", action="store_true", help="temizlenen ham CSV'yi sil")
    a = ap.parse_args()
    out_dir = pathlib.Path(a.out_dir); parts = out_dir / "parts"
    files = sorted(pathlib.Path(a.raw_dir).glob("*.csv"))
    print(f"{len(files)} ham dosya bulundu")
    for i, f in enumerate(files, 1):
        print(f"[{i}/{len(files)}]")
        process_file(f, parts, a.delete_raw)
    merge(parts, out_dir)


if __name__ == "__main__":
    main()
