from pathlib import Path

ROOT = Path(__file__).resolve().parent

# 1. Update leverage_board.py so BASE_ARCHIVE auto-detects Linux OR Windows drive letters
lb = ROOT / "leverage_board.py"
s = lb.read_text()
old_ba = 'BASE_ARCHIVE = Path("/mnt/hdd2/epstein_batch2_raw/archive")'
new_ba = '''BASE_ARCHIVE = next(
    (p for p in [
        ROOT / "archive",
        Path("/mnt/hdd2/epstein_batch2_raw/archive"),
        Path("D:/epstein_batch2_raw/archive"),
        Path("E:/epstein_batch2_raw/archive"),
        Path("F:/epstein_batch2_raw/archive"),
        Path("G:/epstein_batch2_raw/archive"),
    ] if p.exists()),
    ROOT / "archive"
)'''
if old_ba in s:
    s = s.replace(old_ba, new_ba)
    lb.write_text(s)

# 2. Update reader_app.py for Windows compatibility if present
rd = ROOT / "reader_app.py"
if rd.exists():
    rs = rd.read_text()
    rs = rs.replace('/mnt/hdd2/epstein_batch2_raw/archive', 'archive')
    rd.write_text(rs)

# 3. Create Windows .bat double-click launchers matching Batch 1
(ROOT / "START_BOARD_BATCH2.bat").write_text(
    "@echo off\r\n"
    "cd /d %~dp0\r\n"
    "echo Starting Batch 2 Evidence Board on http://localhost:8515 ...\r\n"
    "start \"\" http://localhost:8515\r\n"
    "python leverage_board.py\r\n"
    "pause\r\n"
)

(ROOT / "START_READER_BATCH2.bat").write_text(
    "@echo off\r\n"
    "cd /d %~dp0\r\n"
    "echo Starting Batch 2 Archive Reader on http://localhost:8516 ...\r\n"
    "start \"\" http://localhost:8516\r\n"
    "python reader_app.py\r\n"
    "pause\r\n"
)

(ROOT / "RUN_ALL_BATCH2.bat").write_text(
    "@echo off\r\n"
    "cd /d %~dp0\r\n"
    "echo Launching Batch 2 Evidence Board (8515) and Reader (8516)...\r\n"
    "start \"Batch2_Board\" cmd /c python leverage_board.py\r\n"
    "if exist reader_app.py start \"Batch2_Reader\" cmd /c python reader_app.py\r\n"
    "timeout /t 2 /nobreak >nul\r\n"
    "start \"\" http://localhost:8515\r\n"
)

(ROOT / "README_WINDOWS.md").write_text(
    "# Epstein Batch 2 (DataSets 9-12) - Windows & Linux Portable Package\n\n"
    "## Folder Structure\n"
    "- `RUN_ALL_BATCH2.bat` — Double-click in Windows to launch Board (`8515`) + Reader (`8516`) and open your browser.\n"
    "- `START_BOARD_BATCH2.bat` — Launch only the Evidence Board (`http://localhost:8515`).\n"
    "- `START_READER_BATCH2.bat` — Launch only the Archive Reader (`http://localhost:8516`).\n"
    "- `data/master_evidence.db` — Complete SQLite + FTS5 database (`1,366,236` docs, `101.5M` lines, `15,352` faces, `1,882` clusters).\n"
    "- `data/extracted_images/` — All `2,688,883` extracted PNG images.\n"
    "- `data/reports/` — Generated Markdown & text audit reports (`DEEP_HARVEST_SUMMARY.md`, `FACE_CLUSTER_REPORT.md`, etc.).\n"
)
print("WINDOWS_LAUNCHERS_AND_CROSSPLATFORM_PATHS_OK")
