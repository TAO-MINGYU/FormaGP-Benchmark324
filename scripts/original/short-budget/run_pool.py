"""Run all paired methods for each assigned slot on a node-local data tree."""
from collections import Counter, deque
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import shutil
import time

TOPOLOGY = Path("/sys/devices/system/cpu")


def dump(path, payload):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(json.dumps(payload, separators=(",", ":")) + "\n")
    tmp.replace(path)


def physical_cpus():
    allowed = set(os.sched_getaffinity(0))
    reserved = {255, 511} if socket.gethostname().split(".")[0] == "carbon" else set()
    result = []
    for cpu in sorted(allowed - reserved):
        label = (TOPOLOGY / f"cpu{cpu}/topology/thread_siblings_list").read_text().strip()
        siblings = set()
        for group in label.split(","):
            ends = list(map(int, group.split("-")))
            siblings.update(range(ends[0], ends[-1] + 1))
        if len(siblings) == 2 and siblings <= allowed - reserved and cpu == min(siblings):
            result.append(cpu)
    return result


def memory_available_gib():
    with Path("/proc/meminfo").open() as stream:
        return next(int(line.split()[1]) / 1024**2 for line in stream if line.startswith("MemAvailable:"))


def runtime_env(root):
    common = dict(os.environ)
    native = dict(common, PYTHONPATH=f"{root}/adapter:{root}/launcher:{root}/supervisor-deps")
    external = dict(common, PYTHONPATH=str(root / "external-adapter"))
    for name in list(external):
        if name.startswith(("JULIA_", "PYTHON_JULIA", "MYSR_")):
            external.pop(name)
    external["JULIA_NUM_THREADS"] = "1"
    return native, external


def launch(root, part_root, cache, cpu, row, environment):
    fit = part_root / "fits" / row["fit_id"]
    fit.mkdir(parents=True, exist_ok=True)
    output = fit / "result"
    request_path = fit / "request-portable.json"
    dump(request_path, row["request"])
    native = row["request"]["method"] == "mysr"
    interpreter = root / ("env_formagp/bin/python" if native else "supervisor/bin/python")
    args = [
        "taskset", "-c", str(cpu), str(interpreter),
        str(root / "fit_entry.py"), str(root), str(cache), str(request_path), str(output),
    ]
    with (fit / "launcher.log").open("w") as log:
        job = subprocess.Popen(args, cwd=fit, env=environment[0 if native else 1], stdout=log, stderr=subprocess.STDOUT)
    dump(fit / "placement.json", {
        "node": socket.gethostname().split(".")[0], "cpu": cpu, "slurm_job_id": os.environ["SLURM_JOB_ID"],
    })
    return job


def terminal(root, row):
    fit = root / "fits" / row["fit_id"]
    result_path = fit / "result/result.json"
    if not result_path.exists():
        return None
    result = json.loads(result_path.read_text())
    request = row["request"]
    for key in ("method", "task_id", "seed", "budget", "comparison_protocol_sha256"):
        if result[key] != request[key]:
            raise ValueError(f"Mismatched result {row['fit_id']}: {key}")
    assert result.get("component") == request.get("component")
    assert result["data_hashes"] == request["expected_data_hashes"]
    return result


