#!/usr/bin/env python3
import re, sqlite3, time
from collections import Counter
from pathlib import Path
import pymupdf as fitz

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "archive"
EXTRACTED_IMGS_DIR = ROOT / "data" / "extracted_images"
EXTRACTED_IMGS_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = ROOT / "data" / "master_evidence.db"
REPORT_PATH = ROOT / "data" / "reports" / "FINAL_COMPLETE_AUDIT.md"
BATCH1_DB = ROOT.parent / "epstein_portable" / "data" / "master_evidence.db"

MONEY_RE = re.compile(r"\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?(?:\s?(?:million|billion|M|B))?", re.I)
DATE_RE = re.compile(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|(?:19|20)\d{2}-\d{2}-\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+(?:19|20)\d{2})\b", re.I)
EMAIL_HDR_RE = re.compile(r"^(From|To|Cc|Date|Subject):\s*(.+)$", re.M | re.I)
PERSON_RE = re.compile(r"\b([A-Z][a-z]{2,15}(?:\s+[A-Z]\.?)?\s+[A-Z][a-z]{2,18})\b")
ORG_RE = re.compile(r"\b([A-Z][A-Za-z0-9&.,'-]+(?:\s+[A-Z][A-Za-z0-9&.,'-]+){0,4}\s+(?:Inc|LLC|LLP|Corp|Corporation|Ltd|Trust|Foundation|Bank|Services|Bureau|Department|Court|Office|Commission|University|Airlines|Aviation))\b")

STOP_NAMES = {
    "United States", "New York", "Southern District", "District Court", "Supreme Court",
    "Superior Court", "Palm Beach", "Virgin Islands", "Little St", "Grand Jury",
    "Federal Bureau", "Department Justice", "Attorney General", "Special Agent",
    "Page Of", "Exhibit A", "Exhibit B", "Exhibit C", "Exhibit D", "Exhibit E",
    "Dear Sir", "Dear Madam", "Best Regards", "Sincerely Yours", "Good Morning",
    "Good Afternoon", "Thank You", "Please Note", "Confidential Information"
}

def load_index(db_file):
    if not db_file.exists():
        return {}
    conn = sqlite3.connect(db_file)
    rows = conn.execute("SELECT efta, char_len, path FROM master_catalog").fetchall()
    conn.close()
    return {r[0].upper(): (r[1], r[2]) for r in rows if r[0]}

def classify_26_categories(text):
    clean = text.strip()
    if len(clean) < 35:
        return "PHOTO_OR_GARBLED_OCR"
    t = clean[:4000].upper()
    if "FD-302" in t or ("INTERVIEW OF" in t and ("FBI" in t or "SPECIAL AGENT" in t)):
        return "FBI_302_INTERVIEW"
    if "GRAND JURY" in t:
        return "GRAND_JURY_OR_302"
    if "FD-1087" in t or ("SUBPOENA" in t and "FEDERAL BUREAU OF INVESTIGATION" in t):
        return "FBI_SUBPOENA"
    if "SEARCH WARRANT" in t or "SEIZED PROPERTY" in t or "EVIDENCE LOG" in t:
        return "SEARCH_WARRANT_EVIDENCE"
    if "SUBPOENA" in t or "REQUEST FOR PRODUCTION" in t or "CUSTODIAN OF RECORDS" in t:
        return "SUBPOENA_OR_DISCOVERY"
    if "BUREAU OF PRISONS" in t or "MCC NEW YORK" in t or "SUICIDE WATCH" in t or ("INMATE" in t and "73618-054" in t):
        return "PRISON_BOP_LOG"
    if "FLIGHT LOG" in t or "TAIL NUMBER" in t or "PASSENGER MANIFEST" in t or (re.search(r"\bN\d{3,4}[A-Z]{1,2}\b", t) and "FLIGHT" in t):
        return "AVIATION_FLIGHT"
    if "AIRCRAFT" in t or "FAA " in t or "GULFSTREAM" in t or "BOEING" in t or re.search(r"\bN\d{3,4}[A-Z]{1,2}\b", t):
        return "AVIATION_ASSET"
    if "WIRE TRANSFER" in t or "FEDWIRE" in t or "SWIFT" in t or "UBS FINANCIAL" in t or ("JPMORGAN" in t and "WIRE" in t):
        return "BANK_WIRE_LEDGER"
    if "ACCOUNT SUMMARY" in t or "STATEMENT PERIOD" in t or "BEGINNING BALANCE" in t or "ENDING BALANCE" in t:
        return "BANK_STATEMENT"
    if "FORM 1040" in t or "INTERNAL REVENUE SERVICE" in t or "TAX RETURN" in t or "SCHEDULE K-1" in t:
        return "TAX_RETURN"
    if "DEED" in t or "MORTGAGE" in t or "PARCEL" in t or "REAL PROPERTY" in t or "LAST WILL AND TESTAMENT" in t:
        return "PROPERTY_DEED_TAX"
    if "OPERATING AGREEMENT" in t or "ARTICLES OF INCORPORATION" in t or "RESTATED TRUST" in t or "CERTIFICATE OF FORMATION" in t:
        return "TRUST_CORPORATE_DOC"
    if "HOTEL" in t or "ITINERARY" in t or "RESERVATION" in t or ("CHECK-IN" in t and "CHECK-OUT" in t):
        return "TRAVEL_HOTEL_RECEIPT"
    if "CALL LOG" in t or "MESSAGE PAD" in t or "WHILE YOU WERE OUT" in t or "TOLL RECORDS" in t:
        return "PHONE_MESSAGE_LOG"
    if "TRANSCRIPT" in t and ("VIDEO" in t or "AUDIO" in t or "SPEAKER" in t or "DEPOSITION" in t):
        return "MEDIA_TRANSCRIPT"
    if "BACKGROUND INVESTIGATION" in t or "NCIC" in t or "CRIMINAL HISTORY" in t:
        return "LAW_ENF_BACKGROUND_DOSSIER"
    if "NEWS CLIPS" in t or "MORNING BRIEFING" in t or "MEDIA SUMMARY" in t:
        return "NEWS_DIGEST"
    if "CURRICULUM VITAE" in t or "EXPERT REPORT" in t:
        return "EXPERT_CV_LIT_NOISE"
    if "PUBLIC TIP" in t or "CRIME STOPPERS" in t or "CITIZEN COMPLAINT" in t:
        return "FBI_PUBLIC_TIP_NOISE"
    if "CASE 1:" in t or "UNITED STATES DISTRICT COURT" in t or "SUPERIOR COURT" in t or "PLAINTIFF" in t:
        return "COURT_FILING"
    if re.search(r"^FROM:\s", t, re.M) and (re.search(r"^SUBJECT:\s", t, re.M) or re.search(r"^TO:\s", t, re.M)):
        return "EMAIL"
    alpha_ratio = sum(c.isalpha() for c in clean) / max(len(clean), 1)
    if alpha_ratio < 0.52:
        return "PHOTO_OR_GARBLED_OCR"
    return "UNCLASSIFIED_TEXT"

