#!/usr/bin/env bash
set -euo pipefail
run=$1
root=$2
host=$(hostname -s)
cp "$run"/{run_pool.py,fit_entry.py} "$root/"
mkdir -p "$root/supervisor-deps"
for package in "$root/supervisor"/lib/python3.*/site-packages/psutil{,-*.dist-info}; do
    test -e "$package"
    ln -sfn "$(readlink -f "$package")" "$root/supervisor-deps/${package##*/}"
done
test -d "$root/supervisor-deps/psutil"
source "$root/runtime-031.sh"
export PYTHONHASHSEED=0
if [[ ! -f "$root/FORMAGP-READY" ]]; then
    (
        bash "$run/warm-formagp.sh" "$run" "$root" || touch "$root/FORMAGP-FAILED"
    ) > "$run/formagp-stage-$host.log" 2>&1 &
fi
exec /usr/bin/python3 "$root/run_pool.py" "$run" "$root" "$root/envs" 0 1
