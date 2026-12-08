import base64, io, json, re, sqlite3, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parent
PORTABLE_DIR = ROOT
DB_PATH = PORTABLE_DIR / "data" / "master_evidence.db"
ARCHIVE_DIR = PORTABLE_DIR / "archive"
CACHE_DB = ROOT / "reader_stories.db"
OLLAMA_URL = "http://localhost:11434"

PDF_LOOKUP = {p.stem.upper(): p for p in ARCHIVE_DIR.rglob("*.pdf")} if ARCHIVE_DIR.exists() else {}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_cache():
    conn = sqlite3.connect(CACHE_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE IF NOT EXISTS stories (key TEXT PRIMARY KEY, title TEXT, body TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    conn.commit()
    return conn

def ask_ollama(system_prompt, user_prompt, model="qwen3:8b"):
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        "stream": False,
        "options": {"temperature": 0.15}
    }).encode("utf-8")
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("message", {}).get("content", "").strip()
    except Exception as e:
        return f"[Ollama offline or busy: {e}. Make sure Ollama is running on Windows.]"

def render_page_png(efta, page_num=1, dpi=160):
    pdf_path = PDF_LOOKUP.get(efta.upper())
    if not pdf_path or not pdf_path.exists():
        return None
    doc = fitz.open(pdf_path)
    idx = max(0, min(page_num - 1, len(doc) - 1))
    return doc[idx].get_pixmap(dpi=dpi).tobytes("png")

def get_overview_stats():
    conn = get_db()
    cache = get_cache()
    stats = {
        "total_docs": conn.execute("SELECT COUNT(DISTINCT efta) FROM master_catalog").fetchone()[0],
        "total_lines": conn.execute("SELECT COUNT(*) FROM line_index").fetchone()[0],
        "total_emails": conn.execute("SELECT COUNT(*) FROM email_graph").fetchone()[0],
        "total_money": conn.execute("SELECT COUNT(*) FROM money_traces").fetchone()[0],
        "total_faces": conn.execute("SELECT COUNT(*) FROM face_crossref").fetchone()[0],
        "recovered_docs": conn.execute("SELECT COUNT(*) FROM ocr_verified_recoveries WHERE char_count > 40").fetchone()[0],
        "cached_stories": cache.execute("SELECT COUNT(*) FROM stories").fetchone()[0],
    }
    conn.close(); cache.close()
    return stats

CHAPTERS = [
    {"id": "ch_exec", "num": "01", "title": "Executive Big Picture: What Is Inside This Archive?", "subtitle": "High-level breakdown of the 14,721 documents, emails, financial ledgers, media files, and DOJ diffs.", "eftas": ["EFTA00022364", "EFTA00018778", "EFTA00036006", "EFTA00017023", "EFTA00015920"]},
    {"id": "ch_money", "num": "02", "title": "Follow the Money: UBS, Angara & High-Dollar Transfers", "subtitle": "Key wire transfers, trust accounts, and financial records traced across the corpus.", "eftas": ["EFTA00022364", "EFTA00026525", "EFTA00022399", "EFTA00022423", "EFTA00027019", "EFTA00016036"]},
    {"id": "ch_aviation", "num": "03", "title": "Aviation, Aircraft & Travel Records", "subtitle": "Flight logs, tail numbers, passenger manifests, and travel correspondence.", "eftas": ["EFTA00018778", "EFTA00022855", "EFTA00020584", "EFTA00020592", "EFTA00029206", "EFTA00021666"]},
    {"id": "ch_diffs", "num": "04", "title": "DOJ Original vs. Replacement Release (41 Removed / 40 Modified)", "subtitle": "What changed between DataSet 8 Original and DataSet 8 Replacement.", "eftas": ["EFTA00019436", "EFTA00019439", "EFTA00019443", "EFTA00019447", "EFTA00019453"]},
    {"id": "ch_recovered", "num": "05", "title": "Hidden & Rotated Scans Recovered at 300 DPI (772 Docs)", "subtitle": "Sideways scans, cursive journal pages, and FBI evidence labels missed by standard OCR.", "eftas": ["EFTA00017023", "EFTA00032996", "EFTA00002644", "EFTA00002654", "EFTA00008423", "EFTA00007546"]},
    {"id": "ch_audio", "num": "06", "title": "The 5 Spoken Audio & Video Transcripts", "subtitle": "Summaries of the 5 media files containing spoken audio out of 847 clips.", "eftas": ["EFTA00015920", "EFTA00021326", "EFTA00028983", "EFTA00014716", "EFTA00003212"]}
]

