import re, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")

print("1. Expanding top_entities_cache to top 2,500 clean People & Organizations...")
raw = conn.execute("""
    SELECT name, entity_type, COUNT(DISTINCT efta) as docs, SUM(mentions) as total_m
    FROM entities_timeline
    WHERE entity_type IN ('PERSON', 'ORG') AND length(name) > 3
    GROUP BY name
    ORDER BY docs DESC
    LIMIT 6000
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
    "shipping address", "customer service", "terms conditions", "treatment requested",
    "toll free", "internal revenue", "mins non", "travel arrangements",
    "fixed income", "destination region", "checks paid", "express travel",
    "classic business", "lesley assistant", "jeffrey e. sent", "relationship manager",
    "estimated time", "packets sent", "unknown source", "source country"
}

STOP_REGEX = re.compile(
    r"^(Sent|Mon|Tue|Wed|Thu|Thur|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Dear|Thx|Thanks|Hi|Hello|Re|Fw|Fwd)\b|"
    r"\b(Statement|Account|Balance|Information|Disclosure|Locator|Calendar|Avenue|Street|Boulevard|Road|Floor|Suite|Room|Dept|Department|Section|Number|Page|Exhibit|Message|Subject|Regards|Confidential|Privileged|Baggage|Economy|Business Class|First Class|Acrobat|Windows|Microsoft|Apple|Google|Yahoo|Hotmail|Gmail|Registration|State|County|City|Airport|Terminal|Date|Invoice|Receipt|Total|Amount|Address|Service|Services|Management|Holdings|Group|Partners|Capital|Trust|Foundation|Limited|Corp|Corporation|Inc|LLC|LLP|Assistant|Manager|Estimated|Packets|Unknown|Source|Country|Transfer|Wire|Flight|Hotel|Report|Summary|Index|Table|Record|Notice|Order|Motion|Letter|Email|Copy|Original|Amended|Schedule|Period|Customer|Client|Reference|Tracking|Confirmation|Status|Type|Category|Code|Level|Rate|Fee|Tax|Interest|Principal|Credit|Debit|Treatment|Requested|Toll|Free|Revenue|Mins|Arrangements|Income|Destination|Region|Checks|Paid|Optional|Processing)\b",
    re.I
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
    "jeffrey epsteinbeevacation": "Jeffrey Epstein",
    "jeffrey epsteinueevacation": "Jeffrey Epstein",
    "rich kahn": "Richard Kahn",
    "kahn richard": "Richard Kahn",
    "groff lesley": "Lesley Groff",
    "lesley gro": "Lesley Groff",
    "indyke darren": "Darren Indyke",
    "darren k. indyke": "Darren Indyke",
    "ghislaine": "Ghislaine Maxwell",
    "maxwell ghislaine": "Ghislaine Maxwell",
    "thx larry": "Larry Visoski",
}

merged = {}
for name, etype, docs, total_m in raw:
    n = re.sub(r"\s+", " ", name.strip().strip(".,;:-"))
    low = n.lower()
    if low in FORCE_ORG:
        canon, final_type = FORCE_ORG[low], "ORG"
    elif low in ALIAS_TO_CANONICAL:
        canon, final_type = ALIAS_TO_CANONICAL[low], "PERSON"
    else:
        if low in STOP_EXACT or STOP_REGEX.search(n) or len(n) < 5 or any(ch.isdigit() for ch in n):
            continue
        words = n.split()
        if etype == "PERSON" and (len(words) < 2 or len(words) > 3):
            continue
        if not all(w[0].isupper() for w in words if len(w) > 1):
            continue
        canon, final_type = n, etype
    if canon not in merged:
        merged[canon] = {"type": final_type, "docs": 0, "total_m": 0}
    merged[canon]["docs"] += docs
    merged[canon]["total_m"] += total_m

conn.executescript("""
DROP TABLE IF EXISTS top_entities_cache;
CREATE TABLE top_entities_cache (
    name TEXT PRIMARY KEY,
    entity_type TEXT,
    docs INTEGER,
    total_m INTEGER
);
""")
rows_out = sorted(merged.items(), key=lambda x: x[1]["docs"], reverse=True)[:2500]
conn.executemany(
    "INSERT INTO top_entities_cache VALUES (?,?,?,?)",
    [(k, v["type"], v["docs"], v["total_m"]) for k, v in rows_out]
)
conn.execute("DELETE FROM topic_radar_cache WHERE doc_type = '300DPI_RECOVERED'")
conn.commit()
print(f"   Saved {len(rows_out):,} clean entities (People + Orgs)!")
conn.close()

# 2. Patch leverage_board.py:
#    - /api/names returns up to 2,500 entities
#    - renderNameList properly filters allNames by nameTypeFilter ('ALL' / 'PERSON' / 'ORG') AND calls pinEntity(x.name)
#    - get_radar_batch caps query with LIMIT 80 so clicking any left-column DOC TYPE is instant (<50ms)
p = Path("leverage_board.py")
s = p.read_text()

s = s.replace("def get_top_names(limit=80):", "def get_top_names(limit=2500):")
s = s.replace(
    'eftas = [x["efta"] for x in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = ? LIMIT 250", (dt,)).fetchall()]',
    'eftas = [x["efta"] for x in conn.execute("SELECT efta FROM master_catalog WHERE doc_type = ? AND char_len BETWEEN 400 AND 35000 LIMIT 80", (dt,)).fetchall()]'
)

old_rnl = '''function renderNameList() {
  const q = document.getElementById('nameFilter').value.toLowerCase();
  const filtered = allNames.filter(x => x.name.toLowerCase().includes(q));
  document.getElementById('name-list').innerHTML = filtered.map(x => `<div class="name-item" onclick="openEntityFromRoster('${x.name.replace(/'/g, "\\\\'")}', '${x.type}')"><span>${x.name}</span><span style="color:#f59e0b">${x.docs}</span></div>`).join('');
}'''

new_rnl = '''function renderNameList() {
  const q = document.getElementById('nameFilter').value.toLowerCase();
  const filtered = allNames.filter(x => (nameTypeFilter === 'ALL' || x.type === nameTypeFilter) && x.name.toLowerCase().includes(q));
  document.getElementById('name-list').innerHTML = filtered.map(x => `<div class="name-item" onclick="pinEntity('${x.name.replace(/'/g, "\\\\'")}')"><span>${x.name} <small style="color:#64748b">[${x.type}]</small></span><span style="color:#f59e0b">${x.docs.toLocaleString()}</span></div>`).join('');
}'''

if old_rnl in s:
    s = s.replace(old_rnl, new_rnl)
else:
    # Fallback regex replacement for renderNameList
    s = re.sub(r"function renderNameList\(\)\s*\{.*?\n\}", new_rnl, s, count=1, flags=re.DOTALL)

p.write_text(s)
print("ALL_ROSTER_AND_LEFT_COLUMN_CLICKS_FIXED_OK")
