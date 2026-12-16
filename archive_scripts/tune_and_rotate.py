import re, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")

raw = conn.execute("""
    SELECT name, entity_type, COUNT(DISTINCT efta) as docs, SUM(mentions) as total_m
    FROM entities_timeline
    WHERE entity_type IN ('PERSON', 'ORG') AND length(name) > 3
    GROUP BY name
    ORDER BY docs DESC
    LIMIT 2000
""").fetchall()

STOP_EXACT = {
    "united states", "new york", "southern district", "court", "document", "page",
    "exhibit", "case", "dear", "thank", "please", "subject", "sent", "from",
    "confidential treatment", "original message", "associates inc", "floor new",
    "park avenue", "lexington avenue", "primary account", "flight information",
    "company, inc", "account number", "privacy statement", "airline baggage",
    "travel related", "google calendar", "liability statement", "services company",
    "travel service", "wealth management", "securities inc", "adobe acrobat",
    "airline record", "your centurion", "intermediary disclosure", "calendar who",
    "eastern time", "record locator", "economy class", "other information",
    "ending balance", "high importance", "privileged confidential", "new york ny",
    "palm beach", "west palm", "virgin islands", "little st james", "saint thomas",
    "st thomas", "best regards", "kind regards", "sincerely", "forwarded message",
    "email address", "phone number", "mobile phone", "credit card", "wire transfer",
    "checking account", "savings account", "total balance", "beginning balance",
    "statement period", "travel registration", "travel american", "end date",
    "start date", "registered iowa", "california state", "washington state",
    "florida state", "new mexico", "santa fe", "paris france", "london uk",
    "american airlines", "delta air", "united airlines", "private jet",
    "total amount", "invoice number", "payment due", "billing address",
    "shipping address", "customer service", "terms conditions"
}

STOP_REGEX = re.compile(
    r"^(Sent|Mon|Tue|Wed|Thu|Thur|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Dear|Thx|Thanks|Hi|Hello|Re|Fw|Fwd)\b|"
    r"\b(Statement|Account|Balance|Information|Disclosure|Locator|Calendar|Avenue|Street|Boulevard|Road|Floor|Suite|Room|Dept|Department|Section|Number|Page|Exhibit|Message|Subject|Regards|Confidential|Privileged|Baggage|Economy|Business Class|First Class|Acrobat|Windows|Microsoft|Apple|Google|Yahoo|Hotmail|Gmail|Registration|State|County|City|Airport|Terminal|Date|Invoice|Receipt|Total|Amount|Address|Service|Services|Management|Holdings|Group|Partners|Capital|Trust|Foundation|Limited|Corp|Corporation|Inc|LLC|LLP)\b",
    re.IGNORECASE
)

FORCE_ORG = {
    "american express": "American Express",
    "centurion travel": "Centurion Travel",
    "statement. american express travel related services": "American Express Travel",
    "richard kahn hbrk associates inc": "HBRK Associates Inc",
    "hbrk associates inc": "HBRK Associates Inc",
    "deutsche bank": "Deutsche Bank",
    "private bank": "Private Bank",
    "jpmorgan private bank": "JPMorgan Private Bank",
    "chase bank": "Chase Bank",
    "jpmorgan chase bank": "JPMorgan Chase Bank",
    "jp morgan": "JPMorgan Chase",
    "goldman sachs": "Goldman Sachs",
    "bank of america": "Bank of America",
    "wells fargo": "Wells Fargo",
    "citibank": "Citibank",
    "ubs": "UBS",
    "merrill lynch": "Merrill Lynch",
    "morgan stanley": "Morgan Stanley",
    "apollo global": "Apollo Global Management",
    "apollo global management, llc": "Apollo Global Management",
    "victoria's secret": "Victoria's Secret",
    "l brands": "L Brands",
}

ALIAS_TO_CANONICAL = {
    "jefffrey epstein": "Jeffrey Epstein",
    "jeffrey e. subject": "Jeffrey Epstein",
    "jeffrey e": "Jeffrey Epstein",
    "jeffrey e.": "Jeffrey Epstein",
    "epstein jeffrey": "Jeffrey Epstein",
    "jeff epstein": "Jeffrey Epstein",
    "dear jeffrey": "Jeffrey Epstein",
    "rich kahn": "Richard Kahn",
    "kahn richard": "Richard Kahn",
    "groff lesley": "Lesley Groff",
    "indyke darren": "Darren Indyke",
    "darren k. indyke": "Darren Indyke",
    "ghislaine": "Ghislaine Maxwell",
    "maxwell ghislaine": "Ghislaine Maxwell",
    "thx larry": "Larry Visoski",
}

def clean_entity(name, etype):
    n = re.sub(r"\s+", " ", name.strip().strip(".,;:-"))
    low = n.lower()
    if low in FORCE_ORG:
        return (FORCE_ORG[low], "ORG", n)
    if low in ALIAS_TO_CANONICAL:
        return (ALIAS_TO_CANONICAL[low], "PERSON", n)
    if low in STOP_EXACT or STOP_REGEX.search(n):
        return None
    if len(n) < 5 or any(ch.isdigit() for ch in n):
        return None
    words = n.split()
    if etype == "PERSON" and (len(words) < 2 or len(words) > 3):
        return None
    if not all(w[0].isupper() for w in words if len(w) > 1):
        return None
    return (n, etype, n)

