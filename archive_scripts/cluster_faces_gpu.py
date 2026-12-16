import os, sys, json, time, sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from sklearn.cluster import AgglomerativeClustering
from insightface.app import FaceAnalysis

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "master_evidence.db"
IMG_DIR = ROOT / "data" / "extracted_images"
EMB_OUT = ROOT / "data" / "face_embeddings.npz"

def load_img(row):
    pic_id, efta = row
    p = IMG_DIR / pic_id
    if not p.exists():
        return None
    img = cv2.imread(str(p))
    if img is None:
        return None
    h, w = img.shape[:2]
    if max(h, w) > 1280:
        scale = 1280.0 / max(h, w)
        img = cv2.resize(img, (int(w * scale), int(h * scale)))
    return (pic_id, efta, img)

def main():
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH, timeout=60)
    conn.execute("PRAGMA journal_mode=WAL;")
    rows = conn.execute("""
        SELECT picture_id, efta FROM picture_index
        WHERE category = 'PHOTO_OR_GARBLED_OCR' AND width >= 120 AND height >= 120
    """).fetchall()
    conn.close()
    total = len(rows)
    print(f"[GPU-FACES] Loaded {total:,} candidate photo records.", flush=True)

    app = FaceAnalysis(name="buffalo_l", providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    app.prepare(ctx_id=0, det_size=(640, 640))

    records = []
    embeddings = []
    batch_size = 64

    with ThreadPoolExecutor(max_workers=8) as pool:
        for start in range(0, total, batch_size):
            batch_rows = rows[start:start + batch_size]
            loaded = [x for x in pool.map(load_img, batch_rows) if x is not None]
            for pic_id, efta, img in loaded:
                faces = app.get(img)
                for idx, f in enumerate(faces):
                    score = float(f.det_score)
                    if 0.62 > score:
                        continue
                    emb = f.normed_embedding
                    if emb is None:
                        continue
                    bbox = [round(float(v), 1) for v in f.bbox.tolist()]
                    age = int(getattr(f, "age", 0) or 0)
                    g_val = getattr(f, "gender", None)
                    gender = "M" if g_val == 1 else ("F" if g_val == 0 else "?")
                    face_id = f"{pic_id}_f{idx:02d}"
                    records.append((face_id, efta, pic_id, round(score, 4), age, gender, json.dumps(bbox)))
                    embeddings.append(emb.astype(np.float32))

            done = min(start + batch_size, total)
            if done % 2048 == 0 or done == total:
                elapsed = max(time.time() - t0, 0.1)
                rate = done / elapsed
                eta_m = (total - done) / max(rate, 0.1) / 60.0
                print(f"[GPU-FACES] {done:,}/{total:,} ({done*100/total:.1f}%) | Faces: {len(records):,} | {rate:.1f} img/s | ETA: {eta_m:.1f}m", flush=True)

    print(f"[GPU-FACES] Detection complete: {len(records):,} high-confidence faces in {time.time()-t0:.1f}s.", flush=True)
    if not records:
        return

    emb_mat = np.vstack(embeddings)
    np.savez_compressed(EMB_OUT, embeddings=emb_mat, face_ids=np.array([r[0] for r in records]))

    print("[GPU-FACES] Clustering face embeddings (cosine threshold 0.45)...", flush=True)
    # Chunked clustering if very large, or direct AgglomerativeClustering up to 45k faces
    n_faces = len(records)
    if n_faces > 45000:
        from sklearn.cluster import MiniBatchKMeans
        k = max(200, n_faces // 12)
        labels = MiniBatchKMeans(n_clusters=k, random_state=42, batch_size=2048).fit_predict(emb_mat)
    else:
        clustering = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average", distance_threshold=0.45)
        labels = clustering.fit_predict(emb_mat)

    # Order clusters by frequency (person_000 = most frequent)
    counts = {}
    for lbl in labels:
        counts[int(lbl)] = counts.get(int(lbl), 0) + 1
    ranked = sorted(counts.keys(), key=lambda k: counts[k], reverse=True)
    lbl_map = {old: f"person_{i:03d}" for i, old in enumerate(ranked)}

    conn = sqlite3.connect(DB_PATH, timeout=60)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("DELETE FROM face_index;")
    conn.execute("DELETE FROM face_crossref;")

    face_rows = []
    cluster_buckets = {}
    for rec, lbl in zip(records, labels):
        cid = lbl_map[int(lbl)]
        face_rows.append((*rec, cid))
        cluster_buckets.setdefault(cid, []).append(rec)

    conn.executemany(
        "INSERT INTO face_index (face_id, efta, source_image, det_score, age_est, gender_est, bbox, person_cluster) VALUES (?,?,?,?,?,?,?,?)",
        face_rows
    )

    cross_rows = []
    for cid, items in cluster_buckets.items():
        if 2 > len(items):
            continue
        eftas = sorted(list({x[1] for x in items}))
        avg_age = sum(x[4] for x in items) / len(items)
        m_cnt = sum(1 for x in items if x[5] == "M")
        f_cnt = sum(1 for x in items if x[5] == "F")
        gender = "M" if m_cnt >= f_cnt else "F"
        sample_eftas = eftas[:25]
        placeholders = ",".join("?" for _ in sample_eftas)
        co_names = [r[0] for r in conn.execute(
            f"SELECT name FROM entities_timeline WHERE efta IN ({placeholders}) AND entity_type='PERSON' AND length(name) > 3 GROUP BY name ORDER BY SUM(mentions) DESC LIMIT 8",
            sample_eftas
        ).fetchall()]
        cross_rows.append((
            cid, len(items), len(eftas), round(avg_age, 1), gender,
            ", ".join(co_names), ";".join(eftas[:100]),
            f"Detected {len(items)} times across {len(eftas)} documents."
        ))

    conn.executemany(
        "INSERT INTO face_crossref (person_cluster, appearances, unique_docs, avg_age_est, gender_est, co_occurring_names, all_eftas, text_context) VALUES (?,?,?,?,?,?,?,?)",
        cross_rows
    )
    conn.commit()
    conn.close()
    print(f"[GPU-FACES] ALL DONE! {len(face_rows):,} faces -> {len(cross_rows):,} recurring person clusters saved to master_evidence.db!", flush=True)

if __name__ == "__main__":
    main()
