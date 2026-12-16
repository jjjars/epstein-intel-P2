from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
s = (ROOT / "leverage_board.py").read_text()

s = s.replace('>TOPIC RADAR<', '>DOC TYPES<').replace('>NAME ROSTER<', '>TOP PEOPLE<')
s = s.replace('>ANGARA/UBS<', '>REAL WIRES<').replace('>AVIATION<', '>FLIGHT & TRAVEL<')
s = s.replace('>OUTLIERS<', '>SHARED BRIDGES<').replace('>300DPI RECOVERED<', '>OCR RECOVERED<')
s = s.replace('<button class="red" onclick="loadMission(\'removed\')">REMOVED (41)</button>', '')
s = s.replace("font-size: 0.88rem; line-height: 1.5; color: #cbd5e1;", "font-size: 1.02rem; line-height: 1.65; color: #f1f5f9;")
s = s.replace("width: 510px;", "width: 560px;")
s = s.replace(
    '<input type="text" id="nameFilter" style="width:100%" placeholder="Filter names..." oninput="renderNameList()">',
    '<div style="display:flex;gap:4px"><button style="flex:1;padding:4px" onclick="setNameType(\'ALL\')">ALL</button><button style="flex:1;padding:4px" class="green" onclick="setNameType(\'PERSON\')">PEOPLE</button><button style="flex:1;padding:4px" class="amber" onclick="setNameType(\'ORG\')">ORGS</button></div><input type="text" id="nameFilter" style="width:100%" placeholder="Filter names..." oninput="renderNameList()">'
)
s = s.replace(
    '<div id="lb-caption" style="color:#e2e8f0;margin-top:6px;font-size:0.95rem">Use ← / → Arrow Keys to flip pages | Click outside to close</div>',
    '<div style="display:flex;gap:8px;margin-top:8px;align-items:center"><button onclick="rotateImg(-90)">↺ Rotate Left (↓)</button><button onclick="rotateImg(90)">↻ Rotate Right (↑)</button><button onclick="rotateImg(180)">⇅ 180°</button><button onclick="zoomImg(0.25)">🔍+ Zoom In (+)</button><button onclick="zoomImg(-0.25)">🔍- Zoom Out (-)</button><button onclick="resetView()">Reset (0)</button><span id="lb-caption" style="color:#e2e8f0;font-size:0.92rem;margin-left:6px">←/→ Page | ↑/↓ Rotate | +/- or Wheel Zoom | Drag Pan</span></div>'
)

extra_js = """
let currentRot = 0, currentZoom = 1, panX = 0, panY = 0, isPanning = false, startPanX = 0, startPanY = 0, nameTypeFilter = 'ALL';
function setNameType(t) { nameTypeFilter = t; renderNameList(); }
function applyLbTransform() {
  const lb = document.getElementById('lb-img');
  if (!lb) return;
  lb.style.transform = `translate(${panX}px, ${panY}px) scale(${currentZoom}) rotate(${currentRot}deg)`;
  lb.style.maxHeight = (currentRot % 180 !== 0) ? '58vh' : '70vh';
  lb.style.cursor = currentZoom > 1 ? 'grab' : 'default';
}
function rotateImg(deg) { currentRot = (currentRot + deg + 360) % 360; applyLbTransform(); document.querySelectorAll('.page-card img').forEach(img => { img.style.transform = `rotate(${currentRot}deg)`; }); }
function zoomImg(delta) { currentZoom = Math.min(5, Math.max(0.5, +(currentZoom + delta).toFixed(2))); if (currentZoom <= 1) { panX = 0; panY = 0; } applyLbTransform(); }
function resetView() { currentRot = 0; currentZoom = 1; panX = 0; panY = 0; applyLbTransform(); document.querySelectorAll('.page-card img').forEach(img => { img.style.transform = ''; }); }
const lbEl = document.getElementById('lb-img');
if (lbEl) {
  lbEl.addEventListener('wheel', e => { e.preventDefault(); zoomImg(e.deltaY < 0 ? 0.2 : -0.2); }, { passive: false });
  lbEl.addEventListener('mousedown', e => { if (currentZoom > 1) { e.preventDefault(); isPanning = true; startPanX = e.clientX - panX; startPanY = e.clientY - panY; } });
  window.addEventListener('mousemove', e => { if (isPanning) { panX = e.clientX - startPanX; panY = e.clientY - startPanY; applyLbTransform(); } });
  window.addEventListener('mouseup', () => { isPanning = false; });
}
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
  else if (lbOpen && (e.key === '+' || e.key === '=')) { e.preventDefault(); zoomImg(0.25); }
  else if (lbOpen && (e.key === '-' || e.key === '_')) { e.preventDefault(); zoomImg(-0.25); }
  else if (lbOpen && e.key === '0') { e.preventDefault(); resetView(); }
}, true);
"""
s = s.replace("</script>\n</body>", extra_js + "\n</script>\n</body>")
(ROOT / "leverage_board.py").write_text(s)
print("PART2_OK")
