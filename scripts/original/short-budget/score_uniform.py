"""Aggregate four native methods on frozen 600-second clean inputs and seeds."""
from collections import Counter, defaultdict
from itertools import chain
import gzip
import json
import math
from pathlib import Path
import runpy
import statistics
import sys

HERE = Path(__file__).resolve().parent
BENCHMARKS = Path('/path/to/experiment-workspace/MySR_Benchmark')
RULES = runpy.run_path(str(BENCHMARKS / "20261107-broad-projection-01a18151/tools/compare_broad.py"))
VOTE = {-1: "loss", 0: "tie", 1: "win"}
ENGINEERING_FLOOR = 1e-6


def read(path):
    return json.loads(path.read_text())


def jsonl(path):
    open_stream = gzip.open if path.suffix == ".gz" else open
    with open_stream(path, "rt") as stream:
        for line in stream:
            yield json.loads(line)


def error(result, request):
    if not result["selected_expression"]:
        return math.inf
    primary = "test_clean_score" if request["ground_truth_available"] else "test_score"
    names = {"train_score", "validation_score", "test_score", primary}
    scores = [result.get(name) or {} for name in names]
    if any(not math.isfinite(RULES["number"](r.get(metric)))
           for r in scores for metric in ("mse", "nrmse")):
        return math.inf
    return RULES["number"](result[primary]["nrmse"])


def collect(study, include_semantics, native_review=False):
    methods = study["methods"]
    parts = read(HERE / "parts.json")
    results = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    audits = {}
    recorded = set()
    if include_semantics:
        for node in study["nodes"]:
            planned_review = set()
            for row in jsonl(HERE / f"semantic-votes-{node}.jsonl.gz"):
                assert row["fit_id"] not in audits
                audits[row["fit_id"]] = row
                if row["status"] == "unknown" or (row["status"] == "recovered" and row["fit_id"].endswith("-gplearn")):
                    planned_review.add(row["fit_id"])
            if native_review:
                for row in jsonl(HERE / f"native-review-{node}.jsonl.gz"):
                    planned_review.remove(row["fit_id"])
                    audits[row["fit_id"]] = row
                assert not planned_review, (node, len(planned_review))
        if native_review:
            pending = {fit_id for fit_id, row in audits.items() if row["status"] == "unknown"}
            for row in jsonl(HERE / "native-review-resolutions.jsonl.gz"):
                pending.remove(row["fit_id"])
                audits[row["fit_id"]] = row
            assert not pending, len(pending)

    status = defaultdict(Counter)
    wall_seconds = defaultdict(list)
    for node, packet in study["nodes"].items():
        rows = {row["fit_id"]: row for row in jsonl(HERE / f"fits-{node}.jsonl")}
        assert len(rows) == packet["fits"]
        rows_seen = set()
        receipts = (jsonl(HERE / f"terminal-{node}-{part:03d}.jsonl.gz") for part in range(parts[node]))
        for row in chain.from_iterable(receipts):
            fit_id = row["fit_id"]
            assert fit_id not in recorded
            req = rows[fit_id]["request"]
            r = row["result"]
            for key in ("method", "task_id", "seed", "budget", "comparison_protocol_sha256", "variant"):
                assert r[key] == req[key], (fit_id, key)
            assert r["data_hashes"] == req["expected_data_hashes"] and r.get("component") == req.get("component")
            assert row["placement"]["node"] == node
            method = req["method"]
            status[method][r["status"]] += 1
            wall_seconds[method].append(r["elapsed_seconds"])
            evidence = audits.get(fit_id, {"status": "unmeasured"})
            results[req["task_id"]][method][req["seed"]].append({
                "component": req.get("component"), "node": node,
                "applicable": r["status"] != "not_applicable", "error": error(r, req),
                "recovery": evidence["status"],
            })
            recorded.add(fit_id)
            rows_seen.add(fit_id)
        assert rows_seen == rows.keys()
    assert len(recorded) == study["fits"] and set(results) == set(study["task_ids"])
    if include_semantics:
        assert audits.keys() == recorded
    assert set(methods) == status.keys() and all(sum(counts.values()) == study["scalar_slots_per_method"]
                                                for counts in status.values())
    return results, status, {m: statistics.median(data) for m, data in wall_seconds.items()}


