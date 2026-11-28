#!/usr/bin/env bash
# Start the LogETL web UI on http://localhost:8501 (APP=ui/app.py for the smaller Phase 1 UI)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$HERE/setup/env.sh"
cd "$HERE"
exec streamlit run "${APP:-ui/app_full.py}" --server.port "${PORT:-8501}" --server.headless true \
     --browser.gatherUsageStats false --server.fileWatcherType none --client.toolbarMode viewer