merged = {}
for name, etype, docs, total_m in raw:
    res = clean_entity(name, etype)
    if not res:
        continue
    canon, final_type, orig = res
    if canon not in merged:
        merged[canon] = {"type": final_type, "docs": 0, "total_m": 0, "aliases": set()}
    merged[canon]["docs"] += docs
    merged[canon]["total_m"] += total_m
    merged[canon]["aliases"].add(orig)

conn.executescript("""
DROP TABLE IF EXISTS top_entities_cache;
CREATE TABLE top_entities_cache (
    name TEXT PRIMARY KEY,
    entity_type TEXT,
    docs INTEGER,
    total_m INTEGER,
    aliases TEXT
);
""")
rows_out = sorted(merged.items(), key=lambda x: x[1]["docs"], reverse=True)[:300]
conn.executemany(
    "INSERT INTO top_entities_cache VALUES (?,?,?,?,?)",
    [(k, v["type"], v["docs"], v["total_m"], ";".join(sorted(v["aliases"]))) for k, v in rows_out]
)
conn.commit()
print("Top 25 Clean Entities:")
for i, (k, v) in enumerate(rows_out[:25], 1):
    print(f"{i:2d}. {k:28s} | {v['type']:6s} | docs={v['docs']:,}")
conn.close()

# Patch leverage_board.py with PEOPLE/ORGS filter pills + Photo Rotation controls (buttons + Up/Down/R keys)
p = Path("leverage_board.py")
s = p.read_text()

# Add PEOPLE / ORGS filter buttons inside Name Roster
old_roster = '<input type="text" id="nameFilter" style="width:100%" placeholder="Filter names..." oninput="renderNameList()">'
new_roster = '''<div style="display:flex;gap:4px">
      <button style="flex:1;padding:4px" onclick="setNameType('ALL')">ALL</button>
      <button style="flex:1;padding:4px" class="green" onclick="setNameType('PERSON')">PEOPLE</button>
      <button style="flex:1;padding:4px" class="amber" onclick="setNameType('ORG')">ORGS</button>
    </div>
    <input type="text" id="nameFilter" style="width:100%" placeholder="Filter names..." oninput="renderNameList()">'''
if old_roster in s:
    s = s.replace(old_roster, new_roster)

# Add rotation state + buttons + Lightbox Up/Down/R rotation
old_lb = '<div id="lb-caption" style="color:#e2e8f0;margin-top:6px;font-size:0.95rem">Use ← / → Arrow Keys to flip pages | Click outside to close</div>'
new_lb = '''<div style="display:flex;gap:8px;margin-top:8px;align-items:center">
    <button onclick="rotateImg(-90)">↺ Rotate Left (↓)</button>
    <button onclick="rotateImg(90)">↻ Rotate Right (↑)</button>
    <button onclick="rotateImg(180)">⇅ 180°</button>
    <button onclick="resetRotate()">Reset</button>
    <span id="lb-caption" style="color:#e2e8f0;font-size:0.95rem;margin-left:8px">←/→ Page | ↑/↓ Rotate | ESC Close</span>
  </div>'''
if old_lb in s:
    s = s.replace(old_lb, new_lb)

# Inject rotation JS & nameType filter support right before closing </script>
rot_js = """
let currentRot = 0;
let nameTypeFilter = 'ALL';
function setNameType(t) { nameTypeFilter = t; renderNameList(); }
function rotateImg(deg) {
  currentRot = (currentRot + deg + 360) % 360;
  const lb = document.getElementById('lb-img');
  if (lb) {
    lb.style.transform = `rotate(${currentRot}deg)`;
    lb.style.maxHeight = (currentRot % 180 !== 0) ? '58vh' : '70vh';
  }
  document.querySelectorAll('.page-card img').forEach(img => { img.style.transform = `rotate(${currentRot}deg)`; });
}
function resetRotate() { currentRot = 0; rotateImg(0); }
const _origRenderNameList = typeof renderNameList === 'function' ? renderNameList : null;
if (_origRenderNameList) {
  renderNameList = function() {
    const q = (document.getElementById('nameFilter')?.value || '').toLowerCase();
    const box = document.getElementById('name-list');
    if (!box || !Array.isArray(window.cachedNames)) return _origRenderNameList();
    box.innerHTML = window.cachedNames
      .filter(x => (nameTypeFilter === 'ALL' || x.type === nameTypeFilter) && x.name.toLowerCase().includes(q))
      .map(x => `<div class="name-item" onclick="pinEntity('${x.name.replace(/'/g, "\\\\'")}')"><span>${x.name} <small style="color:#94a3b8">[${x.type}]</small></span><span style="color:#fbbf24">${x.docs.toLocaleString()}</span></div>`)
      .join('');
  };
}
document.addEventListener('keydown', e => {
  const lbOpen = document.getElementById('lightbox')?.style.display === 'flex';
  if (lbOpen && (e.key === 'ArrowUp' || e.key === 'r' || e.key === 'R')) { e.preventDefault(); rotateImg(90); }
  else if (lbOpen && e.key === 'ArrowDown') { e.preventDefault(); rotateImg(-90); }
}, true);
"""
s = s.replace("</script>", rot_js + "\n</script>")
p.write_text(s)
print("UI_ROTATE_AND_FILTER_OK")
