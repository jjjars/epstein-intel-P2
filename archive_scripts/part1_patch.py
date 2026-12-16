import json, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
real_wires = [r[0] for r in conn.execute("""
    SELECT mt.efta FROM money_traces mt
    JOIN master_catalog m ON mt.efta = m.efta
    WHERE mt.amount BETWEEN 5000 AND 500000000
      AND mt.amount_str LIKE '$%' AND m.char_len BETWEEN 500 AND 30000
    GROUP BY mt.efta ORDER BY MAX(mt.amount) DESC LIMIT 8
""").fetchall()]
flight_travel = [r[0] for r in conn.execute("""
    SELECT efta FROM master_catalog
    WHERE doc_type IN ('AVIATION_FLIGHT', 'AVIATION_ASSET', 'TRAVEL_HOTEL_RECEIPT')
      AND char_len BETWEEN 500 AND 25000
    ORDER BY char_len DESC LIMIT 8
""").fetchall()]
bridges = [r[0] for r in conn.execute("SELECT efta FROM pattern_bridges_cache LIMIT 8").fetchall()]
conn.close()

s = (ROOT / "leverage_board.py").read_text()
s = s.replace(
    'PDF_LOOKUP = {p.stem.upper(): p for p in BASE_ARCHIVE.rglob("*.pdf")}',
    'PDF_LOOKUP = {}\ndef resolve_pdf_path(e):\n    k = e.upper()\n    if k not in PDF_LOOKUP:\n        c = get_db(); r = c.execute("SELECT path FROM master_catalog WHERE efta=?", (k,)).fetchone(); c.close()\n        PDF_LOOKUP[k] = (ROOT / r["path"]) if (r and r["path"]) else None\n    return PDF_LOOKUP[k]'
)
s = s.replace(
    'def render_pdf_page_png(efta, page_num=1, dpi=150):\n    pdf_path = PDF_LOOKUP.get(efta.upper())',
    'def render_pdf_page_png(efta, page_num=1, dpi=150):\n    pre = RESEARCH / "extracted_images" / f"{efta.upper()}_p{page_num:03d}_img01.png"\n    if dpi != 150 and pre.exists(): return pre.read_bytes()\n    pdf_path = resolve_pdf_path(efta)'
)
s = s.replace(
    'pdf_path = PDF_LOOKUP.get(efta.upper())\n    page_count = len(fitz.open(pdf_path)) if pdf_path and pdf_path.exists() else 0',
    'pc_row = conn.execute("SELECT MAX(page_num) as mp FROM picture_index WHERE efta = ?", (efta,)).fetchone()\n    page_count = (pc_row["mp"] or 1) if pc_row else 1'
)
s = s.replace("FROM line_index WHERE efta = ?", "FROM line_index WHERE efta MATCH ?")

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
    rows = conn.execute("SELECT name, entity_type, docs FROM top_entities_cache ORDER BY docs DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [{"name": r["name"], "type": r["entity_type"], "docs": r["docs"]} for r in rows]'''
s = s.replace(old_top, new_top)

old_radar = '''    rows = conn.execute("""
        SELECT doc_type, COUNT(*) as total
        FROM master_catalog
        WHERE doc_type NOT IN ('NEWS_DIGEST', 'PHOTO_OR_GARBLED_OCR')
        GROUP BY doc_type
        ORDER BY total DESC
    """).fetchall()
    for r in rows:
        dt = r["doc_type"]
        eftas = [x["efta"] for x in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = ?", (dt,)).fetchall()]
        rev_cnt = sum(1 for e in eftas if e in reviewed)
        cats.append({"cat": dt, "total": r["total"], "reviewed": rev_cnt})'''
new_radar = '''    rows = conn.execute("SELECT doc_type, total FROM topic_radar_cache ORDER BY total DESC").fetchall()
    for r in rows:
        cats.append({"cat": r["doc_type"], "total": r["total"], "reviewed": 0})'''
s = s.replace(old_radar, new_radar)
s = s.replace("SELECT efta FROM master_catalog WHERE doc_type = ?", "SELECT efta FROM master_catalog WHERE doc_type = ? LIMIT 250")

old_presets = '''    presets = {
        "angara": ["EFTA00022364", "EFTA00026525", "EFTA00022399", "EFTA00022423", "EFTA00027019", "EFTA00016036"],
        "aviation": ["EFTA00018778", "EFTA00022855", "EFTA00020584", "EFTA00020592", "EFTA00029206", "EFTA00021666"],
        "audit_top": ["EFTA00036006", "EFTA00018441", "EFTA00011011", "EFTA00034620", "EFTA00034505", "EFTA00029925", "EFTA00035808"],
        "media": ["EFTA00015920", "EFTA00021326", "EFTA00028983", "EFTA00014716", "EFTA00003212"],
    }'''
new_presets = f'''    presets = {{
        "angara": {json.dumps(real_wires)},
        "aviation": {json.dumps(flight_travel)},
        "audit_top": {json.dumps(bridges)},
        "media": {json.dumps(flight_travel)},
    }}'''
s = s.replace(old_presets, new_presets)
s = s.replace("SELECT efta FROM ocr_verified_recoveries WHERE char_count > 150 ORDER BY char_count DESC LIMIT 12", "SELECT efta FROM ocr_verified_recoveries WHERE rotation != 0 OR method LIKE '%300%' ORDER BY char_count DESC LIMIT 12")
(ROOT / "leverage_board.py").write_text(s)
print("PART1_OK")
