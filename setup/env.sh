#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# LogETL environment.  Source this file before using the tool or the stack:
#     source setup/env.sh
# Every path can be overridden by exporting the variable before sourcing.
# ---------------------------------------------------------------------------

# Project root = parent directory of this file
LOGETL_HOME="${LOGETL_HOME:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export LOGETL_HOME

# Where the big-data stack is installed (inside the WSL/Linux filesystem)
export STACK_DIR="${STACK_DIR:-$HOME/bigdata}"
export STACK_DATA="${STACK_DATA:-$STACK_DIR/data}"

# Pinned versions (tested together; see README "Software stack")
export HADOOP_VERSION="3.3.6"
export HIVE_VERSION="3.1.3"
export PIG_VERSION="0.17.0"
export MONGODB_VERSION="8.0.16"

# Java 8 is required by Hadoop 3.3 + Hive 3.1 + Pig 0.17
export JAVA_HOME="${JAVA_HOME_8:-/usr/lib/jvm/java-8-openjdk-amd64}"

export HADOOP_HOME="$STACK_DIR/hadoop-$HADOOP_VERSION"
export HADOOP_CONF_DIR="$HADOOP_HOME/etc/hadoop"
export HADOOP_MAPRED_HOME="$HADOOP_HOME"
export HADOOP_COMMON_HOME="$HADOOP_HOME"
export HADOOP_HDFS_HOME="$HADOOP_HOME"
export HADOOP_YARN_HOME="$HADOOP_HOME"
export HADOOP_LOG_DIR="$STACK_DATA/logs/hadoop"
export HADOOP_PID_DIR="$STACK_DATA/pids"

export HIVE_HOME="$STACK_DIR/apache-hive-$HIVE_VERSION-bin"
export HIVE_CONF_DIR="$HIVE_HOME/conf"

export PIG_HOME="$STACK_DIR/pig-$PIG_VERSION"
export PIG_CLASSPATH="$HADOOP_CONF_DIR"
export PIG_HEAPSIZE=1024

export MONGODB_HOME="$STACK_DIR/mongodb-$MONGODB_VERSION"

# Python virtual environment for the controller / UI / reporting
export LOGETL_VENV="${LOGETL_VENV:-$STACK_DIR/venv}"

# Put our tools first so they win over anything on the Windows PATH
export PATH="$LOGETL_VENV/bin:$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$HIVE_HOME/bin:$PIG_HOME/bin:$MONGODB_HOME/bin:$PATH"

# Show timestamps in Indian Standard Time (WSL defaults to UTC); override by exporting TZ first
export TZ="${TZ:-Asia/Kolkata}"

# PostgreSQL connection used by the tool (results + run metadata)
export LOGETL_PG_DSN="${LOGETL_PG_DSN:-host=127.0.0.1 port=5432 dbname=logetl user=logetl password=logetl}"
export LOGETL_MONGO_URI="${LOGETL_MONGO_URI:-mongodb://127.0.0.1:27017}"
export LOGETL_WEBHDFS="${LOGETL_WEBHDFS:-http://127.0.0.1:9870}"
