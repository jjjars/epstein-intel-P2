import sqlite3, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")

print("1. Pre-computing top_entities_cache from 8.32M entity rows...")
conn.executescript("""
DROP TABLE IF EXISTS top_entities_cache;
CREATE TABLE top_entities_cache AS
SELECT name, entity_type, COUNT(DISTINCT efta) as docs, SUM(mentions) as total_m
FROM entities_timeline
WHERE entity_type IN ('PERSON', 'ORG') AND length(name) > 3
  AND name NOT IN ('United States', 'New York', 'Southern District', 'Court', 'Document', 'Page', 'Exhibit', 'Case', 'Dear', 'Thank', 'Please', 'Subject', 'Sent', 'From')
GROUP BY name
ORDER BY docs DESC, total_m DESC
LIMIT 250;
CREATE INDEX IF NOT EXISTS idx_ocr_char ON ocr_verified_recoveries(char_count DESC);
""")
conn.commit()

print("2. Selecting top real Batch 2 EFTA presets...")
angara = [r[0] for r in conn.execute("SELECT efta FROM money_traces GROUP BY efta ORDER BY MAX(amount) DESC LIMIT 8").fetchall()]
aviation = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type IN ('AVIATION_FLIGHT','AVIATION_ASSET') ORDER BY char_len DESC LIMIT 8").fetchall()]
audit_top = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type IN ('COURT_FILING','BANK_WIRE_LEDGER') ORDER BY char_len DESC LIMIT 8").fetchall()]
media = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = 'PHOTO_OR_GARBLED_OCR' ORDER BY char_len DESC LIMIT 8").fetchall()]
conn.close()

code = (ROOT / "leverage_board.py.bak").read_text()

old_pdf_block = '''PDF_LOOKUP = {p.stem.upper(): p for p in BASE_ARCHIVE.rglob("*.pdf")}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_line_col(conn):
    cols = [r for r in conn.execute("PRAGMA table_info(line_index)").fetchall()]
    return cols.pop()["name"]

def render_pdf_page_png(efta, page_num=1, dpi=150):
    pdf_path = PDF_LOOKUP.get(efta.upper())'''

new_pdf_block = '''PDF_LOOKUP = {}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def resolve_pdf_path(efta):
    key = efta.upper()
    if key in PDF_LOOKUP:
        return PDF_LOOKUP[key]
    conn = get_db()
    row = conn.execute("SELECT path FROM master_catalog WHERE efta = ?", (key,)).fetchone()
    conn.close()
    if row and row["path"]:
        p = ROOT / row["path"]
        PDF_LOOKUP[key] = p
        return p
    return None

def get_line_col(conn):
    cols = [r for r in conn.execute("PRAGMA table_info(line_index)").fetchall()]
    return cols.pop()["name"]

def render_pdf_page_png(efta, page_num=1, dpi=150):
    pdf_path = resolve_pdf_path(efta)'''

assert old_pdf_block in code, "PDF_LOOKUP block mismatch"
code = code.replace(old_pdf_block, new_pdf_block)

old_top = '''def get_top_names(limit=80):
    conn = get_db()
    rows = conn.execute("""
        SELECT name, entity_type, COUNT(DISTINCT efta) as docs, SUM(mentions) as total_m
        FROM entities_timeline
        WHERE entity_type IN ('PERSON', 'ORG') AND length(name) > 3
          AND name NOT IN ('United States', 'New York', 'Southern District', 'Court', 'Document', 'Page', 'Exhibit', 'Case')
        GROUP BY name
        ORDER BY docs DESC, total_m DESC
        LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [{"name": r["name"], "type": r["entity_type"], "docs": r["docs"]} for r in rows]'''

new_top = '''def get_top_names(limit=80):
    conn = get_db()
    rows = conn.execute("SELECT name, entity_type, docs, total_m FROM top_entities_cache ORDER BY docs DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [{"name": r["name"], "type": r["entity_type"], "docs": r["docs"]} for r in rows]'''

assert old_top in code, "get_top_names mismatch"
code = code.replace(old_top, new_top)

old_presets = '''    presets = {
        "angara": ["EFTA00022364", "EFTA00026525", "EFTA00022399", "EFTA00022423", "EFTA00027019", "EFTA00016036"],
        "aviation": ["EFTA00018778", "EFTA00022855", "EFTA00020584", "EFTA00020592", "EFTA00029206", "EFTA00021666"],
        "audit_top": ["EFTA00036006", "EFTA00018441", "EFTA00011011", "EFTA00034620", "EFTA00034505", "EFTA00029925", "EFTA00035808"],
        "media": ["EFTA00015920", "EFTA00021326", "EFTA00028983", "EFTA00014716", "EFTA00003212"],
    }'''

new_presets = f'''    presets = {{
        "angara": {json.dumps(angara)},
        "aviation": {json.dumps(aviation)},
        "audit_top": {json.dumps(audit_top)},
        "media": {json.dumps(media)},
    }}'''

assert old_presets in code, "presets mismatch"
code = code.replace(old_presets, new_presets)
code = code.replace('RESEARCH / "00_archive_diffs" / "removed_files.txt"', 'RESEARCH / "reports" / "DOJ_MISSING_OR_ZERO_PAGE.txt"')

(ROOT / "leverage_board.py").write_text(code)
print("3. Done! Batch 2 presets & fast lookup active.")
