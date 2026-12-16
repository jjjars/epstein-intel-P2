import sqlite3, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")

print("1. Pre-caching Topic Radar & Top Entities...")
conn.executescript("""
DROP TABLE IF EXISTS topic_radar_cache;
CREATE TABLE topic_radar_cache AS
SELECT doc_type, COUNT(*) as total
FROM master_catalog
GROUP BY doc_type
ORDER BY total DESC;
""")
conn.commit()

angara = [r[0] for r in conn.execute("SELECT efta FROM money_traces WHERE amount > 10000 GROUP BY efta ORDER BY MAX(amount) DESC LIMIT 6").fetchall()]
aviation = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type IN ('AVIATION_FLIGHT','AVIATION_ASSET') AND char_len BETWEEN 500 AND 20000 LIMIT 6").fetchall()]
audit_top = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type IN ('COURT_FILING','BANK_WIRE_LEDGER') AND char_len BETWEEN 1000 AND 25000 LIMIT 6").fetchall()]
media = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = 'PHOTO_OR_GARBLED_OCR' AND char_len BETWEEN 200 AND 15000 LIMIT 6").fetchall()]
conn.close()

code = (ROOT / "leverage_board.py.bak").read_text()

# 1. Instant DB path lookup + pre-extracted PNG thumbnail fast-path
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
    if dpi  3
          AND name NOT IN ('United States', 'New York', 'Southern District', 'Court', 'Document', 'Page', 'Exhibit', 'Case')
        GROUP BY name
        ORDER BY docs DESC, total_m DESC
        LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [{"name": r["name"], "type": r["entity_type"], "docs": r["docs"]} for r in rows]'''

new_top = '''def get_top_names(limit=80):
    conn = get_db()
    rows = conn.execute("SELECT name, entity_type, docs FROM top_entities_cache ORDER BY docs DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [{"name": r["name"], "type": r["entity_type"], "docs": r["docs"]} for r in rows]'''

assert old_top in code, "get_top_names mismatch"
code = code.replace(old_top, new_top)

# 3. Real Batch 2 presets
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

# 4. Fast Topic Radar cache + Batch 2 removed files + cleaner readable fonts + auto-load overview
code = code.replace("FROM master_catalog\n        GROUP BY doc_type", "FROM topic_radar_cache")
code = code.replace('RESEARCH / "00_archive_diffs" / "removed_files.txt"', 'RESEARCH / "reports" / "DOJ_MISSING_OR_ZERO_PAGE.txt"')
code = code.replace("REMOVED (41)", "REMOVED (54)")
code = code.replace("font-size: 0.88rem; line-height: 1.5; color: #cbd5e1;", "font-size: 1.02rem; line-height: 1.65; color: #f1f5f9;")
code = code.replace("width: 510px;", "width: 560px;")
code = code.replace("</script>\n</body>", "window.addEventListener('DOMContentLoaded', () => { loadMission('angara'); });\n</script>\n</body>")

(ROOT / "leverage_board.py").write_text(code)
print("2. Upgraded leverage_board.py successfully!")
