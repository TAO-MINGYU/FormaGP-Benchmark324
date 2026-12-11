#!/usr/bin/env bash
set -euo pipefail

out=$1
benchmark=$(dirname "$(dirname "$(dirname "$out")")")
historical="$benchmark/20261126-gpsr-next-01a21272/uniform-324-20261127"
goal=$(dirname "$out")
source_prefix=/path/to/experiment-storage/conda_envs/env_mysr_r9
saved="/tmp/mysr-uniform-324-20261127-$(id -u)"
root="/tmp/mysr-r9-uniform324-$(id -u)"
test "$(hostname -s)" = node2
umask 077
mkdir "$root"
mkdir "$root/env_mysr" "$root/tmp" "$root/results"
printf '%s STAGE runtime\n' "$(date -Is)"
rsync -a --exclude='/julia_depot/compiled/' --exclude='__pycache__/' \
    "$source_prefix/" "$root/env_mysr/"
cp -a "$goal/node02-mysr025"/{adapter,launcher} "$root/"
cp "$goal/node02-mysr025/uniform324-requests.jsonl" "$root/"
cp "$goal/node02-mysr-r9/run_slot.py" "$root/"
cp "$goal/node02-mysr-r9/canaries"/{1,2}.tar.gz "$root/results/"
cp "$out"/{dispatch.py,runtime.sh,indices.txt} "$root/"
cp "$historical/run_pool.py" "$root/historical_pool.py"
(cd "$root" && printf '%s\n' \
    '780a9aedad2db33a9a1de993f40289873747f8c630447307e7851ecb1c11b069  uniform324-requests.jsonl' \
    '6a8290a7b9defdb5fc27d57540e11a39cae367b6741feda8a99c4624f96f7aff  launcher/b7_mysr_fit.py' \
    '7d1b2edc2cb7efd738ee76636c781789c98ebc3a7490269c2ae5ccfdd91fbb2b  adapter/manifests/formal/fair-comparison-v2.json' \
    | sha256sum -c -)

printf '%s STAGE data\n' "$(date -Is)"
if [[ -f "$saved/READY" && -d "$saved/data" ]]; then
    ln -s "$saved/data" "$root/data"
else
    rsync -a --files-from="$historical/input-files.txt" \
        "$benchmark/20261015-external-fair-b7/" "$root/"
fi
source "$root/runtime.sh"
sed -i "s|$source_prefix|$env_prefix|g" "$JULIA_PROJECT/Manifest.toml"
cpu=$(python -c 'import os; print(min(os.sched_getaffinity(0)))')
taskset -pc "$cpu" "$$"
printf '%s PRECOMPILE\n' "$(date -Is)"
"$PYTHON_JULIACALL_EXE" --startup-file=no -e '
    using MySRCore
    @assert realpath(pathof(MySRCore)) == realpath(joinpath(only(ARGS),"src","MySRCore.jl"))
    @assert VERSION == v"1.10.3"
    @assert MySRCore.SymbolicRegression.PRECOMPILE_FLOAT64 == false
' "$MYSR_CORE_ROOT"
cd "$root/tmp"
python - "$out" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import socket
import sys

import mysr
from mysr.julia_import import jl

out = Path(sys.argv[1])
root = Path.cwd().parent
core = Path(str(jl.seval("realpath(pathof(MySRCore))")))
assert core.is_relative_to(Path(os.environ["MYSR_CORE_ROOT"]))
assert Path(mysr.__file__).resolve().is_relative_to(Path(os.environ["MYSR_FRONTEND_ROOT"]))
assert mysr.__version__ == "0.2.3" and int(jl.seval("Threads.nthreads()")) == 1
assert jl.seval("isdefined(MySRCore.SymbolicRegression.PopulationSeedingModule, :phase_product_seed)")
assert not jl.seval("isdefined(MySRCore.SymbolicRegression.PopulationSeedingModule, :rational_wave_seed)")
rows = [json.loads(line)["request"] for line in (root/"uniform324-requests.jsonl").open()]
assert len(rows) == 3670
for index in (0, 3):
    request = rows[index]
    for split, expected in request["expected_data_hashes"].items():
        raw = (root/request["data"]/f"{split}.csv").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected
result = {
    "node": socket.gethostname(), "job": os.environ["SLURM_JOB_ID"],
    "runtime": str(root), "core": str(core), "frontend": str(Path(mysr.__file__).resolve()),
    "python": sys.version.split()[0], "julia": str(jl.seval("string(VERSION)")),
    "julia_threads": int(jl.seval("Threads.nthreads()")),
    "data": str((root/"data").resolve()), "core_archive_sha256":
      (root/"env_mysr/share/mysr-r9/core-380-round9-generalized.sha256").read_text().split()[0],
}
(out/"RUNTIME.json").write_text(json.dumps(result, indent=2)+"\n")
print(json.dumps(result))
PY
touch "$root/READY"
printf '%s READY\n' "$(date -Is)"
