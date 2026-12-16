#!/usr/bin/env python3
import time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "archive"
URL_FILES = ["DataSet_12_urls.txt", "DataSet_11_urls.txt", "DataSet_10_urls.txt", "DataSet_9_urls.txt"]

url_map = {}
for uf in URL_FILES:
    p = ROOT / uf
    if not p.exists():
        continue
    for line in p.read_text().splitlines():
        if "\t" not in line:
            continue
        ds, url = line.split("\t", 1)
        fname = url.split("/")[-1].split("?")[0]
        dest = ARCHIVE / ds / fname
        url_map[dest] = url

print(f"Loaded {len(url_map):,} expected files from URL lists.")

def check_pdf(item):
    dest, url = item
    if not dest.exists() or dest.stat().st_size < 100:
        return (dest, url, "missing_or_empty")
    try:
        with open(dest, "rb") as f:
            if f.read(4) != b"%PDF":
                return (dest, url, "bad_header")
        doc = fitz.open(dest)
        if len(doc) < 1:
            doc.close()
            return (dest, url, "zero_pages")
        doc.close()
        return None
    except Exception as e:
        return (dest, url, f"corrupt:{type(e).__name__}")

bad = []
checked = 0
with ThreadPoolExecutor(max_workers=12) as ex:
    for res in ex.map(check_pdf, url_map.items(), chunksize=500):
        checked += 1
        if res is not None:
            bad.append(res)
        if checked % 250000 == 0:
            print(f"Verified {checked:,}/{len(url_map):,} PDFs (issues found so far: {len(bad)})...")

print(f"Verification complete: {checked:,} checked, {len(bad)} missing/corrupt.")

for dest, url, reason in bad:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()
    repaired = False
    for attempt in range(1, 5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = r.read()
            if data[:4] == b"%PDF":
                dest.write_bytes(data)
                doc = fitz.open(dest)
                if len(doc) >= 1:
                    doc.close()
                    repaired = True
                    print(f"[REPAIRED] {dest.name} (was {reason})")
                    break
                doc.close()
        except Exception:
            time.sleep(1.5 * attempt)
    if not repaired:
        print(f"[STILL_MISSING] {dest.name} ({reason}) -> {url}")
