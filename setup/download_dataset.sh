#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Download the two OFFICIAL NASA HTTP trace files (Internet Traffic Archive)
# into data/raw/ and verify their size + SHA-256.  The files are used exactly
# as published - no cleaning, filtering or conversion of any kind.
# ---------------------------------------------------------------------------
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/data/raw"
mkdir -p "$DEST"

declare -A SIZE=( [NASA_access_log_Jul95.gz]=20676672 [NASA_access_log_Aug95.gz]=16633316 )
declare -A SHA=(
  [NASA_access_log_Jul95.gz]=199109ed0f273e095da6ccd5fc9dc4cd8bb58daa06d62135e62090fea9d27488
  [NASA_access_log_Aug95.gz]=14995aed0ba4558ab832613ebea9a3ef2d87cb4297fc67f5694e0032bbb6b788
)

for f in NASA_access_log_Jul95.gz NASA_access_log_Aug95.gz; do
  if [[ ! -s "$DEST/$f" ]]; then
    echo "[get ] https://ita.ee.lbl.gov/traces/$f"
    curl -fL --retry 5 -o "$DEST/$f.part" "https://ita.ee.lbl.gov/traces/$f"
    mv "$DEST/$f.part" "$DEST/$f"
  fi
  size=$(stat -c %s "$DEST/$f")
  sum=$(sha256sum "$DEST/$f" | awk '{print $1}')
  [[ "$size" == "${SIZE[$f]}" ]] || { echo "[FAIL] $f size $size != ${SIZE[$f]}"; exit 1; }
  [[ "$sum" == "${SHA[$f]}" ]]   || { echo "[FAIL] $f sha256 mismatch"; exit 1; }
  echo "[ok  ] $f  ($size bytes, sha256 verified)"
done