def get_chapter_data(ch_id, regenerate=False):
    ch = next((c for c in CHAPTERS if c["id"] == ch_id), CHAPTERS[0])
    cache = get_cache()
    row = cache.execute("SELECT body, updated_at FROM stories WHERE key = ?", (ch_id,)).fetchone()
    if row and not regenerate:
        cache.close()
        return {"chapter": ch, "story": row["body"], "cached": True, "updated_at": row["updated_at"]}

    conn = get_db()
    snippets = []
    for e in ch["eftas"]:
        lines = conn.execute("SELECT page_num, line_num, text FROM line_index WHERE efta MATCH ? ORDER BY page_num, line_num LIMIT 35", (e,)).fetchall()
        if lines:
            joined = "\n".join([f"[{e} | P{r['page_num']}:L{r['line_num']}] {r['text']}" for r in lines])
            snippets.append(joined)
    conn.close()

    sys_prompt = (
        "You are writing a crystal-clear, plain-English briefing chapter for a human reader trying to understand a complex document archive. "
        "Organize the response with clear headings: 'THE BIG PICTURE', 'KEY PEOPLE & ROLES', 'DATES & DOLLAR AMOUNTS', and 'WHY THIS MATTERS'. "
        "Use simple, everyday words. Cite specific documents like [EFTA00022364 | P1:L5]. Strictly stick to facts present in the excerpts."
    )
    user_prompt = f"Chapter Topic: {ch['title']} — {ch['subtitle']}\n\nPrimary Document Excerpts:\n" + "\n\n".join(snippets)[:16000]
    story = ask_ollama(sys_prompt, user_prompt)
    cache.execute("INSERT OR REPLACE INTO stories (key, title, body) VALUES (?, ?, ?)", (ch_id, ch["title"], story))
    cache.commit()
    cache.close()
    return {"chapter": ch, "story": story, "cached": False, "updated_at": "Just now"}

def get_people_list(q=""):
    conn = get_db()
    cache = get_cache()
    cached_keys = {r["key"] for r in cache.execute("SELECT key FROM stories WHERE key LIKE 'PERSON:%'").fetchall()}
    like = f"%{q.strip()}%"
    rows = conn.execute("""
        SELECT name, entity_type, COUNT(DISTINCT efta) as docs, SUM(mentions) as mentions,
               GROUP_CONCAT(DISTINCT dates) as all_dates
        FROM entities_timeline
        WHERE entity_type IN ('PERSON', 'ORG') AND length(name) > 3
          AND name NOT IN ('United States', 'New York', 'Southern District', 'Court', 'Document', 'Page', 'Exhibit', 'Case', 'Subject', 'Date', 'From', 'To', 'Samsung Galaxy', 'Verizon', 'iPhone', 'iPad', 'Sent', 'Attachments', 'Original Message', 'Please', 'Thank')
          AND name LIKE ?
        GROUP BY name
        ORDER BY docs DESC, mentions DESC
        LIMIT 80
    """, (like,)).fetchall()
    out = []
    for r in rows:
        years = sorted(set(re.findall(r"\b(?:19|20)\d{2}\b", str(r["all_dates"] or ""))))
        span = f"{years[0]}-{years[-1]}" if len(years) > 1 else (years[0] if years else "Undated")
        out.append({
            "name": r["name"],
            "type": r["entity_type"],
            "docs": r["docs"],
            "mentions": r["mentions"],
            "span": span,
            "has_bio": f"PERSON:{r['name']}" in cached_keys
        })
    conn.close(); cache.close()
    return out

def get_person_dossier(name, regenerate=False):
    key = f"PERSON:{name}"
    cache = get_cache()
    conn = get_db()
    docs = conn.execute("""
        SELECT e.efta, SUM(e.mentions) as m, mcat.doc_type
        FROM entities_timeline e
        LEFT JOIN master_catalog mcat ON e.efta = mcat.efta
        WHERE e.name = ?
        GROUP BY e.efta ORDER BY m DESC LIMIT 15
    """, (name,)).fetchall()

    doc_cards = []
    context_chunks = []
    for d in docs:
        efta = d["efta"]
        snips = conn.execute("SELECT page_num, line_num, text FROM line_index WHERE efta MATCH ? AND text LIKE ? LIMIT 3", (efta, f"%{name}%")).fetchall()
        if not snips:
            snips = conn.execute("SELECT page_num, line_num, text FROM line_index WHERE efta MATCH ? LIMIT 2", (efta,)).fetchall()
        snip_texts = [f"[P{s['page_num']}:L{s['line_num']}] {s['text']}" for s in snips]
        doc_cards.append({"efta": efta, "mentions": d["m"], "doc_type": d["doc_type"] or "RECORD", "snippets": snip_texts})
        context_chunks.append(f"Document {efta} ({d['doc_type']}):\n" + "\n".join(snip_texts))

    emails = conn.execute("SELECT date, \"from\" as sender, \"to\" as recip, subject, efta FROM email_graph WHERE \"from\" LIKE ? OR \"to\" LIKE ? OR subject LIKE ? LIMIT 10", (f"%{name}%", f"%{name}%", f"%{name}%")).fetchall()
    email_list = [dict(r) for r in emails]

    row = cache.execute("SELECT body FROM stories WHERE key = ?", (key,)).fetchone()
    if row and not regenerate:
        bio = row["body"]
    else:
        sys_prompt = (
            "Write a clear, plain-English dossier summary for a human reader about this person or organization based strictly on the provided archive excerpts. "
            "Include: 1) Who they are / their role in these records, 2) Key events, emails, or financial transactions they appear in, and 3) Key associates mentioned alongside them. "
            "Cite exact [EFTA | P:L] references. Keep sentences short and clear."
        )
        user_prompt = f"Subject: {name}\n\nExcerpts:\n" + "\n\n".join(context_chunks)[:14000]
        bio = ask_ollama(sys_prompt, user_prompt)
        cache.execute("INSERT OR REPLACE INTO stories (key, title, body) VALUES (?, ?, ?)", (key, name, bio))
        cache.commit()

    conn.close(); cache.close()
    return {"name": name, "bio": bio, "docs": doc_cards, "emails": email_list}

MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06",
    "jul": "07", "uly": "07", "aug": "08", "ug": "08", "sep": "09", "p1": "09",
    "oct": "10", "nov": "11", "dec": "12", "decem": "12"
}

def normalize_ocr_date(raw):
    s = (raw or "").strip()
    if not s:
        return ("0000-00-00", "Undated / Redacted")
    # ISO YYYY-MM-DD or YYYY/MM/DD
    m = re.search(r"\b((?:19|20)\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", s)
    if m:
        iso = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        return (iso, iso)
    # Month name (including clipped OCR like 'uly', 'ug', 'Decem er') + Day + Year
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|uly|aug|ug|sep|oct|nov|dec|decem)[a-z\s]{0,6}\s+(\d{1,2})[,\s]+((?:19|20)\d{2})\b", s, re.I)
    if m:
        mon = MONTH_MAP.get(m.group(1).lower(), "01")
        iso = f"{m.group(3)}-{mon}-{int(m.group(2)):02d}"
        return (iso, iso)
    # Month name + Day (no year visible on clipped scan)
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|uly|aug|ug|sep|oct|nov|dec|decem)[a-z\s]{0,6}\s+(\d{1,2})\b", s, re.I)
    if m:
        mon_names = {"01":"Jan","02":"Feb","03":"Mar","04":"Apr","05":"May","06":"Jun","07":"Jul","08":"Aug","09":"Sep","10":"Oct","11":"Nov","12":"Dec"}
        mon = MONTH_MAP.get(m.group(1).lower(), "01")
        return (f"0000-{mon}-{int(m.group(2)):02d}", f"{mon_names[mon]} {int(m.group(2)):02d} (Year Clipped)")
    # Standalone 4-digit year
    m = re.search(r"\b((?:19|20)\d{2})\b", s)
    if m:
        return (f"{m.group(1)}-00-00", f"{m.group(1)}")
    return ("0000-00-00", "Undated / Redacted")

