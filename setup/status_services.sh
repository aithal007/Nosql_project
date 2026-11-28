#!/usr/bin/env bash
# Show which LogETL services are running.
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"
echo "== JVM daemons (jps) =="
jps 2>/dev/null | grep -v Jps || echo "(none)"
echo "== listening ports =="
for p in 9000:HDFS-RPC 9870:HDFS-UI 8088:YARN-UI 19888:JobHistory 27017:MongoDB 5432:PostgreSQL; do
  port="${p%%:*}"; name="${p##*:}"
  if ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$port\$"; then echo "  [up]   $name ($port)"; else echo "  [down] $name ($port)"; fi
done
