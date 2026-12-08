from pathlib import Path

p = Path("leverage_board.py")
s = p.read_text()

old_bar = '''<label style="color:#e2e8f0;font-size:0.9rem;display:flex;align-items:center;gap:5px;cursor:pointer">
      <input type="checkbox" id="pv-faces" onchange="pvPage=0; loadPhotoVault()"> Only Photos With Faces (15,352)
    </label>'''

new_bar = '''<label style="color:#e2e8f0;font-size:0.9rem;display:flex;align-items:center;gap:5px;cursor:pointer">
      <input type="checkbox" id="pv-hide-black" checked onchange="pvPage=0; loadPhotoVault()"> Hide Black/Redacted Boxes
    </label>
    <label style="color:#e2e8f0;font-size:0.9rem;display:flex;align-items:center;gap:5px;cursor:pointer">
      <input type="checkbox" id="pv-faces" onchange="pvPage=0; loadPhotoVault()"> Only Faces (15,352)
    </label>'''

if old_bar in s:
    s = s.replace(old_bar, new_bar)

s = s.replace(
    'const res = await fetch(`/api/photo_vault?year=${encodeURIComponent(yr)}&faces=${facesOnly}&page=${pvPage}`);',
    'const hb = document.getElementById("pv-hide-black").checked ? 1 : 0;\n  const res = await fetch(`/api/photo_vault?year=${encodeURIComponent(yr)}&hide_black=${hb}&faces=${facesOnly}&page=${pvPage}`);'
)

old_sql = '''            yr = qs.get("year", ["ALL"])[0]
            faces = int(qs.get("faces", ["0"])[0])
            pg = max(0, int(qs.get("page", ["0"])[0]))
            conn = get_db()
            where, params = [], []
            if yr != "ALL":
                where.append("clean_year = ?"); params.append(yr)
            if faces:
                where.append("face_count > 0")'''

new_sql = '''            yr = qs.get("year", ["ALL"])[0]
            hb = int(qs.get("hide_black", ["1"])[0])
            faces = int(qs.get("faces", ["0"])[0])
            pg = max(0, int(qs.get("page", ["0"])[0]))
            conn = get_db()
            cols = [r[1] for r in conn.execute("PRAGMA table_info(photo_gallery_cache)")]
            where, params = [], []
            if yr != "ALL":
                where.append("clean_year = ?"); params.append(yr)
            if hb and "is_black" in cols:
                where.append("is_black = 0")
            if faces:
                where.append("face_count > 0")'''

if old_sql in s:
    s = s.replace(old_sql, new_sql)
p.write_text(s)
print("HIDE_BLACK_FILTER_OK")
