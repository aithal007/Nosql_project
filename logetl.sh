#!/usr/bin/env bash
# LogETL launcher:  ./logetl.sh <command> [options]      (see ./logetl.sh --help)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/setup/env.sh"
cd "$HERE" && exec python -m logetl "$@"
