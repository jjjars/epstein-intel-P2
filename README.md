# Epstein Intel (Phase 2) — Multi-Stage Ingestion, Indexing & GPU Vision Pipeline

Deterministic data-engineering, full-text indexing, graph construction, and GPU computer-vision pipeline for processing DOJ Epstein disclosures (DataSets 1–12), paired with lightweight local web viewers for querying the resulting SQLite/FTS5 corpus.

## Pipeline Architecture & Verified Scale

Every stage runs deterministically without LLMs in the ingestion loop:

1. **Stage 1 — Paginated Crawl & Persistent TLS Fetch (`download_batch2.py`, `fetch_from_urls.py`, `verify_and_repair.py`, `repair_54.py`)**
   - Bypasses the DOJ age-gate cookie (`justiceGovAgeVerified=true`), crawls paginated disclosure listings across DataSets 9–12, and deduplicates **1,366,290** PDF URLs.
   - Downloads files via a 10-worker keep-alive `HTTPSConnection` pool with `%PDF` header validation, atomic `.part` writes, `429`/`503` backoff, and automated auditing of the 54 zero-byte upstream placeholders.
2. **Stage 2 — Native PDF Extraction, OCR Recovery & FTS5 Indexing (`ingest_batch2.py`, `mirror_batch1_structures.py`)**
   - Parses native text and embedded images via PyMuPDF (`fitz`) into SQLite + FTS5 (`data/schema.sql`), completing Pass 1 in `38,843.8s`.
   - Indexed **1,366,236** unique documents, **101,574,990** text lines (`line_index`), and **2,688,883** extracted PNG images (`picture_index`), plus **27** multi-angle 300-DPI OCR recoveries.
3. **Stage 3 — Entity Normalization, Email Graphs & Redaction Audits (`refine_entities.py`, `build_email_graph_fast.py`, `detect_redactions.py`, `audit_black_fast.py`)**
   - Resolves and logs **8,319,990** entity mentions (`entities_timeline`), constructs sender/recipient email co-occurrence graphs, and scans pages for vector black-box redactions and blank/corrupt image frames.
4. **Stage 4 — GPU Face Clustering & Semantic Cross-Ties (`cluster_faces_gpu.py`, `gpu_clip_crosstie.py`)**
   - Extracts 512-d face embeddings using InsightFace (`buffalo_l`) and clusters recurring individuals via Agglomerative Clustering (**15,352** faces grouped into **1,882** recurring clusters).
   - Runs OpenCLIP (`ViT-B-32`) visual-semantic tagging across extracted images to link visual scenes to document records.

## Configuration & Storage Layout

Because GitHub limits individual files to 100 MB, multi-gigabyte local artifacts are excluded via `.gitignore` while `data/schema.sql` and all deterministic audit reports in `data/reports/` are versioned in full.

Copy `.env.example` to `.env` to point the pipeline or web apps to external drives without modifying code:

```bash
cp .env.example .env
```

Supported environment placeholders:
- `EPSTEIN_DATA_DIR` (default: `./data`)
- `EPSTEIN_DB_PATH` (default: `./data/master_evidence.db`)
- `EPSTEIN_ARCHIVE_DIR` (default: `./archive`)
- `EPSTEIN_EXTRACTED_IMGS_DIR` (default: `./data/extracted_images`)

## Quickstart & Local Investigation UI

Install dependencies and launch the local investigation servers (`leverage_board.py` on port `8515` and `reader_app.py` on port `8516`):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
bash START_ALL.sh
```

## Interface Previews

### Evidence Board (`leverage_board.py` — Port 8515)
![Evidence Board](docs/evidence_board.png)
