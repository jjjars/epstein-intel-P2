import re, time, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "master_evidence.db"
REP = ROOT / "data" / "reports"
REP.mkdir(parents=True, exist_ok=True)

conn = sqlite3.connect(DB, timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")
t0 = time.time()

print("1. Ranking Top 150 Primary Records across core investigative categories...")
primary_cats = (
    "'FBI_302_INTERVIEW','BANK_WIRE_LEDGER','BANK_STATEMENT','AVIATION_ASSET',"
    "'AVIATION_FLIGHT','PROPERTY_DEED_TAX','SUBPOENA_OR_DISCOVERY','PRISON_BOP_LOG','COURT_FILING','TRUST_CORPORATE_DOC'"
)
candidates = conn.execute(f"""
    SELECT m.efta, m.doc_type, m.char_len
    FROM master_catalog m
    WHERE m.doc_type IN ({primary_cats}) AND m.char_len BETWEEN 600 AND 120000
    ORDER BY m.char_len DESC
    LIMIT 600
""").fetchall()

tail_re = re.compile(r"\bN[1-9][0-9A-Z]{2,4}\b")
ranked = []
for efta, dtype, clen in candidates:
    img_cnt = conn.execute("SELECT COUNT(*) FROM picture_index WHERE efta = ?", (efta,)).fetchone()[0]
    ent_cnt = conn.execute("SELECT COUNT(DISTINCT name) FROM entities_timeline WHERE efta = ?", (efta,)).fetchone()[0]
    usd_row = conn.execute("SELECT MAX(amount) FROM money_traces WHERE efta = ? AND amount BETWEEN 5000 AND 500000000 AND amount_str LIKE '$%'", (efta,)).fetchone()
    max_usd = usd_row[0] if usd_row and usd_row[0] else 0.0
    lines = [r[0].strip() for r in conn.execute("SELECT text FROM line_index WHERE line_index MATCH ? LIMIT 5", (f"efta:{efta}",)).fetchall() if r[0].strip()]
    preview = " ".join(lines)[:95].replace("|", " ")
    tails = sorted(set(tail_re.findall(" ".join(lines))))[:5]
    score = (ent_cnt * 3) + (img_cnt * 2) + (25 if max_usd > 0 else 0) + (20 if tails else 0)
    ranked.append((score, efta, img_cnt, dtype, max_usd, ent_cnt, ", ".join(tails) if tails else "-", preview))

ranked.sort(key=lambda x: x[0], reverse=True)
top100 = ranked[:100]

dh = [
    "# Batch 2 Autonomous Deep-Harvest Report (Top 100 Ranked Primary Records)",
    f"- **Generated:** `2026-12-03` in `{time.time()-t0:.1f}s` (Zero LLM — Deterministic Index)",
    f"- **Total Primary Candidates Evaluated:** `{len(candidates):,}` across 10 core categories",
    "",
    "| Rank | EFTA | Category | Max Real USD | Entities | Tail / IDs | Line 1 Preview |",
    "| :---: | :--- | :--- | :---: | :---: | :--- | :--- |"
]
for idx, (_, efta, imgs, dtype, usd, ents, ids, prev) in enumerate(top100, 1):
    usd_s = f"`${usd:,.2f}`" if usd > 0 else "`-`"
    dh.append(f"| {idx} | **{efta}** ({imgs} imgs) | `{dtype}` | {usd_s} | `{ents}` | `{ids}` | {prev}... |")
(REP / "DEEP_HARVEST_SUMMARY.md").write_text("\n".join(dh) + "\n")

print("2. Building MASTER_INVESTIGATION_INDEX.md grouped by category...")
mi = ["# Batch 2 Master Investigation Index (DataSets 9–12)\n"]
by_cat = {}
for item in ranked[:250]:
    by_cat.setdefault(item[3], []).append(item)
for cat, items in sorted(by_cat.items(), key=lambda x: len(x[1]), reverse=True):
    mi.append(f"## {cat} ({len(items)} top records)")
    for _, efta, imgs, _, usd, ents, ids, prev in items[:15]:
        usd_s = f" | ${usd:,.0f}" if usd > 0 else ""
        mi.append(f"- **{efta}** ({imgs} imgs, {ents} entities{usd_s}): {prev}")
    mi.append("")
(REP / "MASTER_INVESTIGATION_INDEX.md").write_text("\n".join(mi))

print("3. Building FACE_CLUSTER_REPORT.md (Top 100 Recurring Face Clusters)...")
fc = conn.execute("SELECT person_cluster, appearances, unique_docs, avg_age_est, gender_est, co_occurring_names, text_context FROM face_crossref ORDER BY appearances DESC LIMIT 100").fetchall()
fr = [
    "# Batch 2 GPU Face Cluster Dossier (Top 100 Recurring Individuals)",
    f"- **Model:** InsightFace `buffalo_l` on NVIDIA RTX 4060 (`15,352` faces -> `1,882` recurring clusters)",
    "",
    "| Cluster | Hits | Docs | Est. Age/Sex | Top Co-Occurring People | Context Snippet |",
    "| :--- | :---: | :---: | :---: | :--- | :--- |"
]
for cid, app, udocs, age, sex, co, ctx in fc:
    fr.append(f"| **{cid}** | `{app}` | `{udocs}` | `~{int(age or 0)}y {sex}` | {co or '-'} | {(ctx or '')[:90].replace('|', '/')} |")
(REP / "FACE_CLUSTER_REPORT.md").write_text("\n".join(fr) + "\n")

print("4. Populating email_graph from EMAIL headers (using FTS5 efta:EFTA...)...")
email_eftas = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = 'EMAIL' LIMIT 100000").fetchall()]
conn.execute("DELETE FROM email_graph;")
eg_rows = []
email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
for efta in email_eftas:
    lines = [r[0] for r in conn.execute("SELECT text FROM line_index WHERE line_index MATCH ? LIMIT 16", (f"efta:{efta}",)).fetchall()]
    dt = frm = to = cc = subj = ""
    addrs = set()
    for ln in lines:
        low = ln.lower().strip()
        if low.startswith("from:") and not frm: frm = ln.split(":", 1)[1].strip()[:120]
        elif low.startswith("to:") and not to: to = ln.split(":", 1)[1].strip()[:160]
        elif low.startswith("cc:") and not cc: cc = ln.split(":", 1)[1].strip()[:160]
        elif low.startswith("subject:") and not subj: subj = ln.split(":", 1)[1].strip()[:180]
        elif (low.startswith("date:") or low.startswith("sent:")) and not dt: dt = ln.split(":", 1)[1].strip()[:60]
        for em in email_re.findall(ln): addrs.add(em.lower())
    if frm or to or subj or addrs:
        eg_rows.append((efta, dt, frm, to, cc, subj, ";".join(sorted(addrs)[:12])))
    if len(eg_rows) >= 5000:
        conn.executemany("INSERT INTO email_graph VALUES (?,?,?,?,?,?,?)", eg_rows)
        conn.commit()
        eg_rows.clear()
if eg_rows:
    conn.executemany("INSERT INTO email_graph VALUES (?,?,?,?,?,?,?)", eg_rows)
    conn.commit()
conn.execute("CREATE INDEX IF NOT EXISTS idx_eg_efta ON email_graph(efta);")
conn.commit()
print(f"DONE! Reports saved to {REP} | email_graph rows: {conn.execute('SELECT COUNT(*) FROM email_graph').fetchone()[0]:,}")
conn.close()
