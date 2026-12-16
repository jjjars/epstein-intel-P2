import time, sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "master_evidence.db"
IMG_DIR = ROOT / "data" / "extracted_images"

def check_one(pic_id):
    p = IMG_DIR / pic_id
    if not p.exists():
        return (1, 1, pic_id)
    try:
        with Image.open(p) as im:
            g = im.convert("L").resize((32, 32))
            st = ImageStat.Stat(g)
            mean_v = st.mean[0]
            std_v = st.stddev[0]
            # Solid black redaction box or solid white blank page
            is_blk = 1 if (mean_v < 10.0 and std_v < 8.0) or (mean_v > 250.0 and std_v < 4.0) else 0
            return (0, is_blk, pic_id)
    except Exception:
        return (1, 1, pic_id)

t0 = time.time()
conn = sqlite3.connect(DB, timeout=60)
pics = [r[0] for r in conn.execute("SELECT picture_id FROM photo_gallery_cache").fetchall()]
conn.close()

corrupt = 0
black_cnt = 0
updates = []
with ThreadPoolExecutor(max_workers=12) as pool:
    for is_err, is_blk, pid in pool.map(check_one, pics, chunksize=500):
        corrupt += is_err
        black_cnt += is_blk
        updates.append((is_blk, pid))

conn = sqlite3.connect(DB, timeout=60)
conn.execute("PRAGMA journal_mode=WAL;")
cols = [r[1] for r in conn.execute("PRAGMA table_info(photo_gallery_cache)")]
if "is_black" not in cols:
    conn.execute("ALTER TABLE photo_gallery_cache ADD COLUMN is_black INTEGER DEFAULT 0;")
conn.executemany("UPDATE photo_gallery_cache SET is_black = ? WHERE picture_id = ?", updates)
conn.execute("CREATE INDEX IF NOT EXISTS idx_pg_black ON photo_gallery_cache(is_black);")
conn.commit()
conn.close()

print(f"AUDIT DONE in {time.time()-t0:.1f}s!")
print(f"  Total photos checked : {len(pics):,}")
print(f"  Corrupt/missing files: {corrupt:,}")
print(f"  Black/blank boxes    : {black_cnt:,}")
print(f"  Real visible photos  : {len(pics) - black_cnt:,}")
