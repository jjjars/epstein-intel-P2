import re, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)

bad_words = re.compile(
    r"\b(Assistant|Sent|Manager|Estimated|Time|Packets|Unknown|Source|Country|Transfer|Wire|Account|Receipt|Flight|Hotel|Report|Summary|Index|Table|Record|Notice|Order|Motion|Letter|Email|Copy|Original|Amended|Schedule|Balance|Period|Customer|Client|Reference|Tracking|Confirmation|Status|Type|Category|Code|Level|Rate|Fee|Tax|Interest|Principal|Credit|Debit)\b",
    re.I
)
rows = conn.execute("SELECT name, entity_type FROM top_entities_cache").fetchall()
to_del = [(n,) for n, t in rows if bad_words.search(n) or n.lower() in {"lesley assistant", "jeffrey e. sent", "relationship manager", "estimated time", "packets sent", "unknown source", "source country"}]
conn.executemany("DELETE FROM top_entities_cache WHERE name = ?", to_del)
conn.execute("DELETE FROM topic_radar_cache WHERE doc_type = '300DPI_RECOVERED'")
conn.commit()
print(f"Cleaned {len(to_del)} noisy entries from top_entities_cache.")
conn.close()

p = Path("leverage_board.py")
s = p.read_text()

old_click = '''onclick="pinEntity('${x.name.replace(/'/g, "\\\\'")}')">'''
new_click = '''onclick="openEntityFromRoster('${x.name.replace(/'/g, "\\\\'")}', '${x.type}')">'''
if old_click in s:
    s = s.replace(old_click, new_click)

helper_js = """
async function openEntityFromRoster(name, etype) {
  const eid = 'ENT:' + name;
  if (!nodes.get(eid)) {
    nodes.add({
      id: eid,
      label: name + '\\n(' + etype + ')',
      group: 'entity',
      meta: { type: 'ENTITY', name: name, lines: [] }
    });
  }
  focusNode(eid);
  const res = await fetch('/api/expand?id=' + encodeURIComponent(eid));
  mergeGraph(await res.json());
}
"""
if "openEntityFromRoster" not in s:
    s = s.replace("function setNameType(t)", helper_js + "\nfunction setNameType(t)")

p.write_text(s)
print("ROSTER_CLICKS_FIXED_OK")
