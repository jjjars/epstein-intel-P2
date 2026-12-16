import re, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")

print("1. Pulling top 1,500 raw entity candidates...")
raw = conn.execute("""
    SELECT name, entity_type, COUNT(DISTINCT efta) as docs, SUM(mentions) as total_m
    FROM entities_timeline
    WHERE entity_type IN ('PERSON', 'ORG') AND length(name) > 3
    GROUP BY name
    ORDER BY docs DESC
    LIMIT 1500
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
    "palm beach", "virgin islands", "little st james", "saint thomas", "st thomas",
    "best regards", "kind regards", "sincerely", "forwarded message", "email address",
    "phone number", "mobile phone", "credit card", "wire transfer", "checking account",
    "savings account", "total balance", "beginning balance", "statement period"
}

STOP_REGEX = re.compile(
    r"^(Sent|Mon|Tue|Wed|Thu|Thur|Fri|Sat|Sun|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b|"
    r"\b(Statement|Account|Balance|Information|Disclosure|Locator|Calendar|Avenue|Street|Boulevard|Road|Floor|Suite|Room|Dept|Department|Section|Number|Page|Exhibit|Message|Subject|Regards|Confidential|Privileged|Baggage|Economy|Business Class|First Class|Acrobat|Windows|Microsoft|Apple|Google|Yahoo|Hotmail|Gmail)\b",
    re.IGNORECASE
)

FORCE_ORG = {
    "american express": "American Express",
    "centurion travel": "Centurion Travel",
    "statement. american express travel related services": "American Express Travel",
    "richard kahn hbrk associates inc": "HBRK Associates Inc",
    "deutsche bank": "Deutsche Bank",
    "private bank": "Private Bank",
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
    "rich kahn": "Richard Kahn",
    "kahn richard": "Richard Kahn",
    "groff lesley": "Lesley Groff",
    "indyke darren": "Darren Indyke",
    "darren k. indyke": "Darren Indyke",
    "ghislaine": "Ghislaine Maxwell",
    "maxwell ghislaine": "Ghislaine Maxwell",
}

def clean_entity(name, etype):
    n = re.sub(r"\s+", " ", name.strip().strip(".,;:-"))
    low = n.lower()
    if low in STOP_EXACT or STOP_REGEX.search(n):
        return None
    if len(n) < 4 or any(ch.isdigit() for ch in n):
        return None
    if low in FORCE_ORG:
        return (FORCE_ORG[low], "ORG", n)
    if low in ALIAS_TO_CANONICAL:
        return (ALIAS_TO_CANONICAL[low], "PERSON", n)
    # Require at least 2 words for PERSON so random single words don't pollute roster
    if etype == "PERSON" and len(n.split()) < 2:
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

print("2. Cleaning co_occurring_names in face_crossref...")
fc_rows = conn.execute("SELECT person_cluster, co_occurring_names FROM face_crossref WHERE co_occurring_names != ''").fetchall()
updates = []
for cid, co in fc_rows:
    cleaned = []
    for part in co.split(","):
        res = clean_entity(part, "PERSON")
        if res and res[1] == "PERSON" and res[0] not in cleaned:
            cleaned.append(res[0])
    updates.append((", ".join(cleaned[:6]), cid))
conn.executemany("UPDATE face_crossref SET co_occurring_names = ? WHERE person_cluster = ?", updates)
conn.commit()

print("\nTop 35 Refined Entities:")
for i, (k, v) in enumerate(rows_out[:35], 1):
    print(f"{i:2d}. {k:28s} | {v['type']:6s} | docs={v['docs']:,}")
conn.close()
