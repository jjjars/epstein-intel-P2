# LEVERAGE // Tactical Evidence Board (Portable Edition)

A 100% offline, self-contained interactive visual graph, full-text search engine, and high-resolution document viewer for the indexed archive (`14,721` unique PDFs, `910,623` indexed lines, `1,482` face clusters, and `1,831` financial traces).

---

## Folder Structure
- `START_BOARD.bat` — One-click launcher for **Windows** (installs dependencies offline from `wheels/` if needed and opens the browser).
- `START_BOARD.sh` — One-click launcher for **Linux & macOS**.
- `leverage_board.py` — Self-contained web server & graph engine (runs on port `8505`).
- `static/vis-network.min.js` — Local graph rendering library (zero internet required).
- `wheels/` — Pre-cached Windows offline installers (`pymupdf`, `pillow`, and dependencies).
- `data/master_evidence.db` — Complete SQLite forensic database (`line_index`, `entities_timeline`, `money_traces`, `face_crossref`, `ocr_verified_recoveries`).
- `data/boards/` — Saved board layouts (`.json`) and review progress (`reviewed_log.json`).
- `data/reports/` — Markdown and plain-text audit reports.
- `archive/` — Complete deduplicated PDF corpus (`DataSet 1`–`DataSet 8` + `DataSet_8_Removed_41`).

---

## Quick Start by Operating System

### 1. Windows (10 / 11)
1. **Prerequisite:** Install **Python 3.10+** from [python.org](https://python.org) (check **"Add Python to PATH"** during setup).
2. Copy the entire `epstein_portable` folder anywhere on your PC or external drive.
3. Double-click **`START_BOARD.bat`**.
   - On the first run, it automatically installs `pymupdf` and `pillow` from the local `wheels/` folder (no internet required).
   - It starts the local server and opens **`http://localhost:8505`** in your default browser.
4. Press **`F11`** in your browser for full-screen big-screen TV mode.

---

### 2. Linux (Ubuntu / Debian / Proxmox / Arch / WSL)
1. **Prerequisite:** Ensure Python 3.10+ is installed (`sudo apt install python3 python3-pip` on Ubuntu/Debian).
2. Open a terminal inside the `epstein_portable` folder and run:
   ```bash
   chmod +x START_BOARD.sh
   ./START_BOARD.sh
   ```
   *(If your system uses externally managed Python environments like Ubuntu 24.04+, create a local venv once: `python3 -m venv .venv && .venv/bin/pip install pymupdf pillow && .venv/bin/python leverage_board.py`.)*
3. Open **`http://localhost:8505`** in your browser (or **`http://<server-ip>:8505`** from another device on your LAN).

---

### 3. macOS (Apple Silicon & Intel)
1. **Prerequisite:** Install **Python 3.10+** (`brew install python` via Homebrew, or from [python.org](https://python.org)).
2. Open **Terminal**, `cd` into the `epstein_portable` folder, and run:
   ```bash
   chmod +x START_BOARD.sh
   ./START_BOARD.sh
   ```
3. Open **`http://localhost:8505`** in Safari, Chrome, or Firefox and press **`Cmd + Ctrl + F`** for full-screen mode.

---

## Big-Screen TV & Keyboard Controls
- **Single-Click Any Card:** Opens rendered PDF page thumbnails and clickable `[P:L]` citations in the right-hand **Tactical Dossier Inspector**.
- **Double-Click Any Card:** Pulls connected people, organizations, documents, and dollar transfers onto the grid.
- **Click Any `[P:L]` Badge or Page Thumbnail:** Opens the full-screen high-resolution scanner viewer with a bottom page filmstrip.
- **Arrow Keys (`←` / `→`):** Flip backward and forward through pages of the active document (both in the side inspector and full-screen lightbox).
- **Arrow Keys (`↑` / `↓`):** Step through all cards currently pinned on your board.
- **`Escape`:** Close the full-screen page viewer.
- **`TOPIC RADAR`:** View category counts and load batches of unreviewed stacked-page cards; click **`✓ REVIEWED`** to track progress.
- **`SAVE` / `LOAD BOARD`:** Save custom layouts to `data/boards/` and reload them anytime.

---

## Troubleshooting
- **Port `8505` already in use:** Stop any existing `leverage_board.py` terminal window (`Ctrl + C`) or run `pkill -f leverage_board.py` (Linux/Mac) / close the command prompt window (Windows).
- **Viewing from another TV or tablet on your home network:** The server binds to `0.0.0.0:8505`, so any device on the same LAN can view it by visiting `http://<host-ip>:8505`.