def main():
    run, root, cache = (Path(arg) for arg in sys.argv[1:4])
    part, part_count = map(int, sys.argv[4:6])
    node = socket.gethostname().split(".")[0]
    token = f"{node}-{part:03d}"
    part_root = root / "parts" / token
    part_root.mkdir(parents=True, exist_ok=True)
    study = json.loads((root / "study.json").read_text())
    assert (root / "READY").exists()
    manifest = root / f"fits-{node}.jsonl"
    assert hashlib.sha256(manifest.read_bytes()).hexdigest() == study["nodes"][node]["sha256"]
    with manifest.open() as stream:
        rows = [json.loads(line) for line in stream]
    assert part == 0 and part_count == 1 and len(rows) == study["nodes"][node]["fits"]
    assert {row["request"]["method"] for row in rows} == set(study["methods"])
    environment = runtime_env(root)
    cpus = physical_cpus()
    if len(cpus) < 2:
        raise RuntimeError("Slurm affinity has fewer than two complete core allocations")
    os.sched_setaffinity(0, {cpus[0]})
    free = deque(cpus[1:])
    finished = {}
    queue = deque()
    formagp = deque()
    for row in rows:
        result = terminal(part_root, row)
        if result is not None:
            finished[row["fit_id"]] = result["status"]
        elif row["request"]["method"] == "mysr":
            formagp.append(row)
        else:
            queue.append(row)
    active = {}
    failures = []
    node_status = run / f"progress-{token}.json"
    local_receipt = part_root / f"terminal-{token}.jsonl.gz"

    def status(state):
        dump(node_status, {
            "state": state, "node": node, "job_id": os.environ["SLURM_JOB_ID"],
            "part": part, "part_count": part_count,
            "time": datetime.now(timezone.utc).isoformat(),
            "allocated_physical_cores": len(cpus), "worker_slots": len(cpus) - 1,
            "completed": len(finished), "assigned": len(rows), "pending": len(queue) + len(formagp),
            "active": len(active), "active_methods": Counter(row["request"]["method"] for _, row in active.values()), "status_counts": Counter(finished.values()),
            "formagp_release_ready": (root / "FORMAGP-READY").exists(),
            "infrastructure_errors": failures, "available_memory_gib": round(memory_available_gib(), 1),
        })

    status("running")
    print(f"{node} physical cores {len(cpus)} workers {len(cpus) - 1} assigned {len(rows)}", flush=True)
    next_status = time.monotonic() + 10
    launched = 0
    while queue or formagp or active:
        for cpu, (process, row) in list(active.items()):
            code = process.poll()
            if code is None:
                continue
            active.pop(cpu)
            free.append(cpu)
            result = terminal(part_root, row) if code == 0 else None
            if result is None:
                failures.append({"fit_id": row["fit_id"], "launcher_exit": code})
            else:
                finished[row["fit_id"]] = result["status"]
        formagp_ready = bool(formagp and (root / "FORMAGP-READY").exists())
        launch_queue = queue
        if formagp_ready and (not queue or launched % 7 == 1):
            launch_queue = formagp
        if len(failures) < 7 and launch_queue and free and memory_available_gib() >= 60:
            cpu = free.popleft()
            row = launch_queue.popleft()
            active[cpu] = launch(root, part_root, cache, cpu, row, environment), row
            launched += 1
            time.sleep(0.15)
        elif active:
            time.sleep(1)
        elif formagp and not formagp_ready and not (root / "FORMAGP-FAILED").exists():
            time.sleep(5)
        elif queue or formagp:
            status("infra_failures" if failures else "insufficient_available_memory")
            raise RuntimeError(f"{node}: pending fits and no active workers")
        if time.monotonic() >= next_status:
            status("running")
            next_status = time.monotonic() + 60
    if failures:
        status("infra_failures")
        raise RuntimeError(f"{node}: {len(failures)} incomplete fits")
    with gzip.open(local_receipt, "wt", compresslevel=3) as stream:
        for row in rows:
            fit_id = row["fit_id"]
            result = terminal(part_root, row)
            placement = json.loads((part_root / "fits" / fit_id / "placement.json").read_text())
            stream.write(json.dumps({"fit_id": fit_id, "result": result, "placement": placement},
                                    separators=(",", ":")) + "\n")
    ready_receipt = run / local_receipt.name
    copied = ready_receipt.with_suffix(".part")
    with (run / "shared-io.lock").open("a") as lock:
        fcntl.lockf(lock, fcntl.LOCK_EX)
        shutil.copyfile(local_receipt, copied)
        copied.replace(ready_receipt)
    status("all_fits_terminal")


if __name__ == "__main__":
    main()
