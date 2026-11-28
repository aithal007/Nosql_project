#!/usr/bin/env bash
# Compile the MapReduce pipeline into pipelines/mapreduce/target/logetl-mr.jar
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../../setup/env.sh"
OUT="$HERE/target"
rm -rf "$OUT/classes" && mkdir -p "$OUT/classes"
javac -source 8 -target 8 -Xlint:-options -encoding UTF-8 \
      -cp "$(hadoop classpath)" -d "$OUT/classes" \
      "$HERE"/src/main/java/edu/das839/logetl/mr/*.java
jar cf "$OUT/logetl-mr.jar" -C "$OUT/classes" .
echo "[ok] built $OUT/logetl-mr.jar"
