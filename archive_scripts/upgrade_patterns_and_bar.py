import re, json, sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
conn = sqlite3.connect(ROOT / "data" / "master_evidence.db", timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")

print("1. Computing Zero-LLM Pattern Tables (Real Wires + Shared Bridges + Topic Radar)...")
conn.executescript("""
DROP TABLE IF EXISTS topic_radar_cache;
CREATE TABLE topic_radar_cache AS
SELECT doc_type, COUNT(*) as total
FROM master_catalog
WHERE doc_type NOT IN ('NEWS_DIGEST', 'PHOTO_OR_GARBLED_OCR')
GROUP BY doc_type
ORDER BY total DESC;

DROP TABLE IF EXISTS pattern_bridges_cache;
CREATE TABLE pattern_bridges_cache AS
SELECT e.efta, COUNT(DISTINCT c.name) as key_people, GROUP_CONCAT(DISTINCT c.name) as names
FROM entities_timeline e
JOIN top_entities_cache c ON e.name = c.name AND c.entity_type = 'PERSON'
WHERE c.name != 'Jeffrey Epstein'
GROUP BY e.efta
HAVING key_people >= 3
ORDER BY key_people DESC
LIMIT 100;
""")
conn.commit()

real_wires = [r[0] for r in conn.execute("""
    SELECT mt.efta FROM money_traces mt
    JOIN master_catalog m ON mt.efta = m.efta
    WHERE mt.amount BETWEEN 5000 AND 500000000
      AND mt.amount_str LIKE '$%'
      AND m.char_len BETWEEN 500 AND 30000
    GROUP BY mt.efta
    ORDER BY MAX(mt.amount) DESC
    LIMIT 8
""").fetchall()]

flight_travel = [r[0] for r in conn.execute("""
    SELECT efta FROM master_catalog
    WHERE doc_type IN ('AVIATION_FLIGHT', 'AVIATION_ASSET', 'TRAVEL_HOTEL_RECEIPT')
      AND char_len BETWEEN 500 AND 25000
    ORDER BY char_len DESC
    LIMIT 8
""").fetchall()]

bridges = [r[0] for r in conn.execute("SELECT efta FROM pattern_bridges_cache LIMIT 8").fetchall()]
conn.close()

p = Path("leverage_board.py")
s = p.read_text()

# Fix get_topic_radar so it reads topic_radar_cache instantaneously
s = re.sub(
    r'def get_topic_radar\(\):.*?return cats',
    '''def get_topic_radar():
    conn = get_db()
    rows = conn.execute("SELECT doc_type, total FROM topic_radar_cache ORDER BY total DESC").fetchall()
    conn.close()
    return [{"cat": r["doc_type"], "total": r["total"], "reviewed": 0} for r in rows]''',
    s, flags=re.DOTALL
)

# Update presets with real wires, flight/travel, and zero-LLM shared bridges
s = re.sub(
    r'presets\s*=\s*\{.*?\n    \}',
    f'''presets = {{
        "angara": {json.dumps(real_wires)},
        "aviation": {json.dumps(flight_travel)},
        "audit_top": {json.dumps(bridges)},
        "media": {json.dumps(flight_travel)},
    }}''',
    s, flags=re.DOTALL
)

# Clean up top header button labels so every button is clear and relevant
s = s.replace('>TOPIC RADAR<', '>DOC TYPES<')
s = s.replace('>NAME ROSTER<', '>TOP PEOPLE<')
s = s.replace('>ANGARA/UBS<', '>REAL WIRES<')
s = s.replace('>AVIATION<', '>FLIGHT & TRAVEL<')
s = s.replace('>OUTLIERS<', '>SHARED BRIDGES<')
s = s.replace('>300DPI RECOVERED<', '>OCR RECOVERED<')
s = s.replace('<button class="red" onclick="loadMission(\'removed\')">REMOVED (54)</button>', '')

p.write_text(s)
print("PATTERNS_AND_HEADER_OK | Real wires:", real_wires[:3], "| Bridges:", bridges[:3])
