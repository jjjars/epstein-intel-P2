import time, sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import torch
import open_clip

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "master_evidence.db"
IMG_DIR = ROOT / "data" / "extracted_images"

SCENES = [
    ("AIRCRAFT_OR_JET", "a photograph of a private jet airplane, helicopter, aircraft cabin, or airport tarmac"),
    ("FINANCIAL_CHECK_OR_LEDGER", "a scanned bank check, wire transfer receipt, financial statement, or accounting ledger"),
    ("PROPERTY_OR_ESTATE", "a photograph of a luxury mansion, estate building, swimming pool, beach, or tropical island aerial"),
    ("ID_OR_PASSPORT", "a photograph of a passport, driver license, identification card, or visa document"),
    ("PORTRAIT_OR_GROUP", "a candid photograph of people, a portrait of a person, or a social gathering"),
    ("DOCUMENT_SCAN", "a scanned typed letter, legal filing, email printout, or text document page"),
]

def load_pil(pic_id):
    p = IMG_DIR / pic_id
    if not p.exists():
        return None
    try:
        return (pic_id, Image.open(p).convert("RGB"))
    except Exception:
        return None

def main():
    t0 = time.time()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[GPU-CLIP] Initializing ViT-B-32 on {device}...", flush=True)
    model, _, preprocess = open_clip.create_model_and_transforms("ViT-B-32", pretrained="openai", device=device)
    model.eval()
    tokenizer = open_clip.get_tokenizer("ViT-B-32")

    with torch.no_grad():
        txt_tokens = tokenizer([s[1] for s in SCENES]).to(device)
        txt_feats = model.encode_text(txt_tokens)
        txt_feats = txt_feats / txt_feats.norm(dim=-1, keepdim=True)

    conn = sqlite3.connect(DB, timeout=60)
    conn.execute("PRAGMA journal_mode=WAL;")
    # Prioritize all photos with detected faces + top 15,000 largest photo images
    rows = conn.execute("""
        SELECT picture_id, efta, clean_date, face_count FROM photo_gallery_cache
        ORDER BY face_count DESC, (width * height) DESC
        LIMIT 25000
    """).fetchall()
    conn.close()

    total = len(rows)
    print(f"[GPU-CLIP] Encoding {total:,} priority photos on RTX 4060...", flush=True)
    pic_ids = [r[0] for r in rows]
    efta_map = {r[0]: (r[1], r[2], r[3]) for r in rows}

    all_embs = []
    valid_pics = []
    scene_assignments = []
    batch_size = 32

    with ThreadPoolExecutor(max_workers=8) as pool:
        for start in range(0, total, batch_size):
            chunk = pic_ids[start:start + batch_size]
            loaded = [x for x in pool.map(load_pil, chunk) if x is not None]
            if not loaded:
                continue
            tensors = torch.stack([preprocess(im) for _, im in loaded]).to(device)
            with torch.no_grad(), torch.amp.autocast("cuda", enabled=(device == "cuda")):
                img_feats = model.encode_image(tensors)
                img_feats = img_feats / img_feats.norm(dim=-1, keepdim=True)
                logits = (100.0 * img_feats @ txt_feats.T).softmax(dim=-1)
                best_idx = logits.argmax(dim=-1).cpu().tolist()
                best_conf = logits.max(dim=-1).values.cpu().tolist()

            all_embs.append(img_feats.float().cpu())
            for (pid, _), s_i, conf in zip(loaded, best_idx, best_conf):
                valid_pics.append(pid)
                scene_assignments.append((SCENES[s_i][0], round(float(conf), 3), pid))

            done = min(start + batch_size, total)
            if done % 2560 == 0 or done == total:
                rate = done / max(time.time() - t0, 0.1)
                print(f"[GPU-CLIP] {done:,}/{total:,} ({done*100/total:.1f}%) | {rate:.1f} img/s", flush=True)

    emb_mat = torch.cat(all_embs, dim=0).to(device)
    print(f"[GPU-CLIP] Computing GPU cosine similarity matrix across {len(valid_pics):,} photos to find cross-document visual matches...", flush=True)

    dup_rows = []
    chunk_sz = 250
    for i in range(0, len(valid_pics), chunk_sz):
        sub = emb_mat[i:i + chunk_sz]
        sim = sub @ emb_mat.T
        vals, idxs = torch.topk(sim, k=6, dim=-1)
        vals = vals.cpu().tolist()
        idxs = idxs.cpu().tolist()
        for row_off, (v_list, idx_list) in enumerate(zip(vals, idxs)):
            src_idx = i + row_off
            src_pid = valid_pics[src_idx]
            src_efta, src_date, _ = efta_map[src_pid]
            for score, tgt_idx in zip(v_list[1:], idx_list[1:]):
                if 0.93 > score:
                    continue
                tgt_pid = valid_pics[tgt_idx]
                tgt_efta, tgt_date, _ = efta_map[tgt_pid]
                if src_efta != tgt_efta:
                    dup_rows.append((src_pid, src_efta, src_date, tgt_pid, tgt_efta, tgt_date, round(float(score), 4)))

    conn = sqlite3.connect(DB, timeout=60)
    conn.execute("PRAGMA journal_mode=WAL;")
    cols = [r[1] for r in conn.execute("PRAGMA table_info(photo_gallery_cache)")]
    if "visual_scene" not in cols:
        conn.execute("ALTER TABLE photo_gallery_cache ADD COLUMN visual_scene TEXT DEFAULT 'UNSCANNED';")
    if "scene_conf" not in cols:
        conn.execute("ALTER TABLE photo_gallery_cache ADD COLUMN scene_conf REAL DEFAULT 0.0;")

    conn.executemany("UPDATE photo_gallery_cache SET visual_scene = ?, scene_conf = ? WHERE picture_id = ?", scene_assignments)
    conn.executescript("""
    DROP TABLE IF EXISTS visual_duplicates;
    CREATE TABLE visual_duplicates (
        src_pic TEXT,
        src_efta TEXT,
        src_date TEXT,
        match_pic TEXT,
        match_efta TEXT,
        match_date TEXT,
        similarity REAL
    );
    CREATE INDEX idx_vd_src ON visual_duplicates(src_efta);
    CREATE INDEX idx_vd_match ON visual_duplicates(match_efta);
    CREATE INDEX idx_pg_scene ON photo_gallery_cache(visual_scene);
    """)
    conn.executemany("INSERT INTO visual_duplicates VALUES (?,?,?,?,?,?,?)", dup_rows)
    conn.commit()

    print("\n=== VISUAL SCENE BREAKDOWN ===")
    for r in conn.execute("SELECT visual_scene, COUNT(*) FROM photo_gallery_cache WHERE visual_scene != 'UNSCANNED' GROUP BY visual_scene ORDER BY COUNT(*) DESC"):
        print(" ", r)
    print(f"\n[GPU-CLIP] ALL DONE in {time.time()-t0:.1f}s! Cross-document visual matches found: {len(dup_rows):,}")
    conn.close()

if __name__ == "__main__":
    main()
