import re, time, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")
t0 = time.time()

print("1. Loading EMAIL EFTA set...")
email_set = {r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = 'EMAIL'")}
print(f"   Target EMAIL docs: {len(email_set):,}")

conn.execute("DELETE FROM email_graph;")
email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

cur_efta = None
dt = frm = to = cc = subj = ""
addrs = set()
batch = []
total_inserted = 0

def flush_doc():
    global total_inserted
    if cur_efta and (frm or to or subj or addrs):
        batch.append((cur_efta, dt, frm, to, cc, subj, ";".join(sorted(addrs)[:12])))
        if len(batch) >= 10000:
            conn.executemany("INSERT INTO email_graph VALUES (?,?,?,?,?,?,?)", batch)
            conn.commit()
            total_inserted += len(batch)
            batch.clear()

print("2. Streaming header lines (line_num <= 18) in a single pass...")
for efta, text in conn.execute("SELECT efta, text FROM line_index WHERE page_num = 1 AND line_num <= 18"):
    if efta not in email_set:
        continue
    if efta != cur_efta:
        flush_doc()
        cur_efta = efta
        dt = frm = to = cc = subj = ""
        addrs = set()
    ln = text or ""
    low = ln.lower().strip()
    if low.startswith("from:") and not frm: frm = ln.split(":", 1)[1].strip()[:120]
    elif low.startswith("to:") and not to: to = ln.split(":", 1)[1].strip()[:160]
    elif low.startswith("cc:") and not cc: cc = ln.split(":", 1)[1].strip()[:160]
    elif low.startswith("subject:") and not subj: subj = ln.split(":", 1)[1].strip()[:180]
    elif (low.startswith("date:") or low.startswith("sent:")) and not dt: dt = ln.split(":", 1)[1].strip()[:60]
    for em in email_re.findall(ln):
        addrs.add(em.lower())

flush_doc()
if batch:
    conn.executemany("INSERT INTO email_graph VALUES (?,?,?,?,?,?,?)", batch)
    conn.commit()
    total_inserted += len(batch)

conn.executescript("""
CREATE INDEX IF NOT EXISTS idx_eg_efta ON email_graph(efta);
CREATE INDEX IF NOT EXISTS idx_eg_from ON email_graph("from");
CREATE INDEX IF NOT EXISTS idx_eg_to ON email_graph("to");
""")
conn.commit()
print(f"DONE in {time.time()-t0:.1f}s! email_graph rows: {total_inserted:,}")
print("Sample rows:")
for r in conn.execute("SELECT efta, date, \"from\", \"to\", subject FROM email_graph WHERE subject != '' LIMIT 5"):
    print(" ", r)
conn.close()
