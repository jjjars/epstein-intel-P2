import urllib.request
import json, re, sqlite3
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path
import io, fitz
from PIL import Image, ImageDraw
REVIEWED_PATH = Path(__file__).resolve().parent / "data" / "boards" / "reviewed_log.json"

def get_reviewed_set():
    if REVIEWED_PATH.exists():
        return set(json.loads(REVIEWED_PATH.read_text()))
    return set()

def mark_efta_reviewed(efta):
    s = get_reviewed_set()
    if efta:
        s.add(efta)
        REVIEWED_PATH.write_text(json.dumps(sorted(s), indent=2))
    return sorted(s)

def render_stacked_card_png(efta, page_count=1):
    pdf_path = PDF_LOOKUP.get(efta.upper())
    if not pdf_path or not pdf_path.exists():
        return None
    doc = fitz.open(pdf_path)
    pix = doc[0].get_pixmap(dpi=65)
    thumb = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGBA")
    thumb.thumbnail((150, 195))
    tw, th = thumb.size

    stack_layers = min(max(page_count - 1, 0), 3)
    offset = 7
    cw = tw + stack_layers * offset + 8
    ch = th + stack_layers * offset + 8
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    # Draw stacked sheets behind Page 1
    for layer in range(stack_layers, 0, -1):
        lx = layer * offset
        ly = (stack_layers - layer) * offset
        draw.rectangle([lx, ly, lx + tw + 4, ly + th + 4], fill=(15, 23, 42, 240), outline=(56, 189, 248, 190), width=2)

    # Paste Page 1 front sheet
    fx, fy = 0, stack_layers * offset
    draw.rectangle([fx, fy, fx + tw + 4, fy + th + 4], fill=(248, 250, 252, 255), outline=(56, 189, 248, 255), width=2)
    canvas.paste(thumb, (fx + 2, fy + 2))

    # Page count pill badge if multi-page
    if page_count > 1:
        badge_txt = f"{page_count}p"
        bw = len(badge_txt) * 8 + 12
        draw.rectangle([fx + 4, fy + 4, fx + 4 + bw, fy + 22], fill=(2, 132, 199, 245))
        draw.text((fx + 10, fy + 7), badge_txt, fill=(255, 255, 255, 255))

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()

ROOT = Path(__file__).resolve().parent
BASE_ARCHIVE = ROOT / "archive"
RESEARCH = ROOT / "data"
DB_PATH = RESEARCH / "master_evidence.db"
BOARDS_DIR = RESEARCH / "boards"
BOARDS_DIR.mkdir(exist_ok=True)

PDF_LOOKUP = {p.stem.upper(): p for p in BASE_ARCHIVE.rglob("*.pdf")}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_line_col(conn):
    cols = [r for r in conn.execute("PRAGMA table_info(line_index)").fetchall()]
    return cols.pop()["name"]

def render_pdf_page_png(efta, page_num=1, dpi=150):
    pdf_path = PDF_LOOKUP.get(efta.upper())
    if not pdf_path or not pdf_path.exists():
        return None
    doc = fitz.open(pdf_path)
    idx = max(0, min(page_num - 1, len(doc) - 1))
    pix = doc[idx].get_pixmap(dpi=dpi)
    return pix.tobytes("png")

def build_node_for_efta(conn, efta, group="doc", full=False):
    line_col = get_line_col(conn)
    cat = conn.execute("SELECT doc_type, char_len FROM master_catalog WHERE efta = ?", (efta,)).fetchone()
    rec = conn.execute("SELECT method, rotation FROM ocr_verified_recoveries WHERE efta = ?", (efta,)).fetchone()
    dtype = cat["doc_type"] if cat else (rec["method"] if rec else "RECORD")
    money = conn.execute("SELECT MAX(amount) as max_amt FROM money_traces WHERE efta = ?", (efta,)).fetchone()
    max_amt = money["max_amt"] if money and money["max_amt"] else 0

    limit_clause = "" if full else "LIMIT 80"
    lines = conn.execute(f"SELECT page_num, line_num, {line_col} as txt FROM line_index WHERE efta = ? ORDER BY page_num, line_num {limit_clause}", (efta,)).fetchall()
    total_lines = conn.execute("SELECT COUNT(*) as cnt FROM line_index WHERE efta = ?", (efta,)).fetchone()["cnt"]
    preview = " ".join([r["txt"].strip() for r in lines[:4]])[:140] if lines else ""
    line_items = [{"p": r["page_num"], "l": r["line_num"], "t": r["txt"]} for r in lines]

    ents = [r["name"] for r in conn.execute("SELECT DISTINCT name FROM entities_timeline WHERE efta = ? ORDER BY mentions DESC LIMIT 12", (efta,)).fetchall()]
    dates_rows = conn.execute("SELECT DISTINCT dates FROM entities_timeline WHERE efta = ? AND dates IS NOT NULL AND dates != '' LIMIT 10", (efta,)).fetchall()
    raw_dates = []
    for dr in dates_rows:
        for d in re.findall(r"\b(?:19|20)\d{2}(?:-\d{2}-\d{2})?|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+(?:19|20)\d{2}", str(dr["dates"])):
            if d not in raw_dates:
                raw_dates.append(d)

    pdf_path = PDF_LOOKUP.get(efta.upper())
    page_count = len(fitz.open(pdf_path)) if pdf_path and pdf_path.exists() else 0
    label = f"{efta}\n[{dtype}]"
    if rec and rec["rotation"]:
        label += f" ({rec['rotation']}°)"
    if max_amt > 0:
        label += f"\n${max_amt:,.0f}"

    if page_count > 1:
        label += f" ({page_count}p)"
    node_obj = {
        "id": efta,
        "label": label,
        "group": "money" if max_amt >= 100000 else group,
        "title": preview,
        "meta": {
            "type": "DOCUMENT",
            "efta": efta,
            "category": dtype,
            "max_usd": f"${max_amt:,.2f}" if max_amt > 0 else "N/A",
            "page_count": page_count,
            "total_lines": total_lines,
            "is_full": full,
            "dates": raw_dates[:8],
            "entities": ents,
            "lines": line_items
        }
    }
    if page_count > 0:
        node_obj["shape"] = "image"
        node_obj["image"] = f"/api/card_thumb?efta={efta}&pages={page_count}"
        node_obj["shapeProperties"] = {"useBorderWithImage": True}
        node_obj["size"] = 48
    return node_obj

def get_top_names(limit=80):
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
    return [{"name": r["name"], "type": r["entity_type"], "docs": r["docs"]} for r in rows]

