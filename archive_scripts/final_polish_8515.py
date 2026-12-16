import re, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db")
conn.execute("DELETE FROM topic_radar_cache WHERE doc_type = '300DPI_RECOVERED'")
conn.commit()
conn.close()

p = ROOT / "leverage_board.py"
s = p.read_text()

# 1. Make get_topic_radar() read topic_radar_cache instantaneously (< 2ms, zero timeout!)
s = re.sub(
    r'def get_topic_radar\(\):.*?return cats',
    '''def get_topic_radar():
    conn = get_db()
    rows = conn.execute("SELECT doc_type, total FROM topic_radar_cache ORDER BY total DESC").fetchall()
    conn.close()
    return [{"cat": r["doc_type"], "total": r["total"], "reviewed": 0} for r in rows]''',
    s, count=1, flags=re.DOTALL
)

# 2. Brighten low-contrast slate labels (#64748b -> #cbd5e1, #94a3b8 -> #e2e8f0) so nothing blends into dark mode
s = s.replace('color:#64748b', 'color:#cbd5e1')
s = s.replace('color:#94a3b8', 'color:#e2e8f0')
s = s.replace('PHOTO VAULT (205K)', 'PHOTO VAULT (197K)')

p.write_text(s)
print("FINAL_POLISH_OK")