def extract_entities_deterministic(full_text):
    counts = Counter()
    types = {}
    for m in ORG_RE.finditer(full_text):
        org = " ".join(m.group(1).split()).strip(".,;:")
        if 4 <= len(org) <= 65 and org not in STOP_NAMES:
            counts[org] += 1
            types[org] = "ORG"
    for m in PERSON_RE.finditer(full_text):
        person = " ".join(m.group(1).split()).strip(".,;:")
        if 5 <= len(person) <= 45 and person not in STOP_NAMES and person not in types:
            counts[person] += 1
            types[person] = "PERSON"
    return [(name, types[name], cnt) for name, cnt in counts.most_common(40) if cnt >= 1]

def run():
    t0 = time.time()
    b1_index = load_index(BATCH1_DB)
    b2_index = load_index(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    pdfs = sorted(ARCHIVE_DIR.rglob("*.pdf"))
    print(f"Found {len(pdfs):,} PDFs in {ARCHIVE_DIR} (Batch1={len(b1_index):,}, AlreadyInBatch2={len(b2_index):,})")

    skipped_b1 = skipped_b2 = diff_count = new_docs = new_lines = new_pics = new_ents = 0

    for pdf_path in pdfs:
        efta = pdf_path.stem.upper()
        if efta in b2_index:
            skipped_b2 += 1
            continue

        try:
            doc = fitz.open(pdf_path)
        except Exception as e:
            print(f"[WARN] Could not open {pdf_path.name}: {e}")
            continue

        page_texts = []
        pending_pics = []
        for pno, page in enumerate(doc, start=1):
            txt = page.get_text("text") or ""
            page_texts.append((pno, txt))
            for img_i, img in enumerate(page.get_images(full=True), start=1):
                xref = img[0]
                w, h = img[2], img[3]
                if w >= 60 and h >= 60:
                    pic_id = f"{efta}_p{pno:03d}_img{img_i:02d}.png"
                    pending_pics.append((pic_id, efta, pno, img_i, w, h, xref))

        full_text = "\n".join(t for _, t in page_texts)
        char_len = len(full_text.strip())

        if efta in b1_index:
            b1_len, b1_path = b1_index[efta]
            if abs(char_len - (b1_len or 0)) <= 5:
                skipped_b1 += 1
                doc.close()
                continue
            else:
                cur.execute(
                    "INSERT INTO orig_vs_repl_diffs (efta, orig_len, repl_len, char_diff, orig_path, repl_path) VALUES (?, ?, ?, ?, ?, ?)",
                    (efta, b1_len, char_len, char_len - (b1_len or 0), b1_path, str(pdf_path.relative_to(ROOT))),
                )
                diff_count += 1

        method = "NATIVE_TEXT" if char_len >= 35 else "BLANK_OR_REDACTED"
        cur.execute(
            "INSERT OR IGNORE INTO ocr_verified_recoveries (efta, method, rotation, char_count, recovered_text) VALUES (?, ?, ?, ?, ?)",
            (efta, method, 0, char_len, full_text[:4000]),
        )

        sub_cat = classify_26_categories(full_text)
        cur.execute(
            "INSERT INTO master_catalog (efta, doc_type, char_len, path, sub_category) VALUES (?, ?, ?, ?, ?)",
            (efta, sub_cat, char_len, str(pdf_path.relative_to(ROOT)), sub_cat),
        )

        for pic_id, efta_id, pno, img_i, w, h, xref in pending_pics:
            cur.execute(
                "INSERT OR IGNORE INTO picture_index (picture_id, efta, page_num, img_idx, width, height, category) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (pic_id, efta_id, pno, img_i, w, h, sub_cat),
            )
            new_pics += 1
            try:
                base_img = doc.extract_image(xref)
                (EXTRACTED_IMGS_DIR / pic_id).write_bytes(base_img["image"])
            except Exception:
                pass

        for pno, ptxt in page_texts:
            lines = [ln.strip() for ln in ptxt.splitlines() if ln.strip()]
            if lines:
                cur.execute(
                    "INSERT INTO page_citations (doc_efta, page_num, page_efta, snippet) VALUES (?, ?, ?, ?)",
                    (efta, pno, f"{efta}_P{pno}", lines[0][:240]),
                )
            for lno, line in enumerate(lines, start=1):
                cur.execute(
                    "INSERT INTO line_index (efta, page_efta, page_num, line_num, text) VALUES (?, ?, ?, ?, ?)",
                    (efta, f"{efta}_P{pno}", pno, lno, line),
                )
                new_lines += 1

        if sub_cat == "EMAIL":
            hdrs = {k.lower(): v.strip() for k, v in EMAIL_HDR_RE.findall(full_text[:3000])}
            addrs = ", ".join(sorted(set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", full_text[:4000]))))
            cur.execute(
                'INSERT INTO email_graph (efta, date, "from", "to", cc, subject, addresses) VALUES (?, ?, ?, ?, ?, ?, ?)',
                (efta, hdrs.get("date", ""), hdrs.get("from", ""), hdrs.get("to", ""), hdrs.get("cc", ""), hdrs.get("subject", ""), addrs),
            )

        for m in MONEY_RE.finditer(full_text):
            raw_amt = m.group(0)
            num_str = re.sub(r"[^\d.]", "", raw_amt)
            try:
                val = float(num_str)
                if "billion" in raw_amt.lower() or raw_amt.upper().endswith("B"):
                    val *= 1_000_000_000
                elif "million" in raw_amt.lower() or raw_amt.upper().endswith("M"):
                    val *= 1_000_000
            except ValueError:
                val = 0.0
            start, end = max(0, m.start() - 120), min(len(full_text), m.end() + 120)
            ctx = " ".join(full_text[start:end].split())
            dt_match = DATE_RE.search(ctx)
            cur.execute(
                "INSERT INTO money_traces (efta, amount, amount_str, nearest_date, context) VALUES (?, ?, ?, ?, ?)",
                (efta, val, raw_amt, dt_match.group(0) if dt_match else "", ctx),
            )

        doc_dates = ", ".join(sorted(set(DATE_RE.findall(full_text[:4000])))[:10])
        for name, etype, mentions in extract_entities_deterministic(full_text):
            cur.execute(
                "INSERT INTO entities_timeline (efta, source_ver, entity_type, name, mentions, max_conf, dates) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (efta, "BATCH2", etype, name, mentions, 0.95, doc_dates),
            )
            new_ents += 1

        new_docs += 1
        if new_docs % 500 == 0:
            conn.commit()
            print(f"Pass 1: +{new_docs:,} docs | +{new_lines:,} lines | +{new_pics:,} pics | +{new_ents:,} entities...")
        doc.close()

    conn.commit()
    tot_docs = conn.execute("SELECT COUNT(*) FROM master_catalog").fetchone()[0]
    tot_lines = conn.execute("SELECT COUNT(*) FROM line_index").fetchone()[0]
    tot_ocr = conn.execute("SELECT COUNT(*) FROM ocr_verified_recoveries WHERE method='OCR_300DPI_RECOVERED'").fetchone()[0]
    tot_pics = conn.execute("SELECT COUNT(*) FROM picture_index").fetchone()[0]
    tot_ents = conn.execute("SELECT COUNT(*) FROM entities_timeline").fetchone()[0]
    elapsed = round(time.time() - t0, 1)

    report = f"""# Batch 2 Master Completeness Audit & Gap Report
- **Pass 1 Completed in:** `{elapsed}s` (Fast Incremental Native Index — Zero LLM)
- **New Docs Added This Run:** `{new_docs:,}` (Skipped Batch 1 dups: `{skipped_b1:,}`, Already in Batch 2: `{skipped_b2:,}`)
- **Total Unique Documents in Batch 2 (`master_catalog`):** `{tot_docs:,}`
- **Total Indexed Lines (`line_index`):** `{tot_lines:,}`
- **300DPI Multi-Angle OCR Recovered (`ocr_verified_recoveries`):** `{tot_ocr:,}`
- **Embedded Pictures Logged (`picture_index`):** `{tot_pics:,}`
- **Entities Logged (`entities_timeline`):** `{tot_ents:,}`
"""
    REPORT_PATH.write_text(report)
    print(report)
    conn.close()

if __name__ == "__main__":
    run()
