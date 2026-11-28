#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Start the LogETL services:  bash setup/start_services.sh [all|hadoop|mongodb]
#   hadoop  : HDFS NameNode + DataNode, YARN ResourceManager + NodeManager,
#             MapReduce JobHistory server
#   mongodb : mongod (127.0.0.1:27017, 1 GB WiredTiger cache)
#   PostgreSQL is a system service (started automatically by systemd).
# ---------------------------------------------------------------------------
set -uo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/env.sh"
WHAT="${1:-all}"

running() { jps 2>/dev/null | awk '{print $2}' | grep -qx "$1"; }
# setsid: run each daemon in its own session so it survives the terminal /
# `wsl.exe` session that started it (WSL kills a session's processes on exit)
daemon() { setsid -w "$@" </dev/null >/dev/null 2>&1; }

start_hadoop() {
  running NameNode         || daemon hdfs --daemon start namenode
  running DataNode         || daemon hdfs --daemon start datanode
  running ResourceManager  || daemon yarn --daemon start resourcemanager
  running NodeManager      || daemon yarn --daemon start nodemanager
  running JobHistoryServer || daemon mapred --daemon start historyserver
  echo "[..] waiting for HDFS to leave safe mode"
  hdfs dfsadmin -safemode wait >/dev/null
  hdfs dfs -mkdir -p /tmp /tmp/hive /user/"$USER" /user/hive/warehouse /logetl >/dev/null 2>&1
  hdfs dfs -chmod -R 1777 /tmp >/dev/null 2>&1
  # wait until the NodeManager has registered with the ResourceManager
  for _ in $(seq 1 60); do
    if yarn node -list 2>/dev/null | grep -q RUNNING; then break; fi
    sleep 1
  done
  echo "[ok] Hadoop up  (HDFS UI http://localhost:9870 , YARN UI http://localhost:8088)"
}

start_mongodb() {
  if pgrep -x mongod >/dev/null; then echo "[ok] mongod already running"; return; fi
  mongod --config "$STACK_DIR/mongod.conf" >/dev/null && echo "[ok] MongoDB up  (mongodb://127.0.0.1:27017)"
}

check_postgres() {
  if pg_isready -h 127.0.0.1 -p 5432 -q; then echo "[ok] PostgreSQL up (127.0.0.1:5432)";
  else echo "[!!] PostgreSQL is not running - start it with:  wsl -u root service postgresql start"; fi
}

case "$WHAT" in
  hadoop)  start_hadoop ;;
  mongodb) start_mongodb ;;
  all)     check_postgres; start_mongodb; start_hadoop ;;
  *) echo "usage: $0 [all|hadoop|mongodb]"; exit 2 ;;
esac
