#!/usr/bin/env bash
# Stop the LogETL services:  bash setup/stop_services.sh [all|hadoop|mongodb]
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"
WHAT="${1:-all}"

stop_hadoop() {
  mapred --daemon stop historyserver 2>/dev/null
  yarn --daemon stop nodemanager 2>/dev/null
  yarn --daemon stop resourcemanager 2>/dev/null
  hdfs --daemon stop datanode 2>/dev/null
  hdfs --daemon stop namenode 2>/dev/null
  echo "[ok] Hadoop stopped"
}
stop_mongodb() {
  if pgrep -x mongod >/dev/null; then mongod --config "$STACK_DIR/mongod.conf" --shutdown >/dev/null 2>&1 || pkill -x mongod; fi
  echo "[ok] MongoDB stopped"
}
case "$WHAT" in
  hadoop) stop_hadoop ;;
  mongodb) stop_mongodb ;;
  all) stop_hadoop; stop_mongodb ;;
  *) echo "usage: $0 [all|hadoop|mongodb]"; exit 2 ;;
esac
