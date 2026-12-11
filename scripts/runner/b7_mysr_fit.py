"""Run MySR through the native-CSV scoring path used for B7 PySR."""

import json
import os
from pathlib import Path
import sys
from functools import wraps


MYSR_SEARCH_OPTIONS = {"optimizer_algorithm": "LeastSquaresBFGS", "feature_sampling": "relevance"}


def main(request_file):
    from benchmark_mysr.external import solvers, worker
    from benchmark_mysr.external.fair import protocol

    request = json.loads(Path(request_file).read_text())
    if request.get("recover_pysr_candidates"):
        sys.argv = [sys.argv[0], request_file]
        return worker.main()

    from mysr import MySRRegressor
    from juliacall import Main as jl
    import mysr

    policy = protocol(request)
    assert request["method"] == "mysr" or os.environ.get("MYSR_B7_SUPERVISED") == "1"
    if not request.get("synthetic_smoke"):
        assert request["budget"] == policy["tracks"][request["resource_track"]]
    assert len(os.sched_getaffinity(0)) == 1
    jl.seval("using MySRCore")
    paths = {
        "frontend": str(Path(mysr.__file__).resolve()),
        "core": str(Path(str(jl.seval("pathof(MySRCore)"))).resolve()),
    }
    assert Path(paths["frontend"]).is_relative_to(Path(os.environ["MYSR_FRONTEND_ROOT"]).resolve())
    assert Path(paths["core"]).is_relative_to(Path(os.environ["MYSR_CORE_ROOT"]).resolve())

    # The B7 worker names its common GP CSV path "pysr". It calls this bound
    # MySR class for the synthetic warmup and the only scientific search.
    solvers.prepare = lambda _method, _source_root: MySRRegressor
    init = MySRRegressor.__init__

    @wraps(init)
    def configured_init(self, *args, **kwargs):
        return init(self, *args, **(MYSR_SEARCH_OPTIONS | kwargs))

    MySRRegressor.__init__ = configured_init
    scoring_request = dict(request, method="pysr", source_root=os.getcwd())
    worker.dump("scoring-request.json", scoring_request)
    sys.argv = [sys.argv[0], "scoring-request.json"]
    result = worker.main()
    path = Path("worker-result.json")
    stored = json.loads(path.read_text())
    details = stored.get("details", {})
    if details.get("frontier_kind") == "completed_native_pysr_hof_csv":
        details["frontier_kind"] = "completed_native_mysr_hof_csv"
    stored.update(method="mysr", runtime_paths=paths, mysr_search_options=MYSR_SEARCH_OPTIONS,
                  synthetic_smoke=bool(request.get("synthetic_smoke")))
    worker.dump(path, stored)
    print(json.dumps({key: stored.get(key) for key in
                      ("method", "status", "frontier_count", "search_seconds", "runtime_paths")}), flush=True)
    return result


def supervised(request_file, output_directory):
    from benchmark_mysr.external import runner

    request = json.loads(Path(request_file).read_text())
    assert request["method"] == "mysr"
    envelope = dict(request, method="pysr")
    env = dict(os.environ, MYSR_B7_SUPERVISED="1", MYSR_B7_PYTHON=sys.executable)
    shim = Path(__file__).with_name("b7_worker_entry.sh")
    runner.environment = lambda _method, _env_root, _code_root: (shim, env)
    result = runner.run(envelope, output_directory, Path(sys.executable).parent.parent,
                        startup_seconds=600, scoring_seconds=None)
    result.update(method="mysr", method_id="mysr", supervisor_dispatch="native_pareto_csv",
                  environment_prefix=str(Path(sys.executable).parent.parent),
                  mysr_search_options=MYSR_SEARCH_OPTIONS)
    runner.dump(Path(output_directory) / "result.json", result)
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "--supervised":
        raise SystemExit(supervised(*sys.argv[2:]))
    raise SystemExit(main(sys.argv[1]))
