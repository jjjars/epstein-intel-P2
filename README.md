# Epstein Intel (Phase 2) — Ingestion Pipeline, GPU Vision & Investigation Suite

This repository contains the **complete source code, database schema, GPU clustering scripts, web applications, and deterministic audit reports** used to process DOJ Epstein disclosures (DataSets 1–12).

> **Note on Large Data Files:** Because GitHub limits individual files to 100 MB, the raw PDFs, extracted image corpus, and multi-gigabyte SQLite database remain on local storage and are excluded via `.gitignore`. All scripts and `data/schema.sql` needed to reproduce the full database are included here.

## What Is Included in This Repo
- **Web Applications:** `leverage_board.py` (Evidence Board, Port `8515`), `leverage_board_ai.py`, `reader_app.py` (Archive Reader, Port `8516`), and `START_ALL.sh`
- **Pipeline & GPU Scripts (`archive_scripts/`):**
  - *Harvest & Repair:* `download_batch2.py`, `fetch_from_urls.py`, `verify_and_repair.py`, `repair_54.py`
  - *Indexing & Graphs:* `ingest_batch2.py`, `refine_entities.py`, `mirror_batch1_structures.py`, `build_email_graph_fast.py`, `build_email_graph_3sec.py`
  - *GPU Vision & Vectors:* `cluster_faces_gpu.py` (InsightFace `buffalo_l`), `gpu_clip_crosstie.py` (OpenCLIP `ViT-B-32`), `audit_black_fast.py`
- **Database Schema & Reports (`data/`):** `data/schema.sql` and all 5 generated reports in `data/reports/` (`FINAL_COMPLETE_AUDIT.md`, `MASTER_INVESTIGATION_INDEX.md`, `DEEP_HARVEST_SUMMARY.md`, `FACE_CLUSTER_REPORT.md`, `DOJ_MISSING_OR_ZERO_PAGE.txt`)

## Excluded Local-Only Assets (`.gitignore`)
- `data/master_evidence.db` (16 GB SQLite + FTS5 index across 1,366,236 documents)
- `data/extracted_images/` (2,688,883 extracted PNGs)
- `data/face_embeddings.npz` (28 MB InsightFace 512-d vector matrix)
- `archive/` (symlink to raw PDF archive on `/mnt/hdd2`)
- `archive_scripts/DataSet_*_urls.txt` (raw URL scrape lists)
