import os, time, sqlite3
from pathlib import Path
from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "master_evidence.db"
IMG_DIR = ROOT / "data" / "extracted_images"

t0 = time.time()
conn = sqlite3.connect(DB, timeout=60)
pics = [r[0] for r in conn.execute("SELECT picture_id FROM photo_gallery_cache").fetchall()]
conn.close()

corrupt = 0
black_cnt = 0
updates = []
for pid in pics:
    p = IMG_DIR / pid
    try:
        sz = os.stat(p).st_size
    except OSError:
        corrupt += 1
        updates.append((1, pid))
        continue
    # Real photos are > 8KB; solid-black redaction boxes compress to < 8KB
    if sz > 8192:
        updates.append((0, pid))
        continue
    try:
        with Image.open(p) as im:
            g = im.convert("L").resize((16, 16))
            st = ImageStat.Stat(g)
            is_blk = 1 if (st.mean[0] < 12.0 and st.stddev[0] < 10.0) or (st.mean[0] > 248.0 and st.stddev[0] < 5.0) else 0
            black_cnt += is_blk
            updates.append((is_blk, pid))
    except Exception:
        corrupt += 1
        updates.append((1, pid))

conn = sqlite3.connect(DB, timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")
cols = [r[1] for r in conn.execute("PRAGMA table_info(photo_gallery_cache)")]
if "is_black" not in cols:
    conn.execute("ALTER TABLE photo_gallery_cache ADD COLUMN is_black INTEGER DEFAULT 0;")
conn.executemany("UPDATE photo_gallery_cache SET is_black = ? WHERE picture_id = ?", updates)
conn.execute("CREATE INDEX IF NOT EXISTS idx_pg_black ON photo_gallery_cache(is_black);")
conn.commit()
conn.close()

print(f"FAST AUDIT DONE in {time.time()-t0:.1f}s!")
print(f"  Total photos checked : {len(pics):,}")
print(f"  Corrupt/missing files: {corrupt:,}")
print(f"  Black/blank boxes    : {black_cnt:,}")
print(f"  Real visible photos  : {len(pics) - black_cnt - corrupt:,}")
