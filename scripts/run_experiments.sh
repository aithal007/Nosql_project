#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Phase 2 experiment matrix: 4 pipelines x 4 batch sizes x 3 repetitions = 48 timed full-data runs
# (label 'phase2'), one after another.  Inside one repetition every pipeline runs at every size, so a slow
# drift of the machine affects all pipelines alike.
#   bash scripts/run_experiments.sh                   (inside Ubuntu, services up, machine otherwise idle)
#   WARMUP=1 ...            one untimed run per pipeline first (after the services were started)
#   MAX_SECONDS=5000 ...    start no new run after that time (exit code 10)
# Resumable: a run already stored as SUCCESS is not repeated; a failed one is tried again.
# Before every run the laptop must be on AC power, and the Linux page cache is dropped.
# Conditions of every run (peak memory and swap) go to results/experiments/conditions.csv. That file holds OUR
# runs; on another machine or a new database, delete it first so that it holds only the new runs.
# ---------------------------------------------------------------------------
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
source setup/env.sh
PIPES="${PIPES:-mapreduce mongodb hive pig}"
SIZES="${SIZES:-1000000 500000 250000 100000}"
REPS="${REPS:-3}"
T_END=$(( $(date +%s) + ${MAX_SECONDS:-864000} ))
COND=results/experiments/conditions.csv
mkdir -p results/experiments results/run_logs
[ -s "$COND" ] || echo "run_id,pipeline,batch_size,repetition,started,peak_used_mb,peak_swap_mb,exit_code" > "$COND"
export PGPASSWORD="${PG_PASS:-logetl}"
sql() { psql -h 127.0.0.1 -U "${PG_USER:-logetl}" -d "${PG_DB:-logetl}" -At -c "$1" </dev/null; }

on_ac() {   # a host without a battery or without powershell.exe counts as AC
  command -v powershell.exe >/dev/null || return 0
  ! powershell.exe -NoProfile -Command \
      "(Get-CimInstance -Namespace root/wmi BatteryStatus -ErrorAction SilentlyContinue).PowerOnline" </dev/null | grep -qi false
}
drop_caches() {
  sync
  if command -v wsl.exe >/dev/null; then
    wsl.exe -d "$WSL_DISTRO_NAME" -u root -e sh -c 'echo 3 > /proc/sys/vm/drop_caches' </dev/null
  else
    sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'
  fi
}
one_run() {  # pipeline batch_size label repetition
  local log="results/run_logs/matrix_$3_$1_$2_$4.log" mon peak rc started id
  on_ac || { echo "STOP: on battery"; exit 3; }
  drop_caches || { echo "STOP: cannot drop the page cache"; exit 3; }
  started=$(date -Iseconds)
  peak=$(mktemp)
  ( u=0; s=0
    while sleep 2; do
      read -r cu cs < <(free -m | awk '/^Mem/{u=$3} /^Swap/{s=$3} END{print u, s}')
      [ "$cu" -gt "$u" ] && u=$cu
      [ "$cs" -gt "$s" ] && s=$cs
      echo "$u,$s" > "$peak"
    done ) & mon=$!
  ./logetl.sh run -p "$1" -b "$2" --snapshot-every 0 --label "$3" > "$log" 2>&1 </dev/null; rc=$?
  kill "$mon" 2>/dev/null; wait "$mon" 2>/dev/null
  id=$(sql "SELECT max(run_id) FROM etl_run WHERE pipeline='$1' AND batch_size=$2 AND label='$3'")
  [ "$3" = phase2 ] && echo "$id,$1,$2,$4,$started,$(cat "$peak"),$rc" >> "$COND"
  rm -f "$peak"
  echo "$(date +%T) $3 $1 N=$2 rep=$4 rc=$rc run=$id $(sql "SELECT status || ' ' || coalesce(round(runtime_seconds::numeric,1)::text,'-') || ' s' FROM etl_run WHERE run_id=${id:-0}")"
}

if [ "${WARMUP:-0}" = 1 ]; then for p in $PIPES; do one_run "$p" 1000000 manual 0; done; fi
for rep in $(seq 1 "$REPS"); do
  for bs in $SIZES; do
    for p in $PIPES; do
      n=$(sql "SELECT count(*) FROM etl_run WHERE status='SUCCESS' AND label='phase2' AND pipeline='$p' AND batch_size=$bs") || exit 4
      [ "$n" -ge "$rep" ] && continue
      if [ "$(date +%s)" -ge "$T_END" ]; then echo "PAUSED (time budget used)"; exit 10; fi
      one_run "$p" "$bs" phase2 "$rep"
    done
  done
done
for bs in $SIZES; do for p in $PIPES; do
  n=$(sql "SELECT count(*) FROM etl_run WHERE status='SUCCESS' AND label='phase2' AND pipeline='$p' AND batch_size=$bs") || exit 4
  if [ "$n" -lt "$REPS" ]; then echo "INCOMPLETE: $p N=$bs has $n of $REPS runs; start the script again"; exit 5; fi
done; done
echo "MATRIX FINISHED: $(sql "SELECT count(*) FROM etl_run WHERE status='SUCCESS' AND label='phase2'") successful runs"