def expand_node(node_id):
    conn = get_db()
    nodes, edges = [], []
    if re.match(r"^EFTA\d{8}$", node_id):
        nodes.append(build_node_for_efta(conn, node_id))
        ents = conn.execute("SELECT name, entity_type, SUM(mentions) as m FROM entities_timeline WHERE efta = ? AND length(name) > 2 GROUP BY name ORDER BY m DESC LIMIT 8", (node_id,)).fetchall()
        for r in ents:
            eid = f"ENT:{r['name']}"
            nodes.append({"id": eid, "label": f"{r['name']}\n({r['entity_type']})", "group": "entity", "meta": {"type": "ENTITY", "name": r["name"], "lines": [{"p": 1, "l": 1, "t": f"Entity '{r['name']}' appears {r['m']} times in {node_id}."}]}})
            edges.append({"id": f"{node_id}->{eid}", "from": node_id, "to": eid, "label": f"{r['m']}x", "color": "#f59e0b"})
        wires = conn.execute("SELECT amount_str, nearest_date, context FROM money_traces WHERE efta = ? ORDER BY amount DESC LIMIT 6", (node_id,)).fetchall()
        for idx, w in enumerate(wires):
            wid = f"USD:{node_id}:{idx}"
            nodes.append({"id": wid, "label": f"{w['amount_str']}\n{w['nearest_date'] or ''}", "group": "money", "meta": {"type": "FINANCIAL TRACE", "amount": w["amount_str"], "dates": [w["nearest_date"]] if w["nearest_date"] else [], "lines": [{"p": 1, "l": 1, "t": w["context"]}]}})
            edges.append({"id": f"{node_id}->{wid}", "from": node_id, "to": wid, "label": w["amount_str"], "color": "#ef4444", "width": 3})
    elif node_id.startswith("ENT:"):
        ent_name = node_id[4:]
        docs = conn.execute("SELECT efta, SUM(mentions) as m FROM entities_timeline WHERE name = ? GROUP BY efta ORDER BY m DESC LIMIT 10", (ent_name,)).fetchall()
        for d in docs:
            nodes.append(build_node_for_efta(conn, d["efta"]))
            edges.append({"id": f"{node_id}->{d['efta']}", "from": node_id, "to": d["efta"], "label": f"{d['m']} mentions", "color": "#38bdf8"})
    elif node_id.startswith("FACE:"):
        cid = node_id[5:]
        row = conn.execute("SELECT * FROM face_crossref WHERE person_cluster = ?", (cid,)).fetchone()
        if row and row["all_eftas"]:
            for e in [x.strip() for x in row["all_eftas"].split(";") if x.strip()][:8]:
                nodes.append(build_node_for_efta(conn, e))
                edges.append({"id": f"{node_id}->{e}", "from": node_id, "to": e, "label": "face match", "color": "#a855f7"})
    conn.close()
    return {"nodes": nodes, "edges": edges}

def load_preset(name):
    conn = get_db()
    nodes, edges, seen = [], [], set()
    if name == "faces":
        rows = conn.execute("SELECT * FROM face_crossref ORDER BY appearances DESC LIMIT 12").fetchall()
        for r in rows:
            fid = f"FACE:{r['person_cluster']}"
            eftas = [x.strip() for x in (r["all_eftas"] or "").split(";") if x.strip()]
            nodes.append({
                "id": fid,
                "label": f"{r['person_cluster']}\n({r['appearances']} hits / {r['unique_docs']} docs)\n{r['gender_est'] or '?'} ~{int(r['avg_age_est'] or 0)}y",
                "group": "face",
                "meta": {
                    "type": "FACE CLUSTER",
                    "name": r["person_cluster"],
                    "efta": next(iter(eftas), ""),
                    "page_count": 1 if eftas else 0,
                    "lines": [
                        {"p": 1, "l": 1, "t": f"Cluster: {r['person_cluster']} ({r['appearances']} appearances across {r['unique_docs']} docs)"},
                        {"p": 1, "l": 2, "t": f"Co-occurring names: {r['co_occurring_names'] or 'None'}"},
                        {"p": 1, "l": 3, "t": f"Sample EFTAs: {', '.join(eftas[:10])}"}
                    ]
                }
            })
            seen.add(fid)
            for e in eftas[:2]:
                if e not in seen:
                    nodes.append(build_node_for_efta(conn, e))
                    seen.add(e)
                edges.append({"id": f"{fid}->{e}", "from": fid, "to": e, "color": "#a855f7"})
        conn.close()
        return {"nodes": nodes, "edges": edges}

    presets = {
        "angara": ["EFTA00022364", "EFTA00026525", "EFTA00022399", "EFTA00022423", "EFTA00027019", "EFTA00016036"],
        "aviation": ["EFTA00018778", "EFTA00022855", "EFTA00020584", "EFTA00020592", "EFTA00029206", "EFTA00021666"],
        "audit_top": ["EFTA00036006", "EFTA00018441", "EFTA00011011", "EFTA00034620", "EFTA00034505", "EFTA00029925", "EFTA00035808"],
        "media": ["EFTA00015920", "EFTA00021326", "EFTA00028983", "EFTA00014716", "EFTA00003212"],
    }
    if name == "recovered":
        eftas = [r["efta"] for r in conn.execute("SELECT efta FROM ocr_verified_recoveries WHERE char_count > 150 ORDER BY char_count DESC LIMIT 12").fetchall()]
    elif name == "removed":
        rem = RESEARCH / "00_archive_diffs" / "removed_files.txt"
        eftas = [m.group(1) for line in (rem.read_text().splitlines() if rem.exists() else []) if (m := re.search(r"(EFTA\d{8})", line))]
    else:
        eftas = presets.get(name, presets["angara"])

    for e in eftas:
        if e not in seen:
            nodes.append(build_node_for_efta(conn, e, group="recovered" if name == "recovered" else "doc"))
            seen.add(e)
        ents = conn.execute("SELECT name, SUM(mentions) as m FROM entities_timeline WHERE efta = ? AND length(name) > 3 GROUP BY name ORDER BY m DESC LIMIT 4", (e,)).fetchall()
        for r in ents:
            eid = f"ENT:{r['name']}"
            if eid not in seen:
                nodes.append({"id": eid, "label": r["name"], "group": "entity", "meta": {"type": "ENTITY", "name": r["name"], "lines": [{"p": 1, "l": 1, "t": f"Linked entity: {r['name']}"}]}})
                seen.add(eid)
            edges.append({"id": f"{e}->{eid}", "from": e, "to": eid, "color": "#f59e0b"})
    conn.close()
    return {"nodes": nodes, "edges": edges}

def search_archive(q):
    conn = get_db()
    line_col = get_line_col(conn)
    q_clean = q.strip()
    nodes, edges = [], []
    if re.match(r"^EFTA\d{8}$", q_clean.upper()):
        nodes.append(build_node_for_efta(conn, q_clean.upper()))
    else:
        ents = conn.execute("SELECT name, COUNT(DISTINCT efta) as docs FROM entities_timeline WHERE name LIKE ? GROUP BY name ORDER BY docs DESC LIMIT 5", (f"%{q_clean}%",)).fetchall()
        for r in ents:
            nodes.append({"id": f"ENT:{r['name']}", "label": f"{r['name']}\n({r['docs']} docs)", "group": "entity", "meta": {"type": "ENTITY", "name": r["name"], "lines": [{"p": 1, "l": 1, "t": f"Matched entity across {r['docs']} documents."}]}})
        try:
            hits = conn.execute(f"SELECT DISTINCT efta FROM line_index WHERE {line_col} MATCH ? LIMIT 8", (q_clean,)).fetchall()
        except Exception:
            hits = conn.execute(f"SELECT DISTINCT efta FROM line_index WHERE {line_col} LIKE ? LIMIT 8", (f"%{q_clean}%",)).fetchall()
        for h in hits:
            nodes.append(build_node_for_efta(conn, h["efta"]))
    conn.close()
    return {"nodes": nodes, "edges": edges}

