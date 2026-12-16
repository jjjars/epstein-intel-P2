#!/usr/bin/env python3
import http.client, ssl, sys, threading, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "archive"
HOST = "www.justice.gov"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Cookie": "justiceGovAgeVerified=true",
    "Connection": "keep-alive",
}

_local = threading.local()

def get_conn():
    conn = getattr(_local, "conn", None)
    if conn is None:
        ctx = ssl.create_default_context()
        conn = http.client.HTTPSConnection(HOST, 443, timeout=45, context=ctx)
        _local.conn = conn
    return conn

def download_one(dataset_name, url):
    out_dir = ARCHIVE_DIR / dataset_name
    out_dir.mkdir(parents=True, exist_ok=True)
    parsed = urllib.parse.urlsplit(url)
    fname = urllib.parse.unquote(parsed.path.split("/")[-1])
    dest = out_dir / fname
    if dest.exists() and dest.stat().st_size > 0:
        return "SKIP", fname

    tmp = out_dir / f".{fname}.part"
    for attempt in range(2):
        try:
            conn = get_conn()
            conn.request("GET", parsed.path, headers=HEADERS)
            resp = conn.getresponse()
            data = resp.read()
            if resp.status != 200 or data[:4] != b"%PDF":
                if resp.status in (429, 503):
                    _local.conn = None
                    continue
                return f"HTTP_{resp.status}", fname
            tmp.write_bytes(data)
            tmp.rename(dest)
            return "OK", fname
        except Exception as e:
            _local.conn = None
            if attempt == 1:
                if tmp.exists():
                    tmp.unlink()
                return f"ERR:{e}", fname
    return "ERR", fname

def main():
    if len(sys.argv) < 2:
        print("Usage: python fetch_from_urls.py /path/to/DataSet_10_urls.txt [...]")
        sys.exit(1)

    tasks = []
    for txt_file in sys.argv[1:]:
        p = Path(txt_file)
        if not p.exists():
            print(f"[WARN] File not found: {p}")
            continue
        for line in p.read_text(errors="ignore").splitlines():
            parts = line.strip().split("\t")
            if len(parts) == 2 and parts[1].lower().endswith(".pdf"):
                tasks.append((parts[0].strip(), parts[1].strip()))

    print(f"Loaded {len(tasks):,} PDF URLs to verify/download...", flush=True)
    ok = skip = err = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(download_one, ds, u) for ds, u in tasks]
        for i, fut in enumerate(as_completed(futures), start=1):
            status, fname = fut.result()
            if status == "OK":
                ok += 1
            elif status == "SKIP":
                skip += 1
            else:
                err += 1
                if err <= 25:
                    print(f"  [WARN] {fname}: {status}", flush=True)
            if i % 1000 == 0 or i == len(tasks):
                print(f"Progress: {i:,}/{len(tasks):,} (new={ok:,}, skipped={skip:,}, err={err:,})", flush=True)

if __name__ == "__main__":
    main()
