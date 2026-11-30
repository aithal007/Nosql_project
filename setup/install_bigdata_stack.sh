#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Step 3 (run as your normal Linux user, NOT root):
#     bash setup/install_bigdata_stack.sh
# Downloads + configures Hadoop 3.3.6 (HDFS+YARN, single node), Hive 3.1.3,
# Pig 0.17.0 and MongoDB 8.0 into $STACK_DIR (default ~/bigdata), creates the
# Python virtualenv and initialises HDFS + the Hive metastore.
# Idempotent: re-running skips work that is already done.
# ---------------------------------------------------------------------------
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=env.sh
source "$HERE/env.sh"

if [[ $EUID -eq 0 ]]; then echo "Run as your normal user, not root"; exit 1; fi
[[ -x "$JAVA_HOME/bin/java" ]] || { echo "Java 8 missing: run setup/install_system_packages.sh first"; exit 1; }

DL="$STACK_DIR/downloads"
mkdir -p "$DL" "$STACK_DATA"/{hdfs/namenode,hdfs/datanode,hadoop-tmp,yarn/local,yarn/logs,logs/hadoop,logs/mongodb,pids,mongodb,hive/local-scratch,hive/querylog,hive/operation_logs,hive/resources}

HADOOP_TGZ="hadoop-$HADOOP_VERSION.tar.gz"
HIVE_TGZ="apache-hive-$HIVE_VERSION-bin.tar.gz"
PIG_TGZ="pig-$PIG_VERSION.tar.gz"
# MongoDB publishes one build per Ubuntu LTS; the 24.04 build does not run on 22.04.
MONGO_OS=$(. /etc/os-release; [[ ${VERSION_ID%%.*} -lt 24 ]] && echo ubuntu2204 || echo ubuntu2404)
MONGO_TGZ="mongodb-linux-x86_64-$MONGO_OS-$MONGODB_VERSION.tgz"

declare -A URLS=(
  [$HADOOP_TGZ]="https://dlcdn.apache.org/hadoop/common/hadoop-$HADOOP_VERSION/$HADOOP_TGZ|https://archive.apache.org/dist/hadoop/common/hadoop-$HADOOP_VERSION/$HADOOP_TGZ"
  [$HIVE_TGZ]="https://repo.huaweicloud.com/apache/hive/hive-$HIVE_VERSION/$HIVE_TGZ|https://archive.apache.org/dist/hive/hive-$HIVE_VERSION/$HIVE_TGZ"
  [$PIG_TGZ]="https://dlcdn.apache.org/pig/pig-$PIG_VERSION/$PIG_TGZ|https://archive.apache.org/dist/pig/pig-$PIG_VERSION/$PIG_TGZ"
  [$MONGO_TGZ]="https://fastdl.mongodb.org/linux/$MONGO_TGZ"
)

fetch() {  # fetch <file>  (tries each mirror, resumes partial downloads)
  local f="$1" url
  if [[ -s "$DL/$f" ]] && gzip -t "$DL/$f" 2>/dev/null; then echo "[skip] $f already downloaded"; return 0; fi
  IFS='|' read -ra mirrors <<< "${URLS[$f]}"
  for url in "${mirrors[@]}"; do
    echo "[get ] $url"
    if curl -fL --retry 5 --retry-delay 3 -C - -o "$DL/$f.part" "$url"; then
      mv "$DL/$f.part" "$DL/$f"; gzip -t "$DL/$f" && return 0
    fi
  done
  echo "[FAIL] could not download $f"; return 1
}

