#!/usr/bin/env python3
import sqlite3, time
from pathlib import Path
import numpy as np
import pymupdf as fitz

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "archive"
DB_PATH = ROOT / "data" / "master_evidence.db"

def scan_page_redactions(page):
    page_area = max(page.rect.width * page.rect.height, 1.0)
    black_area = 0.0
    boxes = 0

    # 1. Check vector black rectangles
    for d in page.get_drawings():
        fill = d.get("fill")
        if fill and all(c <= 0.08 for c in fill):
            r = d["rect"]
            if r.width >= 12 and r.height >= 8 and (r.width * r.height) < page_area * 0.90:
                black_area += r.width * r.height
                boxes += 1

    if boxes > 0:
        return boxes, round(min(100.0, (black_area / page_area) * 100.0), 2), "VECTOR_BLACK_BOX"

    # 2. Fallback: fast 72-DPI pixel scan for rasterized black redaction bars
    pix = page.get_pixmap(dpi=72, colorspace=fitz.csGRAY)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    # Ignore thin outer borders (5px margin)
    inner = arr[5:-5, 5:-5]
    if inner.size == 0:
        return 0, 0.0, "NONE"
    dark_ratio = float(np.mean(inner <= 12)) * 100.0
    if dark_ratio >= 1.5 and dark_ratio <= 85.0:
        return 1, round(dark_ratio, 2), "RASTER_BLACK_REGION"

    return 0, 0.0, "NONE"

def run():
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    done = {r[0] for r in cur.execute("SELECT DISTINCT efta FROM redactions").fetchall()}
    pdfs = sorted(ARCHIVE_DIR.rglob("*.pdf"))
    flagged_pages = 0

    for pdf_path in pdfs:
        efta = pdf_path.stem.upper()
        if efta in done:
            continue
        try:
            doc = fitz.open(pdf_path)
        except Exception:
            continue
        for pno, page in enumerate(doc, start=1):
            boxes, pct, method = scan_page_redactions(page)
            if boxes > 0 and pct >= 1.0:
                cur.execute(
                    "INSERT OR REPLACE INTO redactions (efta, page_num, box_count, redacted_pct, method) VALUES (?, ?, ?, ?, ?)",
                    (efta, pno, boxes, pct, method),
                )
                flagged_pages += 1
        doc.close()

    conn.commit()
    print(f"Redaction scan done in {round(time.time() - t0, 1)}s | Flagged {flagged_pages:,} redacted pages.")
    for r in cur.execute("SELECT efta, page_num, box_count, redacted_pct, method FROM redactions ORDER BY redacted_pct DESC LIMIT 10"):
        print(" ", r)
    conn.close()

if __name__ == "__main__":
    run()
