import re, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")

print("1. Extracting & cleaning valid 1990-2026 dates per EFTA...")
raw_dates = conn.execute("""
    SELECT efta, dates FROM entities_timeline
    WHERE dates IS NOT NULL AND dates != ''
""").fetchall()

MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06",
    "jul": "07", "aug": "08", "sep": "09", "oct": "10", "nov": "11", "dec": "12"
}

efta_best_date = {}
for efta, dstr in raw_dates:
    if efta in efta_best_date and len(efta_best_date[efta]) == 7:
        continue
    s = str(dstr)
    # Match YYYY-MM-DD or YYYY-MM
    m_iso = re.search(r"\b(199\d|20[0-2]\d)-(0[1-9]|1[0-2])", s)
    if m_iso and int(m_iso.group(1)) <= 2026:
        efta_best_date[efta] = f"{m_iso.group(1)}-{m_iso.group(2)}"
        continue
    # Match Month DD, YYYY
    m_txt = re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+(199\d|20[0-2]\d)\b", s, re.I)
    if m_txt and int(m_txt.group(2)) <= 2026:
        efta_best_date[efta] = f"{m_txt.group(2)}-{MONTH_MAP[m_txt.group(1)[:3].lower()]}"
        continue
    # Fallback standalone year 1990..2026
    m_yr = re.search(r"\b(199\d|20[0-2]\d)\b", s)
    if m_yr and int(m_yr.group(1)) <= 2026 and efta not in efta_best_date:
        efta_best_date[efta] = m_yr.group(1)

print(f"   Cleaned valid 1990-2026 dates for {len(efta_best_date):,} documents.")

print("2. Building photo_gallery_cache (205,754 photos + face counts)...")
face_counts = dict(conn.execute("SELECT source_image, COUNT(*) FROM face_index GROUP BY source_image").fetchall())
pics = conn.execute("""
    SELECT picture_id, efta, page_num, width, height
    FROM picture_index
    WHERE category = 'PHOTO_OR_GARBLED_OCR' AND width >= 120 AND height >= 120
""").fetchall()

conn.executescript("""
DROP TABLE IF EXISTS photo_gallery_cache;
CREATE TABLE photo_gallery_cache (
    picture_id TEXT PRIMARY KEY,
    efta TEXT,
    page_num INTEGER,
    width INTEGER,
    height INTEGER,
    clean_date TEXT,
    clean_year TEXT,
    face_count INTEGER
);
""")

rows_to_insert = []
for pic_id, efta, pnum, w, h in pics:
    cd = efta_best_date.get(efta, "UNDATED")
    cy = cd[:4] if cd != "UNDATED" else "UNDATED"
    rows_to_insert.append((pic_id, efta, pnum, w, h, cd, cy, face_counts.get(pic_id, 0)))

conn.executemany("INSERT INTO photo_gallery_cache VALUES (?,?,?,?,?,?,?,?)", rows_to_insert)
conn.executescript("""
CREATE INDEX idx_pg_year ON photo_gallery_cache(clean_year, clean_date);
CREATE INDEX idx_pg_faces ON photo_gallery_cache(face_count DESC);
""")
conn.commit()
print("   Year breakdown (top 12):")
for r in conn.execute("SELECT clean_year, COUNT(*) FROM photo_gallery_cache GROUP BY clean_year ORDER BY clean_year DESC LIMIT 12"):
    print("  ", r)
conn.close()
print("PHOTO_VAULT_DB_READY")