def summarize_task(by_method, seeds):
    output = {}
    common_ids = {}
    for method, runs_by_seed in by_method.items():
        assert sorted(runs_by_seed) == seeds
        values, semantic = [], Counter()
        applicable = True
        for seed in seeds:
            rows = runs_by_seed[seed]
            mask = {(r["component"], r["node"]) for r in rows}
            if seed not in common_ids:
                common_ids[seed] = mask
            assert mask == common_ids[seed] and len(mask) == len(rows)
            applicable &= all(r["applicable"] for r in rows)
            values.append(statistics.mean(r["error"] for r in rows))
            states = {r["recovery"] for r in rows}
            if states == {"recovered"}:
                semantic["recovered"] += 1
            elif "not_recovered" in states:
                semantic["not_recovered"] += 1
            elif states == {"no_truth"}:
                semantic["no_truth"] += 1
            elif states == {"not_applicable"}:
                semantic["not_applicable"] += 1
            else:
                semantic["unknown"] += 1
        output[method] = {
            "applicable": applicable,
            "valid_seed_count": sum(map(math.isfinite, values)),
            "nrmse_le_0_1_seed_count": sum(v <= .1 for v in values),
            "seed_errors": values, "error": RULES["dist"](values),
            "recovered": semantic["recovered"], "unknown": semantic["unknown"],
            "semantic_seed_counts": semantic,
        }
    return output


def paired(left, right, formula_first, no_truth):
    if not left["applicable"] or not right["applicable"]:
        return "not_applicable"
    both_effectively_exact = max(left["error"]["Q75"], right["error"]["Q75"]) <= ENGINEERING_FLOOR
    if not formula_first or no_truth:
        return "tie" if both_effectively_exact else VOTE[RULES["rmse_vote"](left["error"], right["error"])]
    a, b = left, right
    if both_effectively_exact:
        exact_for_vote = {"N": 10, "Q25": 0, "median": 0, "Q75": 0}
        a, b = (dict(summary, error=exact_for_vote) for summary in (left, right))
    allowed = RULES["possible_votes"](a, b, "recovery_first")
    return VOTE[allowed[0]] if len(allowed) == 1 else "undecided"


def write_report(study, data, status, elapsed, include_semantics, native_review=False):
    tasks = {}
    methods = study["methods"]
    summary = {method: Counter() for method in methods if method != "mysr"}
    common = {method: Counter() for method in summary}
    semantic = {method: Counter() for method in summary}
    for task, row in sorted(data.items()):
        assert set(row) == set(methods)
        methods_on_task = summarize_task(row, study["seeds"])
        common_task = all(r["applicable"] for r in methods_on_task.values())
        votes = {}
        for method in summary:
            left = methods_on_task["mysr"]
            right = methods_on_task[method]
            prediction = paired(left, right, False, True)
            summary[method][prediction] += 1
            if common_task:
                common[method][prediction] += 1
            row_vote = {"prediction": prediction}
            if include_semantics:
                formula = paired(left, right, True, task.startswith("srbench-"))
                semantic[method][formula] += 1
                row_vote["recovery_first"] = formula
            votes[method] = row_vote
        tasks[task] = {"all_applicable": common_task, "methods": methods_on_task, "mysr_votes": votes}

    report = {
        "study": study, "folded_ode": "mean NRMSE per seed over every component; every system gets one vote",
        "method_status_counts": status, "method_median_measured_wall_seconds": elapsed,
        "comparison": {"test_prediction": summary, "test_prediction_common_all_four": common},
        "engineering_floor_for_both_NRMSE_Q75": ENGINEERING_FLOOR,
        "tasks": tasks,
    }
    if include_semantics:
        report["comparison"]["recovery_first"] = semantic
    name = "uniform-324-comparison.json" if include_semantics else "uniform-324-prediction-comparison.json"
    if native_review:
        report["semantic_review"] = "native operators for pending formulas"
        name = "uniform-324-native-comparison.json"
    (HERE / name).write_text(json.dumps(RULES["strict"](report), indent=2, allow_nan=False) + "\n")
    print(json.dumps(report["comparison"], indent=2))


def main():
    study = read(HERE / "study.json")
    native_review = "--native-review" in sys.argv[1:]
    include_semantics = all((HERE / f"semantic-votes-{node}.jsonl.gz").exists() for node in study["nodes"])
    if native_review:
        assert include_semantics
    results, status, elapsed = collect(study, include_semantics, native_review)
    write_report(study, results, status, elapsed, include_semantics, native_review)


if __name__ == "__main__":
    main()
