"""Apply the original uniform-324 engineering audit to node-local results."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np


def import_reference_scorer(workspace):
    package = workspace / "MySR_Benchmark/20261202-core-gpsr-01a23722/goal380"
    path = package / "node02-mysr-r9/score_uniform324.py"
    spec = importlib.util.spec_from_file_location("frozen_r9", path)
    frozen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(frozen)
    return frozen


def audit_group(group):
    source, rows = group
    reference = frozen.references[source]
    points = (frozen.engine.evaluation_data(source, str(root / reference["relative_input"]))
              if reference["expression"] else None)
    output = []
    with np.errstate(all="ignore"):
        for row in rows:
            fit = root / "fits" / row["fit_id"]
            folder = fit / "result"
            path = folder / "result.json"
            if not path.is_file():
                continue
            result = json.loads(path.read_text())
            candidates = []
            if isinstance(result["full_frontier"], str):
                raw = (folder / result["full_frontier"]).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == result["frontier_sha256"], row["fit_id"]
                candidates = json.loads(raw)
                assert len(candidates) == result["frontier_count"], row["fit_id"]
            verdict = frozen.classify(result, candidates, points)
            placement = json.loads((fit / "placement.json").read_text())
            output.append(dict(fit_id=row["fit_id"], task_id=result["task_id"], seed=result["seed"],
                               component=result.get("component"), node=placement["node"],
                               applicable=result["status"] != "not_applicable", status=result["status"],
                               error=frozen.original.error(result, row["request"]), recovery=verdict["status"],
                               audit=verdict, placement=placement, data_hashes=result["data_hashes"],
                               frontier_count=len(candidates), elapsed_seconds=result["elapsed_seconds"],
                               startup_seconds=result.get("startup_seconds"),
                               search_seconds=result.get("search_seconds"),
                               peak_memory_bytes=result["peak_memory_bytes"]))
    return output


if __name__ == "__main__":
    run, root = map(Path, sys.argv[1:])
    workspace = run.parents[2]
    historical = workspace / "MySR_Benchmark/20261126-gpsr-next-01a21272/uniform-324-20261127"
    frozen = import_reference_scorer(workspace)
    frozen.initialize(historical)
    groups = defaultdict(list)
    for line in (root / "requests.jsonl").open():
        row = json.loads(line)
        req = row["request"]
        key = req["task_id"]
        if req.get("component") is not None:
            key += f"__component-{req['component']}"
        groups[key].append(row)
    with ProcessPoolExecutor(max_workers=12) as pool:
        fits = [value for group in pool.map(audit_group, groups.items()) for value in group]
    report = {"audited":len(fits), "scalar_formula_verdict":Counter(x["recovery"] for x in fits),
              "fits":fits}
    (root / "SCORED.json").write_text(json.dumps(frozen.original.RULES["strict"](report), indent=2, allow_nan=False) + "\n")
    print(report["audited"], report["scalar_formula_verdict"], flush=True)