cdn_url = "https://" + "cdn.jsdelivr.net/npm/vis-network@9.1.9/standalone/umd/vis-network.min.js"

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>LEVERAGE // TACTICAL EVIDENCE BOARD v3</title>
<script src="/static/vis-network.min.js"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #070b12; color: #e2e8f0; font-family: 'Segoe UI', Consolas, monospace; overflow: hidden; height: 100vh; display: flex; flex-direction: column; }
  header {
    background: linear-gradient(180deg, #0b1324 0%, #070d19 100%);
    border-bottom: 1px solid #0284c7;
    box-shadow: 0 4px 20px rgba(2, 132, 199, 0.25);
    padding: 8px 16px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    height: 54px;
    flex-shrink: 0;
    z-index: 20;
  }
  .hud-group { display: flex; align-items: center; gap: 6px; background: rgba(15, 23, 42, 0.75); border: 1px solid #1e293b; padding: 4px 8px; border-radius: 6px; }
  .brand { font-size: 1.05rem; font-weight: 800; letter-spacing: 2.5px; color: #38bdf8; text-shadow: 0 0 12px rgba(56,189,248,0.65); padding-right: 6px; white-space: nowrap; }
  .brand span { color: #f59e0b; }
  input[type="text"], select { background: #060b14; border: 1px solid #334155; color: #f8fafc; padding: 5px 9px; font-size: 0.84rem; border-radius: 4px; outline: none; transition: border-color 0.15s; }
  input[type="text"]:focus, select:focus { border-color: #38bdf8; box-shadow: 0 0 8px rgba(56,189,248,0.35); }
  input[type="text"] { width: 210px; }
  button { background: #0f172a; border: 1px solid #334155; color: #cbd5e1; padding: 5px 10px; font-size: 0.8rem; font-weight: 600; letter-spacing: 0.5px; border-radius: 4px; cursor: pointer; transition: all 0.15s; white-space: nowrap; }
  button:hover { background: #0284c7; border-color: #38bdf8; color: #fff; box-shadow: 0 0 10px rgba(56,189,248,0.4); }
  button.primary { background: #0369a1; border-color: #38bdf8; color: #fff; }
  button.red { border-color: #7f1d1d; color: #fca5a5; }
  button.red:hover { background: #dc2626; border-color: #ef4444; color: #fff; }
  button.cyan { border-color: #0e7490; color: #67e8f9; background: #082f49; }
  button.cyan:hover { background: #0891b2; color: #fff; }
  button.green { border-color: #065f46; color: #6ee7b7; }
  button.green:hover { background: #059669; color: #fff; }
  .hud-telemetry { display: flex; align-items: center; gap: 10px; background: #060b14; border: 1px solid #0284c7; padding: 5px 12px; border-radius: 6px; font-size: 0.82rem; font-weight: 700; color: #7dd3fc; cursor: pointer; box-shadow: inset 0 0 12px rgba(2,132,199,0.2); white-space: nowrap; }
  .hud-dot { width: 8px; height: 8px; border-radius: 50%; background: #10b981; box-shadow: 0 0 8px #10b981; }
  .workspace { display: flex; flex: 1; min-height: 0; overflow: hidden; }
  #name-drawer { width: 250px; background: #09101c; border-right: 2px solid #1e293b; padding: 10px; display: none; flex-direction: column; gap: 8px; }
  #name-list { overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 4px; }
  .name-item { background: #0f172a; border: 1px solid #1e293b; padding: 6px 8px; border-radius: 4px; cursor: pointer; font-size: 0.84rem; display: flex; justify-content: space-between; }
  .name-item:hover { border-color: #f59e0b; background: #1f1a0d; }
  #board { flex: 1; background-color: #050911; background-image: radial-gradient(circle at 50% 50%, rgba(14,165,233,0.08) 0%, transparent 70%), linear-gradient(rgba(14,165,233,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(14,165,233,0.05) 1px, transparent 1px); background-size: 100% 100%, 40px 40px, 40px 40px; }
  #dossier { width: 510px; background: #0a101d; border-left: 1px solid #1e293b; padding: 14px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; }
  .dossier-title { font-size: 1rem; font-weight: 700; letter-spacing: 1px; color: #38bdf8; border-bottom: 1px solid #1e293b; padding-bottom: 6px; display: flex; justify-content: space-between; align-items: center; }
  .breadcrumbs { display: flex; gap: 5px; flex-wrap: wrap; }
  .crumb { background: #1e293b; color: #7dd3fc; padding: 2px 7px; border-radius: 3px; font-size: 0.75rem; cursor: pointer; }
  .badge { display: inline-block; padding: 3px 7px; border-radius: 4px; font-size: 0.76rem; font-weight: 700; background: #1e293b; color: #fbbf24; margin-right: 4px; }
  .page-strip { display: flex; gap: 8px; overflow-x: auto; padding: 6px 0; }
  .page-card { text-align: center; flex-shrink: 0; }
  .page-card img { height: 155px; border: 2px solid #1e293b; border-radius: 4px; cursor: zoom-in; display: block; }
  .page-card.active img { border-color: #38bdf8; box-shadow: 0 0 12px rgba(56,189,248,0.6); }
  .lines-box { background: #060a11; border: 1px solid #1e293b; padding: 10px; border-radius: 6px; font-size: 0.88rem; line-height: 1.5; color: #cbd5e1; }
  .line-row { padding: 2px 4px; border-radius: 3px; }
  .line-row:hover { background: #0f172a; }
  .cite-link { color: #38bdf8; font-weight: 700; cursor: pointer; text-decoration: underline; margin-right: 6px; }
  .cite-link:hover { color: #fbbf24; }
  mark { background: #f59e0b; color: #070b12; font-weight: 700; padding: 0 3px; border-radius: 2px; }
  .hit-card { background: #0f172a; border: 1px solid #1e293b; padding: 8px; border-radius: 5px; margin-bottom: 7px; cursor: pointer; }
  .hit-card:hover { border-color: #38bdf8; }
  pre { background: #060a11; border: 1px solid #1e293b; padding: 10px; border-radius: 6px; white-space: pre-wrap; font-size: 0.9rem; line-height: 1.45; color: #cbd5e1; }
  #timeline-bar { height: 50px; flex-shrink: 0; background: #070d19; border-top: 1px solid #1e293b; padding: 6px 14px; display: flex; align-items: center; gap: 10px; overflow-x: auto; }
  .tl-label { font-size: 0.78rem; font-weight: 700; letter-spacing: 1px; color: #38bdf8; white-space: nowrap; }
  .tl-chip { background: #0f172a; border: 1px solid #f59e0b; color: #fef3c7; padding: 3px 9px; border-radius: 4px; font-size: 0.78rem; cursor: pointer; white-space: nowrap; }
  .tl-chip:hover { background: #d97706; color: #fff; }
  #lightbox { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.94); z-index: 999; align-items: center; justify-content: center; flex-direction: column; }
  #lightbox > img { max-width: 92vw; max-height: 70vh; border: 2px solid #38bdf8; }
  #lb-strip { display: flex; gap: 8px; max-width: 92vw; overflow-x: auto; padding: 8px 4px; margin-top: 8px; }
  .lb-thumb { text-align: center; cursor: pointer; flex-shrink: 0; opacity: 0.65; transition: all 0.15s; }
  .lb-thumb:hover, .lb-thumb.active { opacity: 1; }
  .lb-thumb img { height: 92px; border: 2px solid #334155; border-radius: 4px; display: block; }
  .lb-thumb.active img { border-color: #38bdf8; box-shadow: 0 0 12px rgba(56,189,248,0.8); }
</style>
</head>
<body>
<header>
  <div class="hud-group">
    <div class="brand">LEVERAGE <span>//</span> OPS</div>
    <input type="text" id="q" placeholder="Search EFTA, name, keyword..." onkeydown="if(event.key==='Enter') runSearch()">
    <button class="primary" onclick="runSearch()">PIN</button>
    <button class="green" onclick="toggleRadar()">RADAR</button>
    <button class="green" onclick="toggleNames()">NAMES</button>
  </div>

  <div class="hud-group">
    <select id="missionSelect" onchange="if(this.value){ loadMission(this.value); this.value=''; }" style="border-color:#f59e0b;color:#fef3c7;font-weight:600">
      <option value="">LOAD MISSION...</option>
      <option value="angara">01 // ANGARA & UBS ($14.2M+)</option>
      <option value="aviation">02 // AVIATION & AIRCRAFT</option>
      <option value="audit_top">03 // GPU ANOMALY OUTLIERS</option>
      <option value="recovered">04 // 300DPI RECOVERED (772)</option>
      <option value="faces">05 // FACE CLUSTERS (118)</option>
      <option value="removed">06 // DOJ REMOVED FILES (41)</option>
      <option value="media">07 // SPOKEN AUDIO FILES (5)</option>
    </select>
    <button class="cyan" onclick="explainCluster()">AI CLUSTER</button>
    <select id="llmModel" title="Local Ollama Model"><option value="qwen2.5:7b">qwen2.5:7b</option></select>
  </div>

  <div class="hud-group">
    <button onclick="isolateSelected()">ISOLATE</button>
    <button onclick="network.fit()">FIT</button>
    <button id="freezeBtn" onclick="toggleFreeze()">FREEZE</button>
    <button onclick="saveBoard()">SAVE</button>
    <select id="boardSelect" onchange="loadSavedBoard(this.value)"><option value="">BOARDS...</option></select>
    <button class="red" onclick="clearBoard()">CLEAR</button>
  </div>

  <div class="hud-telemetry" id="active-hud" onclick="if(currentNodeId) focusNode(currentNodeId)" title="Click to center on active target">
    <div class="hud-dot"></div>
    <span id="hud-text">CARDS: 0 | TARGET: NONE</span>
  </div>
</header>
<div class="workspace">
  <aside id="radar-drawer" style="width:290px;background:#09101c;border-right:2px solid #1e293b;padding:10px;display:none;flex-direction:column;gap:8px">
    <div style="font-size:0.88rem;font-weight:700;color:#10b981">📡 TOPIC RADAR & COVERAGE</div>
    <div style="font-size:0.76rem;color:#94a3b8">Click any category to drop the next 8 unreviewed stacked-page cards onto your board:</div>
    <div id="radar-list" style="overflow-y:auto;flex:1;display:flex;flex-direction:column;gap:6px"></div>
  </aside>
  <aside id="name-drawer">
    <div style="font-size:0.88rem;font-weight:700;color:#10b981">TOP ENTITIES & NAMES</div>
    <input type="text" id="nameFilter" style="width:100%" placeholder="Filter names..." oninput="renderNameList()">
    <div id="name-list"></div>
  </aside>
  <div id="board"></div>
  <aside id="dossier">
    <div class="dossier-title"><span>TACTICAL DOSSIER INSPECTOR</span><span style="font-size:0.75rem;color:#94a3b8">←/→ Page | ↑/↓ Card</span></div>
    <div id="breadcrumbs" class="breadcrumbs"></div>
    <div id="dossier-content" style="font-size:0.84rem;color:#94a3b8">• <b>Click</b> any card for scans & clickable <code>[P:L]</code> citations.<br>• <b>Double-click</b> any card to pull connected entities & wires.<br>• Use <b>← / →</b> arrow keys to flip pages, <b>↑ / ↓</b> to step through cards.</div>
  </aside>
</div>
<div id="timeline-bar"><div class="tl-label">⏱ BOARD TIMELINE:</div><div id="timeline-items" style="display:flex;gap:8px"></div></div>
<div id="lightbox" onclick="if(event.target.id==='lightbox') this.style.display='none'">
  <img id="lb-img" src="">
  <div id="lb-caption" style="color:#e2e8f0;margin-top:6px;font-size:0.95rem">Use ← / → Arrow Keys to flip pages | Click outside to close</div>
  <div id="lb-strip"></div>
</div>
<script>
const nodes = new vis.DataSet([]);
const edges = new vis.DataSet([]);
let frozen = false, isolated = false, currentNodeId = null, currentPage = 1, currentMaxPages = 1, showAllPages = false;
let historyStack = [], allNames = [], activeHighlight = '';

const network = new vis.Network(document.getElementById('board'), { nodes, edges }, {
  nodes: { shape: 'box', margin: 12, font: { color: '#f8fafc', size: 16, face: 'Consolas, monospace', bold: true }, borderWidth: 2, shadow: { enabled: true, color: 'rgba(0,0,0,0.7)', size: 12 } },
  groups: {
    doc: { color: { background: '#0f172a', border: '#38bdf8', highlight: { background: '#1e3a8a', border: '#7dd3fc' } } },
    money: { color: { background: '#2a0e14', border: '#ef4444', highlight: { background: '#7f1d1d', border: '#fca5a5' } } },
    entity: { color: { background: '#1f1a0d', border: '#f59e0b', highlight: { background: '#78350f', border: '#fcd34d' } } },
    recovered: { color: { background: '#1e1035', border: '#a855f7', highlight: { background: '#581c87', border: '#d8b4fe' } } },
    face: { color: { background: '#27102c', border: '#ec4899', highlight: { background: '#831843', border: '#f9a8d4' } } }
  },
  edges: { width: 2, smooth: { type: 'curvedCW', roundness: 0.15 }, font: { color: '#94a3b8', size: 13, strokeWidth: 3, strokeColor: '#070b12' }, arrows: { to: { enabled: true, scaleFactor: 0.7 } } },
  physics: { barnesHut: { gravitationalConstant: -4500, centralGravity: 0.25, springLength: 195 } }
});

function mergeGraph(data) {
  (data.nodes || []).forEach(n => { if (!nodes.get(n.id)) nodes.add(n); else nodes.update(n); });
  (data.edges || []).forEach(e => { if (!edges.get(e.id)) edges.add(e); });
  rebuildTimeline(); const ht = document.getElementById("hud-text"); if (ht && !currentNodeId) ht.innerText = `CARDS: ${nodes.length} | TARGET: NONE`;
}

function rebuildTimeline() {
  const events = [];
  nodes.forEach(n => { ((n.meta && n.meta.dates) || []).forEach(d => events.push({ date: d, id: n.id, label: n.id })); });
  events.sort((a, b) => a.date.localeCompare(b.date));
  const box = document.getElementById('timeline-items');
  if (!events.length) { box.innerHTML = '<span style="color:#64748b;font-size:0.8rem">No dated nodes pinned yet.</span>'; return; }
  box.innerHTML = events.slice(0, 40).map(ev => `<div class="tl-chip" onclick="focusNode('${ev.id}')"><b>${ev.date}</b> → ${ev.label}</div>`).join('');
}

function focusNode(id) {
  if (!nodes.get(id)) return;
  network.selectNodes([id]);
  network.focus(id, { scale: 1.1, animation: { duration: 400 } });
  selectCard(id);
}

function toggleFreeze() {
  frozen = !frozen;
  network.setOptions({ physics: { enabled: !frozen } });
  document.getElementById('freezeBtn').innerText = frozen ? 'UNFREEZE' : 'FREEZE';
}

function isolateSelected() {
  if (!currentNodeId) return;
  isolated = !isolated;
  if (!isolated) { nodes.forEach(n => nodes.update({ id: n.id, opacity: 1.0 })); return; }
  const keep = new Set([currentNodeId, ...network.getConnectedNodes(currentNodeId)]);
  nodes.forEach(n => nodes.update({ id: n.id, opacity: keep.has(n.id) ? 1.0 : 0.15 }));
}

async function toggleRadar() {
  const drawer = document.getElementById('radar-drawer');
  if (drawer.style.display === 'flex') { drawer.style.display = 'none'; return; }
  drawer.style.display = 'flex';
  await refreshRadar();
}

async function refreshRadar() {
  const res = await fetch('/api/radar');
  const cats = await res.json();
  document.getElementById('radar-list').innerHTML = cats.map(c => {
    const pct = c.total ? Math.round((c.reviewed / c.total) * 100) : 0;
    const label = c.cat.replace('SPECIAL:', '');
    return `<div class="name-item" style="flex-direction:column;gap:4px" onclick="loadRadarBatch('${c.cat}')">
      <div style="display:flex;justify-content:space-between;width:100%"><b>${label}</b><span style="color:#38bdf8">${c.reviewed}/${c.total}</span></div>
      <div style="width:100%;height:5px;background:#1e293b;border-radius:3px"><div style="width:${pct}%;height:100%;background:#10b981;border-radius:3px"></div></div>
    </div>`;
  }).join('');
}

async function loadRadarBatch(cat) {
  const res = await fetch('/api/radar_batch?cat=' + encodeURIComponent(cat));
  mergeGraph(await res.json());
}

async function markReviewed(efta) {
  await fetch('/api/review?efta=' + encodeURIComponent(efta));
  if (nodes.get(efta)) nodes.update({ id: efta, borderWidth: 4, color: { border: '#10b981', background: '#064e3b' } });
  if (document.getElementById('radar-drawer').style.display === 'flex') refreshRadar();
}

async function toggleNames() {
  const drawer = document.getElementById('name-drawer');
  if (drawer.style.display === 'flex') { drawer.style.display = 'none'; return; }
  drawer.style.display = 'flex';
  if (!allNames.length) { const res = await fetch('/api/names'); allNames = await res.json(); }
  renderNameList();
}

function renderNameList() {
  const q = document.getElementById('nameFilter').value.toLowerCase();
  const filtered = allNames.filter(x => x.name.toLowerCase().includes(q));
  document.getElementById('name-list').innerHTML = filtered.map(x => `<div class="name-item" onclick="pinEntity('${x.name.replace(/'/g, "\\'")}')"><span>${x.name}</span><span style="color:#f59e0b">${x.docs}</span></div>`).join('');
}

async function pinEntity(name) {
  const eid = 'ENT:' + name;
  if (!nodes.get(eid)) nodes.add({ id: eid, label: name, group: 'entity', meta: { type: 'ENTITY', name, lines: [{ p: 1, l: 1, t: 'Pinned entity: ' + name }] } });
  const res = await fetch('/api/expand?id=' + encodeURIComponent(eid));
  mergeGraph(await res.json());
  focusNode(eid);
}

async function loadMission(name) { const res = await fetch('/api/preset?name=' + encodeURIComponent(name)); mergeGraph(await res.json()); }
async function runSearch() { const q = document.getElementById('q').value.trim(); if (!q) return; activeHighlight = q; const res = await fetch('/api/search?q=' + encodeURIComponent(q)); mergeGraph(await res.json()); }
function clearBoard() { nodes.clear(); edges.clear(); currentNodeId = null; document.getElementById('dossier-content').innerHTML = ''; rebuildTimeline(); const ht = document.getElementById("hud-text"); if (ht && !currentNodeId) ht.innerText = `CARDS: ${nodes.length} | TARGET: NONE`; }
async function refreshSavedList() { const res = await fetch('/api/boards'); const list = await res.json(); document.getElementById('boardSelect').innerHTML = '<option value="">LOAD BOARD...</option>' + list.map(b => `<option value="${b}">${b}</option>`).join(''); }
async function saveBoard() { const name = prompt('Board name:', 'ops_board_' + new Date().toISOString().slice(0,10)); if (!name) return; await fetch('/api/save', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name, nodes: nodes.get(), edges: edges.get() }) }); loadOllamaModels();
refreshSavedList(); }
async function loadSavedBoard(name) { if (!name) return; const res = await fetch('/api/load?name=' + encodeURIComponent(name)); const data = await res.json(); clearBoard(); mergeGraph(data); }

function highlightText(raw, term) {
  let safe = (raw || '').replace(/</g, '&lt;');
  if (!term || term.length < 2) return safe;
  const esc = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return safe.replace(new RegExp('(' + esc + ')', 'gi'), '<mark>$1</mark>');
}

async function openMatchedDoc(efta, term, page, lineNum) {
  if (term) activeHighlight = term;
  if (!nodes.get(efta)) {
    const res = await fetch('/api/search?q=' + encodeURIComponent(efta));
    mergeGraph(await res.json());
  }
  if (currentNodeId && currentNodeId.startsWith('ENT:') && !edges.get(currentNodeId + '->' + efta)) {
    edges.add({ id: currentNodeId + '->' + efta, from: currentNodeId, to: efta, color: '#38bdf8' });
  }
  focusNode(efta);
  if (page) setTimeout(() => jumpToPage(efta, page, lineNum), 250);
}

async function renderEntityHits(entName) {
  activeHighlight = entName;
  const box = document.getElementById('dossier-content');
  box.innerHTML = `<div style="color:#38bdf8">Loading all matched documents for <b>${entName}</b>...</div>`;
  const res = await fetch('/api/entity_hits?name=' + encodeURIComponent(entName));
  const data = await res.json();
  const encName = encodeURIComponent(entName);
  let html = `<div><span class="badge">ENTITY</span><span class="badge" style="color:#fbbf24">${data.count} MATCHED DOCS</span></div>`;
  html += `<h3 style="margin:6px 0;color:#f8fafc">${entName}</h3>`;
  html += `<div style="font-size:0.8rem;color:#94a3b8;margin-bottom:8px">Click any document below to pin & inspect it, or click a <code>[P:L]</code> badge to jump straight to that scan:</div>`;
  html += data.hits.map(h => {
    const snipHtml = (h.snippets || []).map(s =>
      `<div style="margin-top:4px;font-size:0.84rem;color:#cbd5e1"><span class="cite-link" onclick="event.stopPropagation(); openMatchedDoc('${h.efta}', decodeURIComponent('${encName}'), ${s.p}, ${s.l})">[P${s.p}:L${s.l}]</span>${highlightText(s.t, entName)}</div>`
    ).join('');
    return `<div class="hit-card" onclick="openMatchedDoc('${h.efta}', decodeURIComponent('${encName}'))"><div style="display:flex;justify-content:space-between"><b style="color:#38bdf8">${h.efta}</b><span class="badge">${h.doc_type} (${h.mentions}x)</span></div>${snipHtml}</div>`;
  }).join('');
  box.innerHTML = html;
}

function jumpToPage(efta, page, lineNum) {
  currentPage = page;
  const ht = document.getElementById("hud-text");
  if (ht) ht.innerText = `CARDS: ${nodes.length} | ${efta} (P${currentPage}/${currentMaxPages}${lineNum ? ':L' + lineNum : ''})`;
  document.querySelectorAll('.page-card').forEach(el => el.classList.remove('active'));
  const card = document.getElementById('pcard-' + page);
  if (card) { card.classList.add('active'); card.scrollIntoView({ behavior: 'smooth', inline: 'center' }); }
  openZoom(`/api/page_img?efta=${efta}&page=${page}&dpi=220`, `${efta} - Page ${page}${lineNum ? ' (Line ' + lineNum + ')' : ''}`);
}

function openZoom(url, caption) {
  const lb = document.getElementById('lightbox');
  const lbImg = document.getElementById('lb-img');
  if (!lb || !lbImg) return;
  lbImg.src = url;
  const capEl = document.getElementById('lb-caption');
  if (capEl && caption) capEl.innerText = caption + '  |  Left/Right Arrows: Flip Pages  |  Esc or Click Outside: Close';
  const strip = document.getElementById('lb-strip');
  const n = currentNodeId ? nodes.get(currentNodeId) : null;
  if (strip && n && n.meta && n.meta.efta && n.meta.page_count > 1) {
    const efta = n.meta.efta;
    const total = n.meta.page_count;
    let html = '';
    for (let p = 1; p <= total; p++) {
      const cls = p === currentPage ? ' active' : '';
      html += `<div id="lb-thumb-${p}" class="lb-thumb${cls}" onclick="event.stopPropagation(); jumpToPage('${efta}', ${p})"><img src="/api/page_img?efta=${efta}&page=${p}&dpi=85"><div style="font-size:0.72rem;color:#cbd5e1;margin-top:2px">P${p}</div></div>`;
    }
    strip.innerHTML = html;
    setTimeout(() => {
      const activeThumb = document.getElementById('lb-thumb-' + currentPage);
      if (activeThumb) activeThumb.scrollIntoView({ behavior: 'smooth', inline: 'center' });
    }, 30);
  } else if (strip) {
    strip.innerHTML = '';
  }
  lb.style.display = 'flex';
}

async function loadFullDoc(efta) {
  const res = await fetch('/api/full_doc?efta=' + encodeURIComponent(efta));
  nodes.update(await res.json());
  showAllPages = true;
  selectCard(efta, true);
}

let prevHighlightedId = null;
function selectCard(id, preservePage) {
  if (prevHighlightedId && nodes.get(prevHighlightedId)) {
    nodes.update({ id: prevHighlightedId, borderWidth: 2, shadow: { enabled: true, color: 'rgba(0,0,0,0.7)', size: 12 } });
  }
  prevHighlightedId = id;
  nodes.update({ id: id, borderWidth: 5, shadow: { enabled: true, color: '#38bdf8', size: 28 } });
  network.selectNodes([id]);
  const n = nodes.get(id);
  if (!n || !n.meta) return;
  currentNodeId = id;
  if (!preservePage) { currentPage = 1; showAllPages = false; }
  if (!historyStack.includes(id)) { historyStack.unshift(id); historyStack = historyStack.slice(0, 6); }
  const hud = document.getElementById('active-hud');
  if (hud) document.getElementById("hud-text").innerText = `CARDS: ${nodes.length} | ${id.replace("ENT:", "")} (P${currentPage}/${n.meta.page_count || 1})`;
  document.getElementById('breadcrumbs').innerHTML = historyStack.map(h => `<span class="crumb" onclick="focusNode('${h}')">${h.replace('ENT:', '')}</span>`).join('');

  const m = n.meta;
  if (m.type === 'ENTITY' && m.name) { renderEntityHits(m.name); return; }
  if (m.type === 'ENTITY' && m.name) { renderEntityHits(m.name); return; }
  currentMaxPages = m.page_count || 1;
  let html = `<div><span class="badge">${m.type}</span>`;
  if (m.category) html += `<span class="badge">${m.category}</span>`;
  if (m.max_usd && m.max_usd !== 'N/A') html += `<span class="badge" style="color:#fca5a5">${m.max_usd}</span>`;
  html += `</div><div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px"><h3 style="color:#f8fafc">${m.efta || m.name || n.id}</h3>`;
  if (m.efta) {
    html += `<div style="display:flex;gap:5px">`;
    if (!m.is_full || m.page_count > 5) html += `<button class="amber" onclick="loadFullDoc('${m.efta}')">SHOW ALL (${m.page_count}p)</button>`;
    html += `<button class="green" onclick="markReviewed('${m.efta}')">✓ REVIEWED</button></div>`;
  }
  html += `</div>`;

  if (m.efta && m.page_count > 0) {
    html += `<div class="page-strip">`;
    const limit = showAllPages ? m.page_count : Math.min(m.page_count, 5);
    for (let p = 1; p <= limit; p++) {
      html += `<div id="pcard-${p}" class="page-card${p === currentPage ? ' active' : ''}"><img src="/api/page_img?efta=${m.efta}&page=${p}&dpi=110" onclick="jumpToPage('${m.efta}', ${p})"><div style="font-size:0.72rem;color:#94a3b8;margin-top:2px">Page ${p}</div></div>`;
    }
    html += `</div>`;
  }
  if (m.efta) {
    html += `<div style="background:#091326;border:1px solid #0ea5e9;padding:8px;border-radius:6px;margin:4px 0">
      <div style="display:flex;gap:6px;align-items:center">
        <button style="background:#0369a1;color:#fff" onclick="runDocAI('${m.efta}', 'brief')">AI BRIEF</button>
        <button style="background:#6d28d9;border-color:#a855f7;color:#fff" onclick="runVisionAI('${m.efta}')">VISION READ</button><input type="text" id="aiQ" style="flex:1;width:auto" placeholder="Ask about ${m.efta}..." onkeydown="if(event.key==='Enter') runDocAI('${m.efta}', 'ask')">
        <button onclick="runDocAI('${m.efta}', 'ask')">ASK</button>
      </div>
      <div id="ai-output" style="margin-top:6px;font-size:0.86rem;line-height:1.45;color:#e0f2fe;white-space:pre-wrap"></div>
    </div>`;
  }
  if (m.entities && m.entities.length) html += `<div style="font-size:0.82rem;color:#fbbf24"><b>Linked Entities:</b> ${m.entities.join(', ')}</div>`;
  html += `<div class="lines-box">` + (m.lines || []).map(row => {
    const safeTxt = highlightText(row.t || '', activeHighlight);
    return m.efta ? `<div class="line-row"><span class="cite-link" onclick="jumpToPage('${m.efta}', ${row.p}, ${row.l})">[P${row.p}:L${row.l}]</span>${safeTxt}</div>` : `<div class="line-row">${safeTxt}</div>`;
  }).join('') + `</div>`;
  document.getElementById('dossier-content').innerHTML = html;
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') { document.getElementById('lightbox').style.display = 'none'; return; } if (e.key === 'Escape') { document.getElementById('lightbox').style.display = 'none'; return; } if (document.activeElement.tagName === 'INPUT') return;
  const n = currentNodeId ? nodes.get(currentNodeId) : null;
  if (e.key === 'ArrowRight' && n && n.meta && n.meta.efta) { currentPage = Math.min(currentMaxPages, currentPage + 1); jumpToPage(n.meta.efta, currentPage); }
  else if (e.key === 'ArrowLeft' && n && n.meta && n.meta.efta) { currentPage = Math.max(1, currentPage - 1); jumpToPage(n.meta.efta, currentPage); }
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    const allIds = nodes.getIds();
    if (!allIds.length) return;
    const idx = currentNodeId ? allIds.indexOf(currentNodeId) : -1;
    focusNode(allIds[e.key === 'ArrowDown' ? (idx + 1) % allIds.length : (idx - 1 + allIds.length) % allIds.length]);
  }
});

network.on('click', params => { if (params.nodes.length) selectCard(params.nodes.at(0)); });
network.on('doubleClick', async params => { if (!params.nodes.length) return; const res = await fetch('/api/expand?id=' + encodeURIComponent(params.nodes.at(0))); mergeGraph(await res.json()); });
async function loadOllamaModels() {
  try {
    const res = await fetch('/api/ai_models');
    const models = await res.json();
    if (models && models.length) {
      document.getElementById('llmModel').innerHTML = models.map(m => `<option value="${m}">${m}</option>`).join('');
    }
  } catch (e) {}
}

async function runVisionAI(efta) {
  const out = document.getElementById('ai-output');
  const question = document.getElementById('aiQ').value.trim();
  out.innerHTML = `<span style="color:#c084fc">Reading ${efta} Page ${currentPage} visually with qwen2.5vl:7b on RTX 4060...</span>`;
  const res = await fetch('/api/ai_vision', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ efta, page: currentPage, question })
  });
  const data = await res.json();
  out.innerHTML = `<div style="color:#c084fc;font-weight:700;margin-bottom:4px">[VISION TRANSCRIPT // PAGE ${currentPage}]</div>` +
    (data.reply || '').replace(/</g, '&lt;');
}

async function runDocAI(efta, mode) {
  const out = document.getElementById('ai-output');
  const model = document.getElementById('llmModel').value;
  const question = mode === 'ask' ? (document.getElementById('aiQ').value.trim()) : '';
  out.innerHTML = `<span style="color:#38bdf8">? Running ${model} on RTX 4060...</span>`;
  const res = await fetch('/api/ai_ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, mode, efta, question })
  });
  const data = await res.json();
  out.innerHTML = (data.reply || '').replace(/</g, '&lt;').replace(/\[P(\d+):L(\d+)\]/g, `<span class="cite-link" onclick="jumpToPage('${efta}', $1, $2)">[P$1:L$2]</span>`);
}

async function explainCluster() {
  const box = document.getElementById('dossier-content');
  const model = document.getElementById('llmModel').value;
  const summaryLines = [];
  nodes.forEach(n => {
    const m = n.meta || {};
    const sample = (m.lines || []).slice(0, 4).map(x => x.t).join(' ');
    summaryLines.push(`- ${n.id} (${m.type || 'NODE'}): ${sample}`);
  });
  box.innerHTML = `<div style="color:#38bdf8">? Synthesizing ${nodes.length} pinned cards with <b>${model}</b>...</div>`;
  const res = await fetch('/api/ai_ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ model, mode: 'cluster', cluster_context: summaryLines.join('\n') })
  });
  const data = await res.json();
  box.innerHTML = `<div><span class="badge">AI CLUSTER SYNTHESIS</span><span class="badge">${model}</span></div><pre style="margin-top:8px">${(data.reply || '').replace(/</g, '&lt;')}</pre>`;
}

refreshSavedList();
loadMission('angara');
</script>
</body>
</html>
"""

def get_entity_hits(name):
    conn = get_db()
    line_col = get_line_col(conn)
    rows = conn.execute("""
        SELECT e.efta, SUM(e.mentions) as m, mcat.doc_type
        FROM entities_timeline e
        LEFT JOIN master_catalog mcat ON e.efta = mcat.efta
        WHERE e.name = ?
        GROUP BY e.efta
        ORDER BY m DESC
        LIMIT 50
    """, (name,)).fetchall()
    hits = []
    for r in rows:
        efta = r["efta"]
        snips = conn.execute(f"SELECT page_num, line_num, {line_col} as txt FROM line_index WHERE efta = ? AND {line_col} LIKE ? LIMIT 3", (efta, f"%{name}%")).fetchall()
        if not snips:
            snips = conn.execute(f"SELECT page_num, line_num, {line_col} as txt FROM line_index WHERE efta = ? LIMIT 2", (efta,)).fetchall()
        hits.append({
            "efta": efta,
            "mentions": r["m"],
            "doc_type": r["doc_type"] or "RECORD",
            "snippets": [{"p": s["page_num"], "l": s["line_num"], "t": s["txt"]} for s in snips]
        })
    conn.close()
    return {"name": name, "count": len(hits), "hits": hits}

def get_topic_radar():
    conn = get_db()
    reviewed = get_reviewed_set()
    cats = []
    rows = conn.execute("""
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
        cats.append({"cat": dt, "total": r["total"], "reviewed": rev_cnt})

    rec_eftas = [x["efta"] for x in conn.execute("SELECT efta FROM ocr_verified_recoveries WHERE char_count > 40").fetchall()]
    cats.insert(0, {"cat": "SPECIAL:300DPI_RECOVERED", "total": len(rec_eftas), "reviewed": sum(1 for e in rec_eftas if e in reviewed)})
    aud_eftas = ["EFTA00015920", "EFTA00021326", "EFTA00028983", "EFTA00014716", "EFTA00003212"]
    cats.insert(1, {"cat": "SPECIAL:5_AUDIO_TRANSCRIPTS", "total": len(aud_eftas), "reviewed": sum(1 for e in aud_eftas if e in reviewed)})
    conn.close()
    return cats

def load_radar_batch(cat, limit=8):
    conn = get_db()
    reviewed = get_reviewed_set()
    if cat == "SPECIAL:300DPI_RECOVERED":
        all_e = [x["efta"] for x in conn.execute("SELECT efta FROM ocr_verified_recoveries WHERE char_count > 40 ORDER BY char_count DESC").fetchall()]
    elif cat == "SPECIAL:5_AUDIO_TRANSCRIPTS":
        all_e = ["EFTA00015920", "EFTA00021326", "EFTA00028983", "EFTA00014716", "EFTA00003212"]
    else:
        all_e = [x["efta"] for x in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = ? ORDER BY char_len DESC", (cat,)).fetchall()]

    unreviewed = [e for e in all_e if e not in reviewed][:limit]
    nodes, edges, seen = [], [], set()
    for e in unreviewed:
        nodes.append(build_node_for_efta(conn, e))
        seen.add(e)
        ents = conn.execute("SELECT name, SUM(mentions) as m FROM entities_timeline WHERE efta = ? AND length(name) > 3 GROUP BY name ORDER BY m DESC LIMIT 3", (e,)).fetchall()
        for r in ents:
            eid = f"ENT:{r['name']}"
            if eid not in seen:
                nodes.append({"id": eid, "label": r["name"], "group": "entity", "meta": {"type": "ENTITY", "name": r["name"], "lines": [{"p": 1, "l": 1, "t": f"Linked entity: {r['name']}"}]}})
                seen.add(eid)
            edges.append({"id": f"{e}->{eid}", "from": e, "to": eid, "color": "#f59e0b"})
    conn.close()
    return {"nodes": nodes, "edges": edges}


OLLAMA_URL = "http://localhost:11434"

def get_ollama_models():
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/tags")
        with urllib.request.urlopen(req, timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []

def ask_ollama(model, system_prompt, user_prompt):
    payload = json.dumps({
        "model": model or "qwen2.5:7b",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "stream": False,
        "options": {"temperature": 0.1}
    }).encode("utf-8")
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {"ok": True, "reply": data.get("message", {}).get("content", "")}
    except Exception as e:
        return {"ok": False, "reply": f"Ollama error ({e}). Make sure Ollama is running on Windows."}

def get_full_doc_context(efta, max_chars=14000):
    conn = get_db()
    line_col = get_line_col(conn)
    lines = conn.execute(f"SELECT page_num, line_num, {line_col} as txt FROM line_index WHERE efta = ? ORDER BY page_num, line_num", (efta,)).fetchall()
    conn.close()
    out = [f"[P{r['page_num']}:L{r['line_num']}] {r['txt']}" for r in lines]
    return chr(10).join(out)[:max_chars]

import base64

def ask_ollama_vision(efta, page_num, question):
    png_bytes = render_pdf_page_png(efta, page_num=page_num, dpi=180)
    if not png_bytes:
        return {"ok": False, "reply": f"Could not render page {page_num} of {efta}."}
    b64_img = base64.b64encode(png_bytes).decode("ascii")
    prompt = question.strip() if question and question.strip() else (
        "Transcribe all handwritten or printed text visible on this page accurately line by line. "
        "If it is a photograph or mixed page, transcribe any visible text and objectively describe the visual contents."
    )
    payload = json.dumps({
        "model": "qwen2.5vl:7b",
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [b64_img]
            }
        ],
        "stream": False,
        "options": {"temperature": 0.1}
    }).encode("utf-8")
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {"ok": True, "reply": data.get("message", {}).get("content", "")}
    except Exception as e:
        return {"ok": False, "reply": f"Vision model error ({e})."}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        if parsed.path == "/static/vis-network.min.js":
            js_data = (ROOT / "static" / "vis-network.min.js").read_bytes()
            self.send_response(200); self.send_header("Content-Type", "application/javascript"); self.end_headers()
            self.wfile.write(js_data)
        elif parsed.path == "/":
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write(HTML_PAGE.replace("/static/vis-network.min.js", cdn_url).encode("utf-8"))
        elif parsed.path == "/api/preset": self._json(load_preset(next(iter(qs.get("name", ["angara"])), "angara")))
        elif parsed.path == "/api/expand": self._json(expand_node(next(iter(qs.get("id", [""])), "")))
        elif parsed.path == "/api/search": self._json(search_archive(next(iter(qs.get("q", [""])), "")))
        elif parsed.path == "/api/names": self._json(get_top_names(80))
        elif parsed.path == "/api/radar": self._json(get_topic_radar())
        elif parsed.path == "/api/ai_models": self._json(get_ollama_models())
        elif parsed.path == "/api/radar_batch": self._json(load_radar_batch(next(iter(qs.get("cat", [""])), "")))
        elif parsed.path == "/api/review": self._json({"reviewed": mark_efta_reviewed(next(iter(qs.get("efta", [""])), ""))})
        elif parsed.path == "/api/card_thumb":
            png = render_stacked_card_png(next(iter(qs.get("efta", [""])), ""), int(next(iter(qs.get("pages", ["1"])), "1")))
            if png:
                try:
                    self.send_response(200); self.send_header("Content-Type", "image/png"); self.end_headers(); self.wfile.write(png)
                except BrokenPipeError: pass
            else:
                self.send_response(404); self.end_headers()
        elif parsed.path == "/api/entity_hits": self._json(get_entity_hits(next(iter(qs.get("name", [""])), "")))
        elif parsed.path == "/api/full_doc":
            conn = get_db(); node = build_node_for_efta(conn, next(iter(qs.get("efta", [""])), ""), full=True); conn.close(); self._json(node)
        elif parsed.path == "/api/boards": self._json(sorted([p.stem for p in BOARDS_DIR.glob("*.json")]))
        elif parsed.path == "/api/load":
            bpath = BOARDS_DIR / f"{re.sub(r'[^a-zA-Z0-9_-]', '_', next(iter(qs.get('name', [''])), ''))}.json"
            self._json(json.loads(bpath.read_text()) if bpath.exists() else {"nodes": [], "edges": []})
        elif parsed.path == "/api/page_img":
            png = render_pdf_page_png(next(iter(qs.get("efta", [""])), ""), int(next(iter(qs.get("page", ["1"])), "1")), int(next(iter(qs.get("dpi", ["140"])), "140")))
            if png:
                try:
                    self.send_response(200); self.send_header("Content-Type", "image/png"); self.end_headers(); self.wfile.write(png)
                except BrokenPipeError:
                    pass
            else: self.send_response(404); self.end_headers()
        else: self.send_response(404); self.end_headers()

    def do_POST(self):
        if self.path == "/api/ai_vision":
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            efta = payload.get("efta", "")
            page_num = int(payload.get("page", 1))
            question = payload.get("question", "")
            self._json(ask_ollama_vision(efta, page_num, question))
            return
        if self.path == "/api/ai_ask":
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            model = payload.get("model", "qwen2.5:7b")
            mode = payload.get("mode", "brief")
            efta = payload.get("efta", "")
            question = payload.get("question", "")
            cluster_summary = payload.get("cluster_context", "")
            sys_prompt = (
                "You are a forensic document analyst. Answer strictly and exclusively using the provided primary document text and citations. "
                "Always cite exact [Page:Line] references like [P1:L14]. Never invent facts outside the text."
            )
            if mode == "cluster":
                user_prompt = f"Analyze how the following pinned evidence cards and entities connect:\n\n{cluster_summary}\n\nQuestion: {question or 'Provide a concise tactical synthesis of how these nodes connect, highlighting key people, organizations, dates, and dollar figures.'}"
            else:
                doc_txt = get_full_doc_context(efta)
                q_text = question if question else "Provide a 4-5 bullet executive briefing of this document: who is involved, key dates, dollar amounts, and core facts with [P:L] citations."
                user_prompt = f"Document {efta}:\n{doc_txt}\n\nTask: {q_text}"
            self._json(ask_ollama(model, sys_prompt, user_prompt))
            return
        if self.path == "/api/save":
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            (BOARDS_DIR / f"{re.sub(r'[^a-zA-Z0-9_-]', '_', payload.get('name', 'board'))}.json").write_text(json.dumps(payload, indent=2))
            self._json({"ok": True})

    def _json(self, obj):
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(json.dumps(obj).encode("utf-8"))

    def log_message(self, format, *args): pass

if __name__ == "__main__":
    print(f"⚡ LEVERAGE Ops Board v3 running at http://localhost:8515 ({len(PDF_LOOKUP):,} PDFs linked)")
    ThreadingHTTPServer(("0.0.0.0", 8515), Handler).serve_forever()