def get_emails(q=""):
    conn = get_db()
    like = f"%{q.strip()}%"
    rows = conn.execute("""
        SELECT efta, date, "from" as sender, "to" as recip, subject, addresses
        FROM email_graph
        WHERE length(trim(subject)) > 2
          AND (subject LIKE ? OR "from" LIKE ? OR "to" LIKE ? OR addresses LIKE ?)
        LIMIT 300
    """, (like, like, like, like)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        if not (d["sender"] or "").strip() and not (d["recip"] or "").strip():
            addrs = (d.get("addresses") or "").strip()
            if addrs:
                parts = [a.strip() for a in re.split(r"[;,]", addrs) if a.strip()]
                d["sender"] = parts[0] if parts else ""
                d["recip"] = ", ".join(parts[1:3]) if len(parts) > 1 else ""
            else:
                hdrs = conn.execute("SELECT text FROM line_index WHERE efta MATCH ? AND (text LIKE 'From:%' OR text LIKE 'To:%') LIMIT 4", (d["efta"],)).fetchall()
                for h in hdrs:
                    t = h["text"].strip()
                    if t.lower().startswith("from:") and not d["sender"]:
                        d["sender"] = t[5:].strip()[:45]
                    elif t.lower().startswith("to:") and not d["recip"]:
                        d["recip"] = t[3:].strip()[:45]
        for k in ("sender", "recip"):
            val = re.sub(r"^[\s'\".,;:()\[\]*<>-]+|[\s'\".,;:()\[\]*<>-]+$", "", (d.get(k) or ""))
            d[k] = val if len(val) > 2 else "[Redacted]"
        sort_key, disp_date = normalize_ocr_date(d["date"])
        d["_sort"] = sort_key
        d["date"] = disp_date
        out.append(d)
    conn.close()
    out.sort(key=lambda x: x["_sort"], reverse=True)
    return out[:100]
def format_clean_usd(amt, raw_str):
    # Filter out 9+ digit unformatted bank reference numbers without commas or decimals
    digits_only = re.sub(r"[^\d]", "", raw_str or "")
    if "," not in (raw_str or "") and "." not in (raw_str or "") and len(digits_only) >= 9:
        return None
    # Fix missing comma before cents if OCR dropped the decimal (e.g., $7,381,07671 -> $7,381,076.71)
    m = re.match(r"^\$?([\d,]+),(\d{5})$", (raw_str or "").strip())
    if m:
        whole, tail = m.group(1), m.group(2)
        val = float(whole.replace(",", "") + tail[:3] + "." + tail[3:])
        return (val, f"${val:,.2f}")
    return (float(amt), f"${float(amt):,.2f}" if float(amt) % 1 else f"${int(amt):,}")

def get_money_ledger(q=""):
    conn = get_db()
    like = f"%{q.strip()}%"
    rows = conn.execute("""
        SELECT efta, amount, amount_str, nearest_date, context
        FROM money_traces
        WHERE amount >= 1000 AND (context LIKE ? OR amount_str LIKE ? OR efta LIKE ?)
        ORDER BY amount DESC
        LIMIT 250
    """, (like, like, like)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        parsed = format_clean_usd(d["amount"], d["amount_str"])
        if not parsed:
            continue
        d["amount"], d["amount_str"] = parsed
        raw_dt = (d["nearest_date"] or "").strip()
        if not raw_dt:
            m_ctx = re.search(r"\b(?:19|20)\d{2}[-/]\d{1,2}[-/]\d{1,2}|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(?:\d{1,2},?\s+)?(?:19|20)\d{2}", d["context"] or "", re.I)
            raw_dt = m_ctx.group(0) if m_ctx else ""
        _, disp_dt = normalize_ocr_date(raw_dt)
        d["nearest_date"] = "-" if disp_dt == "Undated / Redacted" else disp_dt
        out.append(d)
    conn.close()
    out.sort(key=lambda x: x["amount"], reverse=True)
    return out[:100]

def get_timeline_events(year=""):
    conn = get_db()
    where = "WHERE dates LIKE ?" if year else "WHERE dates IS NOT NULL AND dates != ''"
    params = (f"%{year}%",) if year else ()
    rows = conn.execute(f"""
        SELECT e.efta, e.dates, GROUP_CONCAT(DISTINCT e.name) as people, mcat.doc_type
        FROM entities_timeline e
        LEFT JOIN master_catalog mcat ON e.efta = mcat.efta
        {where}
        GROUP BY e.efta
        LIMIT 250
    """, params).fetchall()
    out = []
    for r in rows:
        sort_key, disp_dt = normalize_ocr_date(str(r["dates"] or ""))
        if sort_key == "0000-00-00":
            continue
        snip = conn.execute("SELECT text FROM line_index WHERE efta MATCH ? LIMIT 2", (r["efta"],)).fetchall()
        preview = " ".join([s["text"].strip() for s in snip])[:180]
        out.append({
            "_sort": sort_key,
            "efta": r["efta"],
            "dates": disp_dt,
            "people": str(r["people"] or "")[:100],
            "doc_type": r["doc_type"] or "RECORD",
            "preview": preview
        })
    conn.close()
    out.sort(key=lambda x: x["_sort"])
    return out[:120]
def get_doc_reader(efta):
    conn = get_db()
    lines = conn.execute("SELECT page_num, line_num, text FROM line_index WHERE efta MATCH ? ORDER BY page_num, line_num", (efta,)).fetchall()
    pdf_path = PDF_LOOKUP.get(efta.upper())
    page_count = len(fitz.open(pdf_path)) if pdf_path and pdf_path.exists() else 0
    conn.close()
    return {"efta": efta, "page_count": page_count, "lines": [dict(r) for r in lines]}

HTML_UI = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>ARCHIVE READER // Human-Readable Case Intelligence</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: #0f172a; color: #f1f5f9; font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; display: flex; height: 100vh; overflow: hidden; }
  nav { width: 260px; background: #090e1a; border-right: 1px solid #1e293b; padding: 20px 14px; display: flex; flex-direction: column; gap: 8px; flex-shrink: 0; }
  .logo { font-size: 1.15rem; font-weight: 800; letter-spacing: 1px; color: #38bdf8; margin-bottom: 4px; }
  .sublogo { font-size: 0.78rem; color: #94a3b8; margin-bottom: 16px; line-height: 1.4; }
  .nav-btn { background: transparent; border: 1px solid transparent; color: #cbd5e1; text-align: left; padding: 11px 14px; border-radius: 8px; font-size: 0.95rem; font-weight: 600; cursor: pointer; transition: all 0.15s; }
  .nav-btn:hover { background: #1e293b; color: #fff; }
  .nav-btn.active { background: #0284c7; color: #fff; box-shadow: 0 4px 14px rgba(2,132,199,0.4); }
  .stat-box { margin-top: auto; background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 12px; font-size: 0.8rem; color: #94a3b8; line-height: 1.7; }
  main { flex: 1; overflow-y: auto; padding: 28px 40px; }
  .container { max-width: 1060px; margin: 0 auto; }
  h1 { font-size: 1.85rem; font-weight: 800; color: #f8fafc; margin-bottom: 6px; }
  .lead { font-size: 1.02rem; color: #94a3b8; margin-bottom: 24px; line-height: 1.5; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 20px; margin-bottom: 16px; }
  .card-title { font-size: 1.15rem; font-weight: 700; color: #38bdf8; margin-bottom: 4px; }
  .card-sub { font-size: 0.88rem; color: #94a3b8; margin-bottom: 12px; }
  .story-prose { font-size: 1.02rem; line-height: 1.75; color: #e2e8f0; white-space: pre-wrap; }
  .btn { background: #0284c7; border: none; color: #fff; padding: 8px 14px; border-radius: 6px; font-size: 0.88rem; font-weight: 600; cursor: pointer; }
  .btn:hover { background: #0369a1; }
  .btn.secondary { background: #334155; color: #e2e8f0; }
  .btn.secondary:hover { background: #475569; }
  .search-bar { width: 100%; background: #090e1a; border: 1px solid #334155; color: #fff; padding: 11px 14px; border-radius: 8px; font-size: 0.98rem; margin-bottom: 18px; }
  .grid-2 { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 14px; }
  .pill { display: inline-block; background: #0f172a; border: 1px solid #334155; color: #fbbf24; padding: 2px 8px; border-radius: 99px; font-size: 0.76rem; font-weight: 700; margin-right: 6px; }
  .efta-link { color: #38bdf8; font-weight: 700; cursor: pointer; text-decoration: underline; }
  table { width: 100%; border-collapse: collapse; font-size: 0.92rem; }
  th, td { text-align: left; padding: 11px 12px; border-bottom: 1px solid #334155; vertical-align: top; }
  th { color: #38bdf8; font-weight: 700; background: #090e1a; position: sticky; top: 0; }
  #modal { display: none; position: fixed; inset: 0; background: rgba(2,6,23,0.92); z-index: 100; padding: 30px; overflow-y: auto; }
  .modal-inner { max-width: 1100px; margin: 0 auto; background: #0f172a; border: 1px solid #38bdf8; border-radius: 12px; padding: 24px; }
  .line-item { padding: 3px 6px; border-radius: 4px; }
  .line-hl { background: rgba(245, 158, 11, 0.28); border-left: 4px solid #f59e0b; color: #fef3c7; font-weight: 600; }
  .scan-thumb { height: 220px; border: 2px solid #334155; border-radius: 6px; cursor: zoom-in; transition: transform 0.15s, border-color 0.15s; }
  .scan-thumb:hover { border-color: #38bdf8; transform: scale(1.02); }
  .scan-thumb.active-pg { border-color: #f59e0b; box-shadow: 0 0 14px rgba(245, 158, 11, 0.65); }
  #zoom-box { display: none; position: fixed; inset: 0; background: rgba(2, 6, 23, 0.96); z-index: 200; align-items: center; justify-content: center; flex-direction: column; padding: 20px; }
  #zoom-box img { max-width: 94vw; max-height: 86vh; border: 2px solid #38bdf8; border-radius: 6px; box-shadow: 0 0 30px rgba(56, 189, 248, 0.35); }
</style>
</head>
<body>
<nav>
  <div class="logo">ARCHIVE READER</div>
  <div class="sublogo">Plain-English Case Chapters, Dossiers & Timelines</div>
  <button class="nav-btn active" onclick="switchTab('chapters', this)">1. Case Chapters</button>
  <button class="nav-btn" onclick="switchTab('people', this)">2. Who's Who Dossiers</button>
  <button class="nav-btn" onclick="switchTab('emails', this)">3. Email Threads</button>
  <button class="nav-btn" onclick="switchTab('money', this)">4. Follow the Money</button>
  <button class="nav-btn" onclick="switchTab('timeline', this)">5. Master Timeline</button>
  <div class="stat-box" id="stats-box">Loading archive stats...</div>
</nav>
<main><div class="container" id="view"></div></main>
<div id="modal" onclick="if(event.target.id==='modal') this.style.display='none'">
  <div class="modal-inner" id="modal-body"></div>
</div>
<div id="zoom-box" onclick="if(event.target.id==='zoom-box') this.style.display='none'">
  <img id="zoom-img" src="">
  <div id="zoom-cap" style="color:#e2e8f0;margin-top:10px;font-size:0.95rem;font-weight:600"></div>
</div>
<script>
let activeDocEfta = '';
let activeDocPage = 1;
let activeDocMaxPages = 1;

function linkifyEftas(txt, currentEfta) {
  let s = (txt || '').replace(/</g, '&lt;').replace(/^###\s*(.+)$/gm, '<div style="color:#fbbf24;font-weight:800;font-size:1.05rem;margin-top:10px">$1</div>').replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  s = s.replace(/\[(EFTA\d{8})\s*\|\s*P(\d+):L(\d+)\]/g, '<span class="efta-link" onclick="openDoc(\'$1\', $2, $3)">[$1 | P$2:L$3]</span>');
  if (currentEfta) {
    s = s.replace(/\[P(\d+):L(\d+)\]/g, '<span class="efta-link" onclick="openDoc(\'' + currentEfta + '\', $1, $2)">[P$1:L$2]</span>');
  }
  s = s.replace(/\b(EFTA\d{8})\b/g, function(m, id, offset, str) {
    if (str.slice(Math.max(0, offset - 14), offset).indexOf('openDoc') !== -1) return m;
    return '<span class="efta-link" onclick="openDoc(\'' + id + '\')">' + id + '</span>';
  });
  return s;
}
function switchTab(tab, btn) {
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  if (tab === 'chapters') renderChapters();
  else if (tab === 'people') renderPeople();
  else if (tab === 'emails') renderEmails();
  else if (tab === 'money') renderMoney();
  else if (tab === 'timeline') renderTimeline();
}

async function loadStats() {
  const s = await (await fetch('/api/stats')).json();
  document.getElementById('stats-box').innerHTML = `
    <b>VERIFIED ARCHIVE</b><br>
    PDFs Indexed: <b>${s.total_docs.toLocaleString()}</b><br>
    Text Lines: <b>${s.total_lines.toLocaleString()}</b><br>
    Emails Parsed: <b>${s.total_emails.toLocaleString()}</b><br>
    Money Traces: <b>${s.total_money.toLocaleString()}</b><br>
    300DPI Recovered: <b>${s.recovered_docs.toLocaleString()}</b>
  `;
}

async function renderChapters() {
  const list = await (await fetch('/api/chapters')).json();
  const v = document.getElementById('view');
  v.innerHTML = `<h1>Plain-English Case Chapters</h1>
    <div class="lead">Instead of sifting through 14,721 raw filings, read distilled narrative chapters generated directly from your primary records on your RTX 4060.</div>
    ${list.map(c => `
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px">
          <div>
            <span class="pill">CHAPTER ${c.num}</span>
            <div class="card-title" style="margin-top:6px">${c.title}</div>
            <div class="card-sub">${c.subtitle}</div>
          </div>
          <div style="display:flex;gap:8px;flex-shrink:0">
            <button class="btn" onclick="loadChapter('${c.id}', false)">Read Chapter</button>
            <button class="btn secondary" onclick="loadChapter('${c.id}', true)">Regenerate</button>
          </div>
        </div>
        <div id="body-${c.id}" class="story-prose" style="margin-top:12px;display:none;border-top:1px solid #334155;padding-top:14px"></div>
      </div>
    `).join('')}`;
  loadChapter('ch_exec', false);
}

async function loadChapter(id, regen) {
  const box = document.getElementById('body-' + id);
  box.style.display = 'block';
  box.innerHTML = '<span style="color:#38bdf8">Distilling primary documents with qwen2.5:7b on your RTX 4060...</span>';
  const data = await (await fetch(`/api/chapter?id=${id}&regen=${regen ? 1 : 0}`)).json();
  box.innerHTML = linkifyEftas(data.story);
}

async function renderPeople(q = '') {
  const v = document.getElementById('view');
  if (!document.getElementById('pq')) {
    v.innerHTML = `<h1>Who's Who Dossiers</h1>
      <div class="lead">Click any person or organization to read a plain-English profile of their role, key dates, and linked documents.</div>
      <input id="pq" class="search-bar" placeholder="Filter people or organizations..." oninput="renderPeople(this.value)">
      <div id="plist" class="grid-2"></div>`;
  }
  const rows = await (await fetch('/api/people?q=' + encodeURIComponent(q))).json();
  document.getElementById('plist').innerHTML = rows.map(p => `
    <div class="card" style="cursor:pointer;margin-bottom:0" onclick="openPerson('${encodeURIComponent(p.name)}')">
      <div style="display:flex;justify-content:space-between">
        <span class="pill">${p.type}</span>
        <span style="font-size:0.8rem;color:#94a3b8">${p.span}</span>
      </div>
      <div class="card-title" style="margin-top:8px">${p.name}</div>
      <div style="font-size:0.86rem;color:#cbd5e1">${p.docs} documents &bull; ${p.mentions} mentions ${p.has_bio ? '&bull; <span style="color:#10b981">Profile Ready</span>' : ''}</div>
    </div>
  `).join('');
}

async function openPerson(encName) {
  const name = decodeURIComponent(encName);
  const modal = document.getElementById('modal');
  const body = document.getElementById('modal-body');
  modal.style.display = 'block';
  body.innerHTML = `<h2 style="color:#38bdf8">Building Plain-English Dossier for ${name}...</h2>`;
  const d = await (await fetch('/api/person?name=' + encName)).json();
  body.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
      <h2>${d.name}</h2>
      <button class="btn secondary" onclick="document.getElementById('modal').style.display='none'">Close</button>
    </div>
    <div class="card"><div class="card-title">Plain-English Role & Summary</div><div class="story-prose">${linkifyEftas(d.bio)}</div></div>
    <h3 style="margin:14px 0 8px;color:#38bdf8">Top Primary Documents</h3>
    ${d.docs.map(doc => `<div class="card"><span class="efta-link" onclick="openDoc('${doc.efta}')">${doc.efta}</span> <span class="pill">${doc.doc_type} (${doc.mentions}x)</span><div style="margin-top:6px;font-size:0.9rem;color:#cbd5e1">${doc.snippets.join('<br>')}</div></div>`).join('')}
  `;
}

async function renderEmails(q = '') {
  const v = document.getElementById('view');
  if (!document.getElementById('eq')) {
    v.innerHTML = `<h1>Email & Correspondence Explorer</h1>
      <div class="lead">Clean inbox view across 18,414 extracted email headers. Click any EFTA ID to read the full email and view its scan.</div>
      <input id="eq" class="search-bar" placeholder="Search sender, recipient, or subject..." oninput="renderEmails(this.value)">
      <div class="card" style="padding:0;overflow:hidden"><table id="etbl"></table></div>`;
  }
  const rows = await (await fetch('/api/emails?q=' + encodeURIComponent(q))).json();
  document.getElementById('etbl').innerHTML = `<tr><th>Date</th><th>From</th><th>To</th><th>Subject</th><th>Record</th></tr>` +
    rows.map(r => `<tr><td style="white-space:nowrap;color:#fbbf24">${(r.date||'').slice(0,16)}</td><td>${(r.sender||'').replace(/</g,'&lt;')}</td><td>${(r.recip||'').replace(/</g,'&lt;')}</td><td><b>${(r.subject||'').replace(/</g,'&lt;')}</b></td><td><span class="efta-link" onclick="openDoc('${r.efta}')">${r.efta}</span></td></tr>`).join('');
}

async function renderMoney(q = '') {
  const v = document.getElementById('view');
  if (!document.getElementById('mq')) {
    v.innerHTML = `<h1>Follow-the-Money Ledger</h1>
      <div class="lead">Top financial figures and wire transfer contexts sorted from largest dollar amount down.</div>
      <input id="mq" class="search-bar" placeholder="Filter by dollar amount, bank, name, or keyword..." oninput="renderMoney(this.value)">
      <div class="card" style="padding:0;overflow:hidden"><table id="mtbl"></table></div>`;
  }
  const rows = await (await fetch('/api/money?q=' + encodeURIComponent(q))).json();
  document.getElementById('mtbl').innerHTML = `<tr><th>Amount</th><th>Date</th><th>Context</th><th>Source</th></tr>` +
    rows.map(r => `<tr><td style="color:#34d399;font-weight:800;white-space:nowrap">${r.amount_str}</td><td style="white-space:nowrap">${r.nearest_date||'-'}</td><td>${(r.context||'').replace(/</g,'&lt;')}</td><td><span class="efta-link" onclick="openDoc('${r.efta}')">${r.efta}</span></td></tr>`).join('');
}

async function renderTimeline(yr = '') {
  const v = document.getElementById('view');
  if (!document.getElementById('tyr')) {
    v.innerHTML = `<h1>Master Chronological Storyline</h1>
      <div class="lead">Dated records ordered chronologically. Type a year (e.g., 1996, 2005, 2013, 2019) to focus on a specific period.</div>
      <input id="tyr" class="search-bar" placeholder="Filter by year (e.g., 2014)..." oninput="renderTimeline(this.value)">
      <div id="tlist"></div>`;
  }
  const rows = await (await fetch('/api/timeline?year=' + encodeURIComponent(yr))).json();
  document.getElementById('tlist').innerHTML = rows.map(r => `
    <div class="card">
      <div style="display:flex;justify-content:space-between;margin-bottom:6px">
        <span><span class="pill">${r.dates}</span> <span class="pill">${r.doc_type}</span></span>
        <span class="efta-link" onclick="openDoc('${r.efta}')">${r.efta}</span>
      </div>
      <div style="font-size:0.85rem;color:#fbbf24;margin-bottom:4px">People/Entities: ${r.people}</div>
      <div style="font-size:0.94rem;color:#cbd5e1">${(r.preview||'').replace(/</g,'&lt;')}</div>
    </div>
  `).join('');
}

function openZoom(efta, page, lineNum) {
  activeDocEfta = efta;
  activeDocPage = page;
  document.getElementById('zoom-img').src = `/api/page_img?efta=${efta}&page=${page}&dpi=220`;
  document.getElementById('zoom-cap').innerText = `${efta} — Page ${page} of ${activeDocMaxPages}${lineNum ? ' (Highlighted: Line ' + lineNum + ')' : ''}  |  Use Left/Right Arrows to flip pages, Esc or click outside to close`;
  document.getElementById('zoom-box').style.display = 'flex';
}

async function openDoc(efta, targetPage = 1, targetLine = null) {
  const modal = document.getElementById('modal');
  const body = document.getElementById('modal-body');
  modal.style.display = 'block';
  body.innerHTML = `<h2 style="color:#38bdf8">Loading ${efta}...</h2>`;
  const d = await (await fetch('/api/doc?efta=' + efta)).json();
  activeDocEfta = efta;
  activeDocPage = targetPage || 1;
  activeDocMaxPages = d.page_count || 1;

  let imgs = '';
  for (let p = 1; p <= d.page_count; p++) {
    const activeCls = (p === targetPage && targetLine) ? ' active-pg' : '';
    imgs += `<div style="text-align:center;flex-shrink:0">
      <img class="scan-thumb${activeCls}" src="/api/page_img?efta=${efta}&page=${p}&dpi=130" onclick="openZoom('${efta}', ${p}, ${p === targetPage && targetLine ? targetLine : 'null'})">
      <div style="font-size:0.78rem;color:#94a3b8;margin-top:4px">Page ${p} (click to zoom)</div>
    </div>`;
  }

  const linesHtml = d.lines.map(l => {
    const isMatch = (targetPage && targetLine && l.page_num === targetPage && l.line_num === targetLine);
    const cls = isMatch ? 'line-item line-hl' : 'line-item';
    const rowId = `doc-p${l.page_num}-l${l.line_num}`;
    return `<div id="${rowId}" class="${cls}"><span class="efta-link" onclick="openZoom('${efta}', ${l.page_num}, ${l.line_num})">[P${l.page_num}:L${l.line_num}]</span> ${(l.text || '').replace(/</g, '&lt;')}</div>`;
  }).join('');

  body.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
      <h2>${efta} (${d.page_count} pages)</h2>
      <div style="display:flex;gap:8px">
        ${targetPage && targetLine ? `<button class="btn" style="background:#d97706" onclick="openZoom('${efta}', ${targetPage}, ${targetLine})">Zoom Referenced Page ${targetPage}</button>` : ''}
        <button class="btn" onclick="explainSingleDoc('${efta}')">Explain This Document in Plain English</button>
        <button class="btn secondary" onclick="document.getElementById('modal').style.display='none'">Close</button>
      </div>
    </div>
    <div id="doc-ai-box" class="card" style="display:none;border-color:#38bdf8"></div>
    <div style="display:flex;gap:12px;overflow-x:auto;padding-bottom:8px;margin-bottom:14px">${imgs}</div>
    <div class="card"><div class="card-title">Extracted Text (Click any [P:L] badge to open that page scan)</div><div style="font-size:0.92rem;line-height:1.55">${linesHtml}</div></div>
  `;

  if (targetPage && targetLine) {
    setTimeout(() => {
      const el = document.getElementById(`doc-p${targetPage}-l${targetLine}`);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 120);
  }
}

async function explainSingleDoc(efta) {
  const box = document.getElementById('doc-ai-box');
  box.style.display = 'block';
  box.innerHTML = '<span style="color:#38bdf8">Translating document into plain English on your RTX 4060...</span>';
  const data = await (await fetch('/api/explain_doc?efta=' + efta)).json();
  box.innerHTML = `<div class="card-title">Plain-English Explanation</div><div class="story-prose">${linkifyEftas(data.summary, efta)}</div>`;
}

document.addEventListener('keydown', e => {
  const zb = document.getElementById('zoom-box');
  if (e.key === 'Escape') {
    if (zb && zb.style.display === 'flex') { zb.style.display = 'none'; return; }
    document.getElementById('modal').style.display = 'none';
  } else if (zb && zb.style.display === 'flex' && activeDocEfta) {
    if (e.key === 'ArrowRight' && activeDocPage < activeDocMaxPages) openZoom(activeDocEfta, activeDocPage + 1, null);
    else if (e.key === 'ArrowLeft' && activeDocPage > 1) openZoom(activeDocEfta, activeDocPage - 1, null);
  }
});

loadStats();
renderChapters();
</script>
</body>
</html>
"""
class ReaderHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        p = parsed.path
        if p == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(HTML_UI.encode("utf-8"))
        elif p == "/api/stats":
            self._json(get_overview_stats())
        elif p == "/api/chapters":
            self._json(CHAPTERS)
        elif p == "/api/chapter":
            cid = next(iter(qs.get("id", ["ch_exec"])), "ch_exec")
            regen = next(iter(qs.get("regen", ["0"])), "0") == "1"
            self._json(get_chapter_data(cid, regen))
        elif p == "/api/people":
            self._json(get_people_list(next(iter(qs.get("q", [""])), "")))
        elif p == "/api/person":
            self._json(get_person_dossier(next(iter(qs.get("name", [""])), "")))
        elif p == "/api/emails":
            self._json(get_emails(next(iter(qs.get("q", [""])), "")))
        elif p == "/api/money":
            self._json(get_money_ledger(next(iter(qs.get("q", [""])), "")))
        elif p == "/api/timeline":
            self._json(get_timeline_events(next(iter(qs.get("year", [""])), "")))
        elif p == "/api/doc":
            self._json(get_doc_reader(next(iter(qs.get("efta", [""])), "")))
        elif p == "/api/explain_doc":
            efta = next(iter(qs.get("efta", [""])), "")
            conn = get_db()
            lines = conn.execute("SELECT page_num, line_num, text FROM line_index WHERE efta MATCH ? ORDER BY page_num, line_num LIMIT 90", (efta,)).fetchall()
            conn.close()
            txt_in = "\n".join([f"[P{r['page_num']}:L{r['line_num']}] {r['text']}" for r in lines])[:14000]
            summary = ask_ollama("Explain this document in simple, everyday English for a human reader: 1) What kind of document is it? 2) Who sent/received or is named in it? 3) What happened, when, and for how much money? Cite [P:L] lines.", f"Document {efta}:\n{txt_in}")
            self._json({"summary": summary})
        elif p == "/api/page_img":
            efta = next(iter(qs.get("efta", [""])), "")
            pg = int(next(iter(qs.get("page", ["1"])), "1"))
            dpi = int(next(iter(qs.get("dpi", ["160"])), "160"))
            png = render_page_png(efta, pg, dpi=dpi)
            if png:
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.end_headers()
                    self.wfile.write(png)
                except BrokenPipeError:
                    pass
            else:
                self.send_response(404)
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def _json(self, obj):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode("utf-8"))

    def log_message(self, format, *args):
        pass

if __name__ == "__main__":
    print(f"ARCHIVE READER running at http://localhost:8516 (Linked to {len(PDF_LOOKUP):,} PDFs)")
    ThreadingHTTPServer(("0.0.0.0", 8516), ReaderHandler).serve_forever()