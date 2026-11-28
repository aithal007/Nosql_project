#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Step 1 (run as root once):  OS packages for the LogETL stack.
#   From Windows:  wsl -u root -- bash setup/install_system_packages.sh
#   Inside Linux:  sudo bash setup/install_system_packages.sh
# Installs: OpenJDK 8, PostgreSQL, Python venv tooling, curl.
# ---------------------------------------------------------------------------
set -euo pipefail
if [[ $EUID -ne 0 ]]; then echo "Run as root (sudo)"; exit 1; fi

export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y --no-install-recommends \
    openjdk-8-jdk-headless \
    postgresql postgresql-contrib \
    python3-venv python3-pip python3-dev \
    curl ca-certificates procps iproute2 rsync tar gzip

# Keep the system default java unchanged; the stack uses JAVA_HOME from setup/env.sh
ls -d /usr/lib/jvm/java-8-openjdk-amd64

systemctl enable postgresql >/dev/null 2>&1 || true
systemctl start postgresql >/dev/null 2>&1 || service postgresql start
echo "[ok] system packages installed"
