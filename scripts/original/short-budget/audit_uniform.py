"""Audit each stored native frontier against the shared engineering-domain rule."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np
from run_pool import physical_cpus

RUN = Path(__file__).resolve().parent
BENCH = Path('/path/to/experiment-workspace/MySR_Benchmark')
OLDER = BENCH / "20261125-mysr014-01a21272"
sys.path.insert(0, str(OLDER / "full-formula-audit"))
import audit_all as engine


def read(path):
    return json.loads(path.read_text())


def expression_rows(result, folder):
    chosen = result.get("selected_expression")
    if chosen:
        yield "selected", chosen
    frontier = result.get("full_frontier")
    if not isinstance(frontier, str):
        return
    raw = (folder / frontier).read_bytes()
    expected = result.get("frontier_sha256")
    if expected:
        assert hashlib.sha256(raw).hexdigest() == expected, folder
    expressions = json.loads(raw)
    assert len(expressions) == result["frontier_count"], folder
    for row in expressions:
        if row["expression"]:
            yield row["candidate_index"], row["expression"]


def audit_fit(row, data, part):
    fit_id, result = row["fit_id"], row["result"]
    folder = part / "fits" / fit_id / "result"
    if result["status"] == "not_applicable":
        return {"fit_id": fit_id, "status": "not_applicable", "reason": result.get("failure_reason")}
    if data is None:
        return {"fit_id": fit_id, "status": "no_truth"}
    proven, pending, seen = None, [], set()
    for candidate_index, expression in expression_rows(result, folder):
        if expression in seen:
            continue
        seen.add(expression)
        judgement = engine.numeric_verdict(expression, data)
        if judgement["verdict"] == "equivalent" and proven is None:
            proven = {"candidate_index": candidate_index, "expression": expression, **judgement}
        elif judgement["verdict"] == "unresolved":
            pending.append({"candidate_index": candidate_index, "expression": expression, **judgement})
    available = isinstance(result.get("full_frontier"), str) or result.get("frontier_count") == 0
    status = "recovered" if proven else "unknown" if pending or not available else "not_recovered"
    return {"fit_id": fit_id, "status": status, "witness": proven, "unresolved": pending,
            "full_frontier_available": available, "unique_expression_count": len(seen),
            "reference": data["facts"]["reference"]}


def task_job(work):
    key, ref, rows, payload, part = work
    with np.errstate(all="ignore"):
        points = engine.evaluation_data(key, str(payload / ref["relative_input"])) if ref["expression"] else None
        result = []
        for row in rows:
            assert row["result"]["data_hashes"] == ref["data_hashes"]
            result.append(audit_fit(row, points, part))
        return result


def main():
    payload, token = Path(sys.argv[1]), sys.argv[2]
    part = payload / "parts" / token
    assert (payload / "READY").is_file() and (part / "fits").is_dir()
    refs = read(RUN / "semantic-references.json")
    engine.initialize()
    funcs = {"tan": np.tan, "tanh": np.tanh, "cot": lambda x: np.cos(x) / np.sin(x)}
    engine.rounding.FUNCTIONS.update(funcs)
    engine.COMPILED_GLOBALS.update(funcs)
    engine.rounding.previous.check.base.REFERENCES.update(refs)
    source = part / f"terminal-{token}.jsonl.gz"
    with gzip.open(source, "rt") as stream:
        grouped = defaultdict(list)
        for line in stream:
            row = json.loads(line)
            fit = row["result"]
            key = fit["task_id"]
            if fit.get("component") is not None:
                key += f"__component-{fit['component']}"
            grouped[key].append(row)
    jobs = [(key, refs[key], rows, payload, part) for key, rows in grouped.items()]
    assert jobs
    output = part / f"semantic-{token}.jsonl.gz"
    cpus = physical_cpus()
    if not cpus:
        raise RuntimeError("Formula audit requires at least one complete physical core")
    os.sched_setaffinity(0, cpus)
    limit = min(24, len(cpus), len(jobs))
    print(token, "physical workers", limit, "datasets", len(jobs), flush=True)
    counts = Counter()
    temp = output.with_suffix(".part")
    with ProcessPoolExecutor(max_workers=limit) as pool, gzip.open(temp, "wt", compresslevel=3) as stream:
        for batch in pool.map(task_job, jobs):
            for row in batch:
                counts[row["status"]] += 1
                stream.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
    assert sum(counts.values()) == sum(map(len, grouped.values()))
    temp.replace(output)
    durable = RUN / output.name
    copy = durable.with_suffix(".part")
    with (RUN / "shared-io.lock").open("a") as lock:
        fcntl.lockf(lock, fcntl.LOCK_EX)
        copy.write_bytes(output.read_bytes())
        copy.replace(durable)
    print(token, dict(counts), flush=True)


if __name__ == "__main__":
    main()
