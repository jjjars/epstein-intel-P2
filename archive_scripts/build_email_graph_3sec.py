import re, time, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")
t0 = time.time()

print("1. Sampling top 50,000 EMAIL docs via indexed efta lookup...")
email_eftas = [r[0] for r in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = 'EMAIL' LIMIT 50000").fetchall()]
conn.execute("DELETE FROM email_graph;")
email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

batch = []
for efta in email_eftas:
    row = conn.execute("SELECT recovered_text FROM ocr_verified_recoveries WHERE efta = ?", (efta,)).fetchone()
    if not row or not row[0]:
        continue
    lines = row[0].splitlines()[:18]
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
        batch.append((efta, dt, frm, to, cc, subj, ";".join(sorted(addrs)[:12])))

conn.executemany("INSERT INTO email_graph VALUES (?,?,?,?,?,?,?)", batch)
conn.executescript("""
CREATE INDEX IF NOT EXISTS idx_eg_efta ON email_graph(efta);
CREATE INDEX IF NOT EXISTS idx_eg_from ON email_graph("from");
CREATE INDEX IF NOT EXISTS idx_eg_to ON email_graph("to");
""")
conn.commit()
print(f"DONE in {time.time()-t0:.1f}s! email_graph rows: {len(batch):,}")
for r in conn.execute("SELECT efta, date, \"from\", \"to\", subject FROM email_graph WHERE subject != '' LIMIT 5"):
    print(" ", r)
conn.close()
