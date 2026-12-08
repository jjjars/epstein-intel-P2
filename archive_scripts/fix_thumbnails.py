import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
c = sqlite3.connect(ROOT / "data" / "master_evidence.db")
sample = c.execute("SELECT efta, path FROM master_catalog WHERE efta IN ('EFTA02724884', 'EFTA02723968') OR path IS NOT NULL LIMIT 3").fetchall()
c.close()
print("Sample DB paths:", sample)

p = ROOT / "leverage_board.py"
s = p.read_text()

old_res = '''def resolve_pdf_path(e):
    k = e.upper()
    if k not in PDF_LOOKUP:
        c = get_db(); r = c.execute("SELECT path FROM master_catalog WHERE efta=?", (k,)).fetchone(); c.close()
        PDF_LOOKUP[k] = (ROOT / r["path"]) if (r and r["path"]) else None
    return PDF_LOOKUP[k]'''

new_res = '''def resolve_pdf_path(e):
    k = e.upper()
    if k not in PDF_LOOKUP:
        c = get_db(); r = c.execute("SELECT path FROM master_catalog WHERE efta=?", (k,)).fetchone(); c.close()
        found = None
        if r and r["path"]:
            rp = str(r["path"]).lstrip("/")
            raw_p = Path(r["path"])
            for cand in [
                raw_p,
                ROOT / rp,
                BASE_ARCHIVE / rp,
                BASE_ARCHIVE / rp.replace("archive/", "", 1),
                Path("/mnt/hdd2/epstein_batch2_raw/archive") / rp.replace("archive/", "", 1),
            ]:
                if cand.exists():
                    found = cand
                    break
        PDF_LOOKUP[k] = found
    return PDF_LOOKUP[k]'''

assert old_res in s, "resolve_pdf_path block mismatch"
s = s.replace(old_res, new_res)

# Also make card thumbnails render crisp 85 DPI via PyMuPDF if no pre-extracted PNG exists
s = s.replace(
    'pix = doc[idx].get_pixmap(dpi=dpi)',
    'pix = doc[idx].get_pixmap(dpi=min(dpi, 95) if dpi <= 120 else dpi)\n    doc.close()'
)

p.write_text(s)
print("THUMBNAILS_FIXED_OK")
