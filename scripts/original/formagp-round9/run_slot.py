"""Run the frozen R7 native settings or the historical uniform-324 frontend settings."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys


def current(campaign, index, output):
    entry = campaign / "current"
    sys.path.insert(0, str(entry))
    from dispatch import stage_input

    task = json.loads((entry / "manifest.json").read_text())["tasks"][index]
    with (campaign / task["data_path"]).open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == task["data_sha256"]
    inputs = stage_input(task, campaign, output.parent)
    seeds = (17, 43, 59, 73, 101)
    invocations = output.parent / "fits.tsv"
    invocations.write_text("".join(
        f"{campaign / 'core'}\t{inputs}\t{output / task['task_id']}.{seed}\t{seed}\t20\n" for seed in seeds
    ))
    subprocess.run([os.environ["PYTHON_JULIACALL_EXE"], "--startup-file=no",
                    f"--project={campaign / 'project'}", str(entry / "fit_worker.jl"),
                    str(entry / "search.jl"), str(invocations)], check=True)
    assert all((output / f"{task['task_id']}.{seed}.run.tsv").is_file() for seed in seeds)
    return task["task_id"]


def uniform(campaign, index, output):
    from b7_mysr_fit import supervised

    with (campaign / "uniform324-requests.jsonl").open() as stream:
        row = json.loads(next(line for i, line in enumerate(stream) if i == index))
    request = row["request"]
    request["data"] = str(campaign / request["data"])
    request["source_root"] = str(campaign)
    request_path = output / "request.json"
    request_path.write_text(json.dumps(request) + "\n")
    supervised(request_path, output / "result")
    result = json.loads((output / "result/result.json").read_text())
    assert result["task_id"] == request["task_id"] and result["seed"] == request["seed"]
    assert result["data_hashes"] == request["expected_data_hashes"]
    return row["fit_id"]


if __name__ == "__main__":
    campaign, bank, index, output = sys.argv[1:]
    campaign, index, output = Path(campaign), int(index), Path(output)
    cpu, = os.sched_getaffinity(0)
    fit_id = (current if bank == "r7" else uniform)(campaign, index, output)
    receipt = {"fit_id": fit_id, "bank": bank, "index": index, "cpu": cpu, "host": platform.node(),
               "model": next(line.partition(":")[2].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                             if line.startswith("model name"))}
    (output / "placement.json").write_text(json.dumps(receipt) + "\n")