verify_sha() {  # verify_sha <file> <checksum | checksum-url> <algo>
  local f="$1" expected="$2" algo="$3" actual
  if [[ "$expected" == https://* ]]; then
    expected="$(curl -fsL --max-time 30 "$2" 2>/dev/null | grep -oiE '[0-9a-f]{64,128}' | head -1 | tr 'A-F' 'a-f' || true)"
  fi
  [[ -z "$expected" ]] && { echo "[warn] no checksum published for $f (skipped)"; return 0; }
  actual="$(${algo}sum "$DL/$f" | awk '{print $1}')"
  if [[ "$expected" == "$actual" ]]; then echo "[ok  ] $algo checksum verified: $f"; else echo "[FAIL] checksum mismatch: $f"; rm -f "$DL/$f"; return 1; fi
}

# ---- download (in parallel) ------------------------------------------------
pids=()
for f in "$HADOOP_TGZ" "$HIVE_TGZ" "$PIG_TGZ" "$MONGO_TGZ"; do fetch "$f" & pids+=($!); done
for p in "${pids[@]}"; do wait "$p"; done

verify_sha "$HADOOP_TGZ" "https://dlcdn.apache.org/hadoop/common/hadoop-$HADOOP_VERSION/$HADOOP_TGZ.sha512" sha512
# Hive comes from a fast mirror first (the Apache archive is slow), so its checksum is pinned here.
# Both values are the ones published on archive.apache.org (Pig publishes only an MD5).
verify_sha "$HIVE_TGZ"   0c9b6a6359a7341b6029cc9347435ee7b379f93846f779d710b13f795b54bb16 sha256
verify_sha "$PIG_TGZ"    da76998409fe88717b970b45678e00d4 md5
verify_sha "$MONGO_TGZ"  "https://fastdl.mongodb.org/linux/$MONGO_TGZ.sha256" sha256

# ---- extract ----------------------------------------------------------------
extract() { local f="$1" dir="$2"; if [[ -d "$STACK_DIR/$dir" ]]; then echo "[skip] $dir exists"; else echo "[untar] $f"; tar -xzf "$DL/$f" -C "$STACK_DIR"; fi; }
extract "$HADOOP_TGZ" "hadoop-$HADOOP_VERSION"
extract "$HIVE_TGZ"   "apache-hive-$HIVE_VERSION-bin"
extract "$PIG_TGZ"    "pig-$PIG_VERSION"
if [[ ! -d "$MONGODB_HOME" ]]; then
  tar -xzf "$DL/$MONGO_TGZ" -C "$STACK_DIR" && mv "$STACK_DIR/mongodb-linux-x86_64-$MONGO_OS-$MONGODB_VERSION" "$MONGODB_HOME"
fi

# ---- configuration ------------------------------------------------------------
render() {  # render <template> <dest>
  sed -e "s#@STACK_DATA@#$STACK_DATA#g" -e "s#@USER@#$USER#g" -e "s#@HADOOP_HOME@#$HADOOP_HOME#g" "$1" > "$2"
}
for x in core-site hdfs-site mapred-site yarn-site; do render "$HERE/conf/hadoop/$x.xml" "$HADOOP_CONF_DIR/$x.xml"; done
render "$HERE/conf/hive/hive-site.xml" "$HIVE_CONF_DIR/hive-site.xml"
render "$HERE/conf/mongodb/mongod.conf" "$STACK_DIR/mongod.conf"

# hadoop-env.sh: explicit JAVA_HOME + small daemon heaps (laptop friendly)
if ! grep -q "LOGETL" "$HADOOP_CONF_DIR/hadoop-env.sh"; then
  cat >> "$HADOOP_CONF_DIR/hadoop-env.sh" <<EOF

# ---- LOGETL settings ----
export JAVA_HOME=$JAVA_HOME
export HADOOP_LOG_DIR=$HADOOP_LOG_DIR
export HADOOP_PID_DIR=$HADOOP_PID_DIR
export HDFS_NAMENODE_OPTS="-Xmx512m"
export HDFS_DATANODE_OPTS="-Xmx512m"
export HDFS_SECONDARYNAMENODE_OPTS="-Xmx256m"
export YARN_RESOURCEMANAGER_OPTS="-Xmx512m"
export YARN_NODEMANAGER_OPTS="-Xmx512m"
export MAPRED_HISTORYSERVER_OPTS="-Xmx256m"
EOF
fi
# allow >1 ApplicationMaster on a small single-node cluster
sed -i '/<name>yarn.scheduler.capacity.maximum-am-resource-percent<\/name>/{n;s#<value>.*</value>#<value>0.5</value>#}' \
    "$HADOOP_CONF_DIR/capacity-scheduler.xml"

# hive-env.sh
cat > "$HIVE_CONF_DIR/hive-env.sh" <<EOF
export HADOOP_HOME=$HADOOP_HOME
export HIVE_CONF_DIR=$HIVE_CONF_DIR
export HADOOP_HEAPSIZE=1024
EOF
# Known Hive 3.1.3 + Hadoop 3.3 incompatibility: Hive ships guava 19, Hadoop needs guava 27.
if ls "$HIVE_HOME"/lib/guava-19.0.jar >/dev/null 2>&1; then
  rm -f "$HIVE_HOME"/lib/guava-19.0.jar
  cp "$HADOOP_HOME"/share/hadoop/common/lib/guava-27.0-jre.jar "$HIVE_HOME/lib/"
  echo "[ok  ] replaced Hive guava-19.0 with Hadoop guava-27.0-jre"
fi

# ---- format HDFS (first time only) ----------------------------------------------
if [[ ! -d "$STACK_DATA/hdfs/namenode/current" ]]; then
  "$HADOOP_HOME/bin/hdfs" namenode -format -force -nonInteractive
fi

# ---- Hive metastore schema (first time only) -------------------------------------
if [[ ! -d "$STACK_DATA/hive/metastore_db" ]]; then
  (cd "$STACK_DATA/hive" && "$HIVE_HOME/bin/schematool" -dbType derby -initSchema)
fi

# ---- Python virtualenv -----------------------------------------------------------
if [[ ! -x "$LOGETL_VENV/bin/python" ]]; then python3 -m venv "$LOGETL_VENV"; fi
"$LOGETL_VENV/bin/pip" install --quiet --upgrade pip
"$LOGETL_VENV/bin/pip" install --quiet -r "$LOGETL_HOME/requirements.txt"

echo
echo "[done] stack installed under $STACK_DIR"
echo "       next:  bash setup/start_services.sh"
