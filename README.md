# Epstein Intel (Phase 2) — End-to-End Ingestion, GPU Vision & Investigation Suite

Complete deterministic ingestion, GPU vector clustering, and interactive analysis suite for DOJ Epstein disclosures (DataSets 1–12: **1,366,236** documents, **101.57M** indexed lines, **2,688,883** extracted images, **8,319,990** entity records, and **15,352** GPU-clustered faces).

## Pipeline Stages (`archive_scripts/`)
1. **Stage 1 — URL Discovery & Harvesting:** `download_batch2.py`, `fetch_from_urls.py`, `verify_and_repair.py`, `repair_54.py`
2. **Stage 2 — Text, Entity, Financial & Image Indexing:** `ingest_batch2.py`, `refine_entities.py`, `mirror_batch1_structures.py` (Schema in `data/schema.sql`)
3. **Stage 3 — Communication Graph & Reports:** `build_email_graph_fast.py`, `build_email_graph_3sec.py`, `generate_batch2_reports.py` (Outputs in `data/reports/`)
4. **Stage 4 — GPU Face & CLIP Vector Cross-Tie:** `cluster_faces_gpu.py` (InsightFace `buffalo_l`), `gpu_clip_crosstie.py` (OpenCLIP `ViT-B-32`), `audit_black_fast.py`
5. **Stage 5 — Interactive Board & Reader Apps:** `leverage_board.py` (Port `8515`), `leverage_board_ai.py`, `reader_app.py` (Port `8516`), launched via `./START_ALL.sh`
# epstein-intel-P2
