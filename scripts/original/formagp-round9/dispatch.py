"""Use the original B7 runner with one independent fit per physical core."""

from collections import Counter, deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import time

from historical_pool import dump, memory_available_gib, physical_cpus


def start(root, python, runs, index, cpu):
    work = runs / str(index)
    evidence = work / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    command = ["taskset", "-c", str(cpu), python, str(root / "run_slot.py"),
               str(root), "uniform324", str(index), str(evidence)]
    with (evidence / "launcher.log").open("w") as log:
        process = subprocess.Popen(command, cwd=work, stdout=log, stderr=subprocess.STDOUT)
    return process, work


def finish(root, index, work, code):
    evidence = work / "evidence"
    (evidence / "EXIT.txt").write_text(f"{code}\n")
    archive = root / "results" / f"{index}.tar.gz"
    with tarfile.open(archive, "w:gz", compresslevel=3) as bundle:
        bundle.add(evidence, arcname=".")
    if code:
        status, complete = "launcher_failed", False
    else:
        result = json.loads((evidence / "result/result.json").read_text())
        stage = (result.get("stage") or {}).get("stage")
        complete = stage in ("search", "scoring") and isinstance(result.get("full_frontier"), str)
        status = result["status"]
    shutil.rmtree(work)
    return archive, status, complete


def publish(out, packets, chunk):
    final = out / "returns" / f"packet-{os.environ['SLURM_JOB_ID']}-{chunk:03d}.tar"
    temp = final.with_suffix(".part")
    with tarfile.open(temp, "w") as bundle:
        for archive in packets:
            bundle.add(archive, arcname=archive.name)
    temp.replace(final)
    packets.clear()


def main(root, out):
    assert socket.gethostname().split(".")[0] == "node2"
    assert (root / "READY").is_file()
    cpus = physical_cpus()
    assert len(cpus) == int(os.environ["SLURM_CPUS_PER_TASK"])
    os.sched_setaffinity(0, {cpus[0]})
    available = deque(cpus[1:])
    indices = [int(n) for n in (root / "indices.txt").read_text().split()]
    assert set(indices) == set(range(3670)) - {1, 2}
    assert len(indices) == 3668
    pending = deque(indices)
    active = {}
    completed = {}
    failed = []
    packets = []
    chunk = 0
    (out / "returns").mkdir(exist_ok=True)
    runs = root / "runs"
    python = str(root / "env_mysr/bin/python")
    totals = Counter()

    def progress(state):
        dump(out / "PROGRESS.json", {
            "time_utc": datetime.now(timezone.utc).isoformat(),
            "node": socket.gethostname(), "job": os.environ["SLURM_JOB_ID"],
            "state": state, "allocated_physical_cores": len(cpus),
            "worker_slots": len(cpus) - 1, "batch_indices": len(indices),
            "active": len(active), "pending": len(pending), "returned": len(completed),
            "completed_with_frontier": sum(completed.values()), "reused_prior_fits": 2,
            "status_counts": dict(totals), "missing_fits": failed,
        })

    dump(out / "PLACEMENT.json", {"coordinator": cpus[0], "worker_cpus": cpus[1:]})
    progress("starting")
    print(f"FITS_START workers={len(cpus)-1} fits={len(indices)}", flush=True)
    next_progress = time.monotonic() + 30
    while pending or active:
        for cpu, (index, process, work) in list(active.items()):
            code = process.poll()
            if code is None:
                continue
            del active[cpu]
            available.append(cpu)
            archive, status, valid = finish(root, index, work, code)
            packets.append(archive)
            totals[status] += 1
            completed[index] = valid
            if not valid:
                failed.append({"index": index, "status": status})
        if len(packets) >= 128:
            chunk += 1
            publish(out, packets, chunk)
        if (pending and available and totals["launcher_failed"] < 7
                and memory_available_gib() >= 40):
            cpu = available.popleft()
            index = pending.popleft()
            process, work = start(root, python, runs, index, cpu)
            active[cpu] = index, process, work
            time.sleep(0.15)
        elif active:
            time.sleep(0.5)
        elif pending:
            if packets:
                publish(out, packets, chunk + 1)
            progress("blocked_dispatch")
            raise RuntimeError("Pending fits without runnable workers")
        if time.monotonic() >= next_progress:
            progress("running")
            next_progress = time.monotonic() + 60
    if packets:
        publish(out, packets, chunk + 1)
    progress("missing_scientific_fits" if failed else "all_fits_complete")
    print(f"FITS_END returned={len(completed)} with_frontier={sum(completed.values())}", flush=True)
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(main(*(Path(arg) for arg in sys.argv[1:])))
