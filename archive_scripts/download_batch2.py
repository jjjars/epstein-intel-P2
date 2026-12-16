#!/usr/bin/env python3
import re, sys, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "archive"
BASE_URL = "https:" + "//www.justice.gov"

DATASET_PATHS = {
    "DataSet 12": "/epstein/doj-disclosures/data-set-12-files",
    "DataSet 11": "/epstein/doj-disclosures/data-set-11-files",
    "DataSet 10": "/epstein/doj-disclosures/data-set-10-files",
    "DataSet 9":  "/epstein/doj-disclosures/data-set-9-files",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Cookie": "justiceGovAgeVerified=true",
}

PDF_HREF_RE = re.compile(r'href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\']', re.I)

def fetch_html(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def collect_pdf_urls(dataset_name, list_path):
    base_list_url = BASE_URL + list_path
    all_urls = []
    seen = set()
    page = 0
    while True:
        page_url = f"{base_list_url}?page={page}" if page > 0 else base_list_url
        try:
            html = fetch_html(page_url)
        except Exception as e:
            print(f"[{dataset_name}] Stopped at page {page}: {e}")
            break

        matches = PDF_HREF_RE.findall(html)
        new_in_page = 0
        for href in matches:
            full_url = urllib.parse.urljoin(BASE_URL, href.split("?")[0])
            if full_url not in seen:
                seen.add(full_url)
                all_urls.append(full_url)
                new_in_page += 1

        print(f"[{dataset_name}] Page {page}: +{new_in_page} PDFs (Total: {len(all_urls)})")
        if new_in_page == 0:
            break
        page += 1
        time.sleep(0.25)

    return all_urls

def download_one(url, out_dir):
    fname = urllib.parse.unquote(url.split("/")[-1])
    dest = out_dir / fname
    if dest.exists() and dest.stat().st_size > 0:
        return "SKIP", fname
    tmp = out_dir / f".{fname}.part"
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        if data[:4] != b"%PDF":
            return "NOT_PDF", fname
        tmp.write_bytes(data)
        tmp.rename(dest)
        return "OK", fname
    except Exception as e:
        if tmp.exists():
            tmp.unlink()
        return f"ERR:{e}", fname

def main():
    targets = sys.argv[1:] if len(sys.argv) > 1 else list(DATASET_PATHS.keys())
    for ds in targets:
        if ds not in DATASET_PATHS:
            print(f"Unknown dataset '{ds}'. Choose from: {list(DATASET_PATHS.keys())}")
            continue
        out_dir = ARCHIVE_DIR / ds
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n=== Crawling {ds} ===")
        urls = collect_pdf_urls(ds, DATASET_PATHS[ds])
        print(f"=== Downloading {len(urls)} PDFs into {out_dir} ===")

        ok = skip = err = 0
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(download_one, u, out_dir) for u in urls]
            for i, fut in enumerate(as_completed(futures), start=1):
                status, fname = fut.result()
                if status == "OK":
                    ok += 1
                elif status == "SKIP":
                    skip += 1
                else:
                    err += 1
                    print(f"  [WARN] {fname}: {status}")
                if i % 100 == 0 or i == len(urls):
                    print(f"[{ds}] Progress: {i}/{len(urls)} (new={ok}, skipped={skip}, err={err})")

if __name__ == "__main__":
    main()
