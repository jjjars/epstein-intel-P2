import re, time, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")
t0 = time.time()

print("1. Enriching Batch 2 face_crossref with Batch 1 text_context & ranked co_occurring_names...")
fc_rows = conn.execute("SELECT person_cluster, all_eftas FROM face_crossref").fetchall()
updates = []
for cid, all_eftas in fc_rows:
    eftas = [x.strip() for x in (all_eftas or "").split(";") if x.strip()]
    if not eftas:
        continue
    sample = eftas[:15]
    ph = ",".join("?" for _ in sample)
    co = conn.execute(f"""
        SELECT e.name, SUM(e.mentions) as m
        FROM entities_timeline e
        JOIN top_entities_cache c ON e.name = c.name AND c.entity_type = 'PERSON'
        WHERE e.efta IN ({ph})
        GROUP BY e.name ORDER BY m DESC LIMIT 8
    """, sample).fetchall()
    co_str = ", ".join(f"{r[0]} ({r[1]})" for r in co) if co else None

    ctx_parts = []
    for e in eftas[:3]:
        lines = conn.execute("SELECT text FROM line_index WHERE efta MATCH ? LIMIT 4", (e,)).fetchall()
        snip = " ".join(l[0].strip() for l in lines if l[0].strip())[:140]
        ctx_parts.append(f"{e}: {snip}" if snip else f"{e}: {e}")
    updates.append((co_str, " | ".join(ctx_parts), cid))

conn.executemany("UPDATE face_crossref SET co_occurring_names = ?, text_context = ? WHERE person_cluster = ?", updates)
conn.commit()
print(f"   Enriched {len(updates):,} face clusters in {time.time()-t0:.1f}s!")

print("2. Building Batch 2 email_graph from EMAIL documents (zero LLM)...")
email_eftas = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = 'EMAIL' LIMIT 150000").fetchall()]
conn.execute("DELETE FROM email_graph;")
eg_rows = []
email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

for idx, efta in enumerate(email_eftas, 1):
    lines = [r[0] for r in conn.execute("SELECT text FROM line_index WHERE efta MATCH ? LIMIT 18", (efta,)).fetchall()]
    if not lines:
        continue
    dt = frm = to = cc = subj = ""
    addrs = set()
    for ln in lines:
        low = ln.lower().strip()
        if low.startswith("from:") and not frm:
            frm = ln.split(":", 1)[1].strip()[:120]
        elif low.startswith("to:") and not to:
            to = ln.split(":", 1)[1].strip()[:160]
        elif low.startswith("cc:") and not cc:
            cc = ln.split(":", 1)[1].strip()[:160]
        elif low.startswith("subject:") and not subj:
            subj = ln.split(":", 1)[1].strip()[:180]
        elif (low.startswith("date:") or low.startswith("sent:")) and not dt:
            dt = ln.split(":", 1)[1].strip()[:60]
        for em in email_re.findall(ln):
            addrs.add(em.lower())
    if frm or to or subj or addrs:
        eg_rows.append((efta, dt, frm, to, cc, subj, ";".join(sorted(addrs)[:12])))
    if len(eg_rows) >= 5000:
        conn.executemany("INSERT INTO email_graph VALUES (?,?,?,?,?,?,?)", eg_rows)
        conn.commit()
        eg_rows.clear()
    if idx % 50000 == 0:
        print(f"   Parsed {idx:,}/{len(email_eftas):,} emails...", flush=True)

if eg_rows:
    conn.executemany("INSERT INTO email_graph VALUES (?,?,?,?,?,?,?)", eg_rows)
    conn.commit()

conn.executescript("""
CREATE INDEX IF NOT EXISTS idx_eg_efta ON email_graph(efta);
CREATE INDEX IF NOT EXISTS idx_eg_from ON email_graph(from_addr);
""") if False else conn.execute("CREATE INDEX IF NOT EXISTS idx_eg_efta ON email_graph(efta);")
conn.commit()
eg_cnt = conn.execute("SELECT COUNT(*) FROM email_graph").fetchone()[0]
print(f"   Built email_graph with {eg_cnt:,} structured email headers!")
conn.close()
print("BATCH1_STRUCTURES_MIRRORED_OK")
