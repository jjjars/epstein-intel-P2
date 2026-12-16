from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
s = (ROOT / "leverage_board.py").read_text()

s = s.replace(
    '<button class="purple" onclick="loadMission(\'faces\')">FACE CLUSTERS</button>',
    '<button class="purple" onclick="togglePhotoVault()">PHOTO VAULT (205K)</button>\n  <button class="purple" onclick="loadMission(\'faces\')">FACE CLUSTERS</button>'
)

vault_html = """
<div id="photo-vault" style="display:none;position:fixed;inset:52px 0 0 0;background:#070b12;z-index:500;flex-direction:column;padding:14px;gap:10px">
  <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:#0d1524;padding:10px 14px;border:1px solid #38bdf8;border-radius:6px">
    <strong style="color:#38bdf8;font-size:1.05rem">📷 BATCH 2 PHOTO VAULT (205,754 PHOTOS)</strong>
    <select id="pv-year" onchange="pvPage=0; loadPhotoVault()"><option value="ALL">ALL YEARS (1990–2026 + UNDATED)</option></select>
    <label style="color:#e2e8f0;font-size:0.9rem;display:flex;align-items:center;gap:5px;cursor:pointer">
      <input type="checkbox" id="pv-faces" onchange="pvPage=0; loadPhotoVault()"> Only Photos With Faces (15,352)
    </label>
    <span id="pv-stats" style="color:#fbbf24;font-size:0.9rem;font-weight:700"></span>
    <div style="margin-left:auto;display:flex;gap:6px">
      <button onclick="if(pvPage>0){pvPage--;loadPhotoVault();}">◀ Prev 60</button>
      <button onclick="pvPage++;loadPhotoVault();">Next 60 ▶</button>
      <button class="red" onclick="togglePhotoVault()">✕ Close Vault</button>
    </div>
  </div>
  <div id="pv-grid" style="flex:1;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:10px;padding:4px"></div>
</div>
<script>
let pvPage = 0, pvYearsLoaded = false;
function togglePhotoVault() {
  const el = document.getElementById('photo-vault');
  const opening = el.style.display !== 'flex';
  el.style.display = opening ? 'flex' : 'none';
  if (opening) loadPhotoVault();
}
async function loadPhotoVault() {
  const yr = document.getElementById('pv-year').value;
  const facesOnly = document.getElementById('pv-faces').checked ? 1 : 0;
  const res = await fetch(`/api/photo_vault?year=${encodeURIComponent(yr)}&faces=${facesOnly}&page=${pvPage}`);
  const data = await res.json();
  if (!pvYearsLoaded && data.years) {
    const sel = document.getElementById('pv-year');
    data.years.forEach(y => {
      const opt = document.createElement('option');
      opt.value = y.year;
      opt.textContent = `${y.year} (${y.cnt.toLocaleString()} photos)`;
      sel.appendChild(opt);
    });
    pvYearsLoaded = true;
  }
  document.getElementById('pv-stats').textContent = `Showing ${data.items.length} of ${data.total.toLocaleString()} photos (Page ${pvPage + 1})`;
  document.getElementById('pv-grid').innerHTML = data.items.map(it => `
    <div style="background:#0f172a;border:1px solid ${it.faces > 0 ? '#a855f7' : '#1e293b'};border-radius:6px;padding:6px;display:flex;flex-direction:column;gap:4px">
      <img src="/api/raw_img?id=${encodeURIComponent(it.pic)}" loading="lazy" onclick="openRawPhoto('${it.pic}','${it.efta}',${it.page})" style="width:100%;height:165px;object-fit:cover;border-radius:4px;cursor:zoom-in;background:#020617">
      <div style="display:flex;justify-content:space-between;font-size:0.78rem;color:#94a3b8">
        <span style="color:#38bdf8;font-weight:700">${it.efta}</span>
        <span style="color:#fbbf24">${it.date}</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.75rem">
        <span style="color:${it.faces > 0 ? '#d8b4fe' : '#64748b'}">${it.faces > 0 ? '👤 ' + it.faces + ' face(s)' : 'No faces'}</span>
        <button style="padding:2px 6px;font-size:0.74rem" onclick="togglePhotoVault(); document.getElementById('q').value='${it.efta}'; runSearch();">PIN DOC</button>
      </div>
    </div>
  `).join('');
}
function openRawPhoto(pic, efta, page) {
  resetView();
  document.getElementById('lb-img').src = '/api/raw_img?id=' + encodeURIComponent(pic);
  document.getElementById('lb-strip').innerHTML = '';
  document.getElementById('lightbox').style.display = 'flex';
}
</script>
</body>"""

s = s.replace("</body>", vault_html)

api_hook = 'elif parsed.path == "/api/preset":'
new_routes = '''elif parsed.path == "/api/raw_img":
            pic = parse_qs(parsed.query).get("id", [""])[0]
            fp = RESEARCH / "extracted_images" / Path(pic).name
            if fp.exists():
                data = fp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(404)
            return
        elif parsed.path == "/api/photo_vault":
            qs = parse_qs(parsed.query)
            yr = qs.get("year", ["ALL"])[0]
            faces = int(qs.get("faces", ["0"])[0])
            pg = max(0, int(qs.get("page", ["0"])[0]))
            conn = get_db()
            where, params = [], []
            if yr != "ALL":
                where.append("clean_year = ?"); params.append(yr)
            if faces:
                where.append("face_count > 0")
            w_sql = ("WHERE " + " AND ".join(where)) if where else ""
            total = conn.execute(f"SELECT COUNT(*) FROM photo_gallery_cache {w_sql}", params).fetchone()[0]
            items = conn.execute(
                f"SELECT picture_id, efta, page_num, clean_date, face_count FROM photo_gallery_cache {w_sql} ORDER BY clean_date DESC, picture_id LIMIT 60 OFFSET ?",
                (*params, pg * 60)
            ).fetchall()
            years = conn.execute("SELECT clean_year as year, COUNT(*) as cnt FROM photo_gallery_cache GROUP BY clean_year ORDER BY clean_year DESC").fetchall()
            conn.close()
            payload = json.dumps({
                "total": total,
                "years": [{"year": r["year"], "cnt": r["cnt"]} for r in years],
                "items": [{"pic": r["picture_id"], "efta": r["efta"], "page": r["page_num"], "date": r["clean_date"], "faces": r["face_count"]} for r in items]
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        elif parsed.path == "/api/preset":'''

assert api_hook in s, "api_hook not found"
s = s.replace(api_hook, new_routes)
(ROOT / "leverage_board.py").write_text(s)
print("PHOTO_VAULT_UI_OK")
