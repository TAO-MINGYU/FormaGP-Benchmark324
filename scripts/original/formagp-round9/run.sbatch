#!/usr/bin/env bash
set -euo pipefail

out=$1
root="/tmp/mysr-r9-uniform324-$(id -u)"
test "$(hostname -s)" = node2
test -f "$root/READY"
source "$root/runtime.sh"
"$env_prefix/bin/python" "$root/dispatch.py" "$root" "$out"

printf '%s SCORE_START\n' "$(date -Is)"
benchmark=$(dirname "$(dirname "$(dirname "$out")")")
historical="$benchmark/20261126-gpsr-next-01a21272/uniform-324-20261127"
scorer="$(dirname "$out")/node02-mysr-r9/score_uniform324.py"
cpu_list=$(cd "$root" && python -c 'from historical_pool import physical_cpus; print(",".join(map(str, physical_cpus()[:16])))')
taskset -c "$cpu_list" "$env_prefix/bin/python" "$scorer" \
  "$historical" "$root" "$root/uniform324-requests.jsonl" "$root/results" \
  "$out/SCORED.json" --workers 16
printf '%s SCORE_DONE\n' "$(date -Is)"
