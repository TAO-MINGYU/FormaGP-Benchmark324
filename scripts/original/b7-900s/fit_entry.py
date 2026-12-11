"""Run one frozen request with exactly one logical thread of its reserved core."""
import json
import os
from pathlib import Path
import sys

from benchmark_mysr.external import fair, runner


def main():
    if len(os.sched_getaffinity(0)) != 1:
        raise RuntimeError("Expected one CPU per solver process")
    root, cache, request_path, output = (Path(arg) for arg in sys.argv[1:])
    request = json.loads(request_path.read_text())
    request["data"] = str(root / request["data"])
    request["source_root"] = str(cache / "sources")
    policy = fair.protocol(request)
    assert request["budget"] == policy["tracks"][request["resource_track"]]
    if request["method"] == "mysr":
        from b7_mysr_fit import supervised

        os.environ["PYTHON_JULIACALL_EXE"] = str(root / "env_mysr/opt/julia-1.10.3/bin/julia")
        os.environ["PYTHON_JULIACALL_PROJECT"] = str(root / "project")
        configured = output.parent / "portable-absolute-request.json"
        configured.write_text(json.dumps(request) + "\n")
        return supervised(configured, output)
    for name in ("JULIA_PROJECT", "JULIA_LOAD_PATH", "JULIA_DEPOT_PATH", "JULIA_PYTHONCALL_EXE",
                 "PYTHON_JULIACALL_EXE", "PYTHON_JULIACALL_PROJECT"):
        os.environ.pop(name, None)
    runner.run(request, output, cache, startup_seconds=None, scoring_seconds=None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
