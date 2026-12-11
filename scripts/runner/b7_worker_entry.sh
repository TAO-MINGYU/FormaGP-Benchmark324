#!/usr/bin/env bash
set -euo pipefail
[[ "$1" == -m && "$2" == benchmark_mysr.external.worker ]]
exec "$MYSR_B7_PYTHON" "$(dirname "$0")/b7_mysr_fit.py" "$3"
