CREATE TABLE IF NOT EXISTS "email_graph" (
"efta" TEXT,
  "date" TEXT,
  "from" TEXT,
  "to" TEXT,
  "cc" TEXT,
  "subject" TEXT,
  "addresses" TEXT
);
CREATE TABLE IF NOT EXISTS "money_traces" (
"efta" TEXT,
  "amount" REAL,
  "amount_str" TEXT,
  "nearest_date" TEXT,
  "context" TEXT
);
CREATE TABLE IF NOT EXISTS "orig_vs_repl_diffs" (
"efta" TEXT,
  "orig_len" INTEGER,
  "repl_len" INTEGER,
  "char_diff" INTEGER,
  "orig_path" TEXT,
  "repl_path" TEXT
);
CREATE TABLE IF NOT EXISTS "face_index" (
"face_id" TEXT,
  "efta" TEXT,
  "source_image" TEXT,
  "det_score" REAL,
  "age_est" INTEGER,
  "gender_est" TEXT,
  "bbox" TEXT,
  "person_cluster" TEXT
);
CREATE TABLE IF NOT EXISTS "face_crossref" (
"person_cluster" TEXT,
  "appearances" INTEGER,
  "unique_docs" INTEGER,
  "avg_age_est" REAL,
  "gender_est" TEXT,
  "co_occurring_names" TEXT,
  "all_eftas" TEXT,
  "text_context" TEXT
);
CREATE TABLE IF NOT EXISTS "page_citations" (
"doc_efta" TEXT,
  "page_num" INTEGER,
  "page_efta" TEXT,
  "snippet" TEXT
);
CREATE TABLE IF NOT EXISTS "entities_timeline"(
  efta TEXT,
  source_ver TEXT,
  entity_type TEXT,
  name,
  mentions,
  max_conf,
  dates
);
CREATE INDEX idx_ent_efta ON entities_timeline(efta);
CREATE INDEX idx_ent_name ON entities_timeline(name);
CREATE INDEX idx_money_efta ON money_traces(efta);
CREATE INDEX idx_email_efta ON email_graph(efta);
CREATE INDEX idx_face_efta ON face_index(efta);
CREATE INDEX idx_face_cluster ON face_index(person_cluster);
CREATE INDEX idx_page_efta ON page_citations(doc_efta);
CREATE TABLE IF NOT EXISTS "master_catalog" (
"efta" TEXT,
  "doc_type" TEXT,
  "char_len" INTEGER,
  "path" TEXT,
  "sub_category" TEXT
);
CREATE INDEX idx_cat_sub ON master_catalog(sub_category);
CREATE VIRTUAL TABLE line_index USING fts5(
    efta UNINDEXED,
    page_efta UNINDEXED,
    page_num UNINDEXED,
    line_num UNINDEXED,
    text
)
/* line_index(efta,page_efta,page_num,line_num,text) */;
CREATE TABLE IF NOT EXISTS 'line_index_data'(id INTEGER PRIMARY KEY, block BLOB);
CREATE TABLE IF NOT EXISTS 'line_index_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS 'line_index_content'(id INTEGER PRIMARY KEY, c0, c1, c2, c3, c4);
CREATE TABLE IF NOT EXISTS 'line_index_docsize'(id INTEGER PRIMARY KEY, sz BLOB);
CREATE TABLE IF NOT EXISTS 'line_index_config'(k PRIMARY KEY, v) WITHOUT ROWID;
CREATE TABLE picture_index (
    picture_id TEXT PRIMARY KEY,
    efta TEXT,
    page_num INTEGER,
    img_idx INTEGER,
    width INTEGER,
    height INTEGER,
    category TEXT
);
CREATE TABLE ocr_verified_recoveries (
    efta TEXT PRIMARY KEY,
    method TEXT,
    rotation INTEGER,
    char_count INTEGER,
    recovered_text TEXT,
    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE redactions (
    efta TEXT,
    page_num INTEGER,
    box_count INTEGER,
    redacted_pct REAL,
    method TEXT,
    PRIMARY KEY (efta, page_num)
);
CREATE INDEX idx_redact_pct ON redactions(redacted_pct DESC);
CREATE INDEX idx_mc_doctype ON master_catalog(doc_type);
CREATE INDEX idx_pi_efta ON picture_index(efta);
CREATE INDEX idx_pi_cat ON picture_index(category);
CREATE INDEX idx_fi_cluster ON face_index(person_cluster);
CREATE INDEX idx_fi_efta ON face_index(efta);
CREATE INDEX idx_et_efta ON entities_timeline(efta);
CREATE INDEX idx_et_name ON entities_timeline(name);
CREATE INDEX idx_mt_efta ON money_traces(efta);
CREATE INDEX idx_ocr_char ON ocr_verified_recoveries(char_count DESC);
CREATE INDEX idx_mc_efta ON master_catalog(efta);
CREATE TABLE topic_radar_cache(doc_type TEXT,total);
CREATE TABLE pattern_bridges_cache(
  efta TEXT,
  key_people,
  names
);
CREATE TABLE photo_gallery_cache (
    picture_id TEXT PRIMARY KEY,
    efta TEXT,
    page_num INTEGER,
    width INTEGER,
    height INTEGER,
    clean_date TEXT,
    clean_year TEXT,
    face_count INTEGER
, is_black INTEGER DEFAULT 0, visual_scene TEXT DEFAULT 'UNSCANNED', scene_conf REAL DEFAULT 0.0);
CREATE INDEX idx_pg_year ON photo_gallery_cache(clean_year, clean_date);
CREATE INDEX idx_pg_faces ON photo_gallery_cache(face_count DESC);
CREATE INDEX idx_eg_efta ON email_graph(efta);
CREATE INDEX idx_eg_from ON email_graph("from");
CREATE INDEX idx_eg_to ON email_graph("to");
CREATE TABLE top_entities_cache (
    name TEXT PRIMARY KEY,
    entity_type TEXT,
    docs INTEGER,
    total_m INTEGER
);
CREATE INDEX idx_pc_doc ON page_citations(doc_efta, page_num);
CREATE INDEX idx_pc_pefta ON page_citations(page_efta);
CREATE INDEX idx_pg_black ON photo_gallery_cache(is_black);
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
