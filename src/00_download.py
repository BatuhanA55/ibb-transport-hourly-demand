"""00_download.py - IBB portalindeki saatlik toplu tasima verisini listeler / indirir / (istenirse) hemen temizler.

Kullanim:
  python src/00_download.py --list                                   # hangi aylar var, kac MB
  python src/00_download.py --from 2024-11 --to 2026-10 --clean      # bu araligi indir, her ayi temizle, ham CSV'yi sil
  python src/00_download.py --from 2024-11 --to 2026-10              # sadece indir (ham CSV'ler kalir)
Secenekler: --keep-raw (--clean ile birlikte ham CSV'yi silme). Yarida kesilirse ayni komutu tekrar calistir, bitenleri atlar.
"""
import argparse, importlib, os, pathlib, re, sys, time
import requests

API = os.environ.get("IBB_API", "https://data.ibb.gov.tr/api/3/action/package_show")
OUT = pathlib.Path("data/raw")
PARTS = pathlib.Path("data/clean/parts")
ATTEMPTS = 6
MONTHS = {"ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6, "temmuz": 7, "agustos": 8,
          "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12,
          "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
          "september": 9, "october": 10, "november": 11, "december": 12}
TR = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ü": "u", "Ü": "u",
                    "ö": "o", "Ö": "o", "ç": "c", "Ç": "c"})

session = requests.Session()
session.headers["User-Agent"] = "ybs405-student-project"


def parse_month(name):
    """'Ocak 2020 Toplu Ulasim Verisi' / 'Public Transport Data for April 2020' -> (2020, 1) ya da None"""
    toks = re.findall(r"[a-z]+|\d{4}", (name or "").translate(TR).lower())
    month = next((MONTHS[t] for t in toks if t in MONTHS), None)
    year = next((int(t) for t in toks if t.isdigit() and 2000 <= int(t) <= 2100), None)
    return (year, month) if month and year else None


def get_resources():
    for attempt in range(1, ATTEMPTS + 1):
        try:
            r = session.get(API, params={"id": "hourly-public-transport-data-set"}, timeout=(30, 120))
            r.raise_for_status()
            res = [x for x in r.json()["result"]["resources"] if (x.get("format") or "").upper() == "CSV"]
            for x in res:
                x["_ym"] = parse_month(x.get("name"))
            return sorted(res, key=lambda x: (x["_ym"] is None, x["_ym"] or (0, 0), x.get("name") or ""))
        except (requests.RequestException, OSError, ValueError, KeyError) as e:
            print(f"kaynak listesi alinamadi (deneme {attempt}/{ATTEMPTS}): {e!r}")
            time.sleep(3 * attempt)
    sys.exit("Kaynak listesi alinamadi. Internetini kontrol et.")


def size_mb(r):
    try:
        if r.get("size"):
            return float(r["size"]) / 1e6
        h = session.head(r["url"], allow_redirects=True, timeout=(15, 30))
        return float(h.headers["Content-Length"]) / 1e6
    except Exception:
        return None


def download(url, target):
    part = target.with_suffix(".part")
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with session.get(url, stream=True, timeout=(30, 120)) as dl:
                dl.raise_for_status()
                expected = int(dl.headers.get("Content-Length", 0))
                got = 0
                with open(part, "wb") as fh:
                    for chunk in dl.iter_content(1 << 20):
                        fh.write(chunk)
                        got += len(chunk)
            # Content-Length sikistirilmis boyuttur; sunucu gzip gonderdiyse got ile karsilastirma yapma
            if expected and not dl.headers.get("Content-Encoding") and got != expected:
                raise OSError(f"eksik indi: {got} / {expected} bayt")
            part.replace(target)
            return got
        except (requests.RequestException, OSError) as e:
            print(f"   hata (deneme {attempt}/{ATTEMPTS}): {e!r}")
            time.sleep(3 * attempt)
    return None


def ym(s):
    y, m = s.split("-")
    return int(y), int(m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="kaynaklari ve boyutlari listele, indirme")
    ap.add_argument("--from", dest="start", type=ym, help="baslangic ayi, ornek 2024-11")
    ap.add_argument("--to", dest="end", type=ym, help="bitis ayi, ornek 2026-10")
    ap.add_argument("--clean", action="store_true", help="her dosyayi indirince hemen temizle")
    ap.add_argument("--keep-raw", action="store_true", help="--clean ile ham CSV'yi silme")
    a = ap.parse_args()

    resources = get_resources()
    unparsed = [r for r in resources if r["_ym"] is None]
    sel = [r for r in resources if r["_ym"] and (not a.start or r["_ym"] >= a.start) and (not a.end or r["_ym"] <= a.end)]
    if not a.start and not a.end:
        sel = [r for r in resources if r["_ym"]]

    if a.list:
        print(f"{len(resources)} CSV kaynagi var\n")
        total = 0
        for r in resources:
            mb = size_mb(r)
            total += mb or 0
            ay = f"{r['_ym'][0]}-{r['_ym'][1]:02d}" if r["_ym"] else "?"
            print(f"{ay:8s} {('%7.0f MB' % mb) if mb else '       ? MB'}   {r.get('name')}")
        print(f"\nToplam yaklasik {total / 1000:.1f} GB")
        return

    if unparsed:
        print("UYARI: ay/yil okunamayan kaynaklar atlandi:", [r.get("name") for r in unparsed])
    print(f"{len(sel)} kaynak secildi" + (f" ({sel[0]['_ym']} .. {sel[-1]['_ym']})" if sel else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    clean = None
    if a.clean:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        clean = importlib.import_module("01_clean")
    failed = []
    for i, r in enumerate(sel, 1):
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", r.get("name") or r["id"]).strip("_")
        target = OUT / f"{name}_{r['id'][:8]}.csv"
        print(f"[{i}/{len(sel)}] {r.get('name')}")
        if clean and (PARTS / f"{target.stem}.dq.csv").exists():
            print("   zaten temizlenmis, atlandi")
            continue
        if not target.exists():
            size = download(r["url"], target)
            if size is None:
                failed.append(target.name)
                print("   BASARISIZ")
                continue
            if size < 1000:                              # sadece baslik satiri olan bos ay (ornek: Kasim-Aralik 2024)
                target.unlink()
                print(f"   bos dosya ({size} bayt, sadece baslik), atlandi")
                continue
            print(f"   indirildi ({size / 1e6:.0f} MB)")
        elif not clean:
            print("   zaten var, atlandi")
        if clean:
            try:
                clean.process_file(target, PARTS, delete_raw=not a.keep_raw)
            except Exception as e:                       # bir ay patlarsa digerlerine devam et
                failed.append(target.name)
                print(f"   TEMIZLEME HATASI: {e!r}")
    print("\nBitti.", "Hepsi tamam." if not failed else f"{len(failed)} dosyada sorun var: {failed}")
    if clean and not failed:
        print("Simdi birlestir:  python src/01_clean.py data/raw data/clean   (ham klasor bos olsa da parcalari birlestirir)")
    if failed:
        print("Ayni komutu tekrar calistir, sadece eksikleri dener.")


if __name__ == "__main__":
    main()
