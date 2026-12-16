#!/usr/bin/env python3
import re, urllib.request
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "archive" / "DataSet 9"
import os
LOG = Path(os.environ.get("EPSTEIN_VERIFY_LOG", "/tmp/verify_batch2.log")).read_text()
REPORT = ROOT / "data" / "reports" / "DOJ_MISSING_OR_ZERO_PAGE.txt"

urls = re.findall(r"\[STILL_MISSING\]\s+(\S+\.pdf)\s+\(([^)]+)\)\s+->\s+(\S+)", LOG)
print(f"Retrying {len(urls)} files with justiceGovAgeVerified=true cookie...")

recovered, unavail = [], []
for fname, reason, url in urls:
    dest = ARCHIVE / fname
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
            "Cookie": "justiceGovAgeVerified=true",
            "Referer": "https://justice.gov"
        })
        with urllib.request.urlopen(req, timeout=25) as r:
            data = r.read()
        if data[:4] == b"%PDF":
            dest.write_bytes(data)
            doc = fitz.open(dest)
            pages = len(doc)
            doc.close()
            if pages >= 1:
                recovered.append(fname)
                print(f"[RECOVERED] {fname} ({pages} pages)")
                continue
            dest.unlink()
            reason = "server_zero_page_pdf"
        else:
            reason = f"non_pdf_response_{len(data)}b"
    except Exception as e:
        reason = f"http_err_{type(e).__name__}"
    unavail.append(f"{fname}\t{reason}\t{url}")
    print(f"[DOJ_UNAVAILABLE] {fname} ({reason})")

REPORT.write_text("\n".join(unavail) + ("\n" if unavail else ""))
print(f"\nDone: {len(recovered)} recovered, {len(unavail)} logged to {REPORT}")
