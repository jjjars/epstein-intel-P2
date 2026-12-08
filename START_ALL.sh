#!/usr/bin/env bash
cd "$(dirname "$0")"
pkill -f "leverage_board.py" 2>/dev/null
pkill -f "reader_app.py" 2>/dev/null
PY="../.venv/bin/python"
[ ! -f "$PY" ] && PY="python3"
nohup "$PY" leverage_board.py >/tmp/board_intel.log 2>&1 &
nohup "$PY" reader_app.py >/tmp/reader_intel.log 2>&1 &
sleep 2
echo "⚡ Evidence Board running at: http://localhost:8515"
echo "📖 Archive Reader running at: http://localhost:8516"
