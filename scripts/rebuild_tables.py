"""Rebuild the published benchmark tables from archived task-level scores."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
METHODS = ("FormaGP", "PySR", "Operon", "DSR", "AI Feynman 2.0", "gplearn", "TF4SR")
GROUPS = ("all", "analytic", "ode", "prediction")
OUTCOMES = ("win", "tie", "loss", "undecided")


def group(task):
    if task.startswith("odebench-"):
        return "ode"
    if task.startswith("srbench-"):
        return "prediction"
    return "analytic"


def tables(record):
    budget = record["budget_seconds"]
    tasks = record["tasks"]
    assert len(tasks) == 324 and len(record["seed_ids"]) == 10
    expected_methods = METHODS if budget == 900 else METHODS[:4]
    assert set(record["scalar_status_counts"]) == set(expected_methods)
    for selection in GROUPS:
        subset = [row for task, row in tasks.items() if selection == "all" or group(task) == selection]
        for method in expected_methods:
            valid = [row for row in subset if row["methods"][method]["applicable"]]
            scores = [row["methods"][method] for row in valid]
            recovery = Counter()
            for row in scores:
                assert len(row["seed_errors"]) == 10
                recovery.update(row["semantic_seed_counts"])
            assert recovery.total() == len(scores) * 10
            eligible_reference = recovery["recovered"] + recovery["not_recovered"] + recovery["unknown"]
            votes = {}
            if method != "FormaGP":
                for criterion in ("prediction", "recovery_first"):
                    count = Counter(r["formagp_votes"][method][criterion] for r in valid)
                    assert set(count) <= set(OUTCOMES) and sum(count.values()) == len(scores)
                    votes.update({f"{criterion}_{k}": count[k] for k in OUTCOMES})
            yield {
                "budget_seconds": budget,
                "group": selection,
                "method": method,
                "applicable_tasks": len(scores),
                "prediction_denominator": len(scores) * 10,
                "finite_predictions": sum(r["valid_seed_count"] for r in scores),
                "selected_nrmse_le_0_1": sum(r["nrmse_le_0_1_seed_count"] for r in scores),
                "formula_denominator": eligible_reference,
                "formula_recovered": recovery["recovered"],
                "formula_undecided": recovery["unknown"],
                "tasks_recovered_at_least_once": sum(r["recovered"] > 0 for r in scores),
                "tasks_recovered_all_ten": sum(r["recovered"] == 10 for r in scores),
                **{f"{criterion}_{k}": votes.get(f"{criterion}_{k}", "")
                   for criterion in ("prediction", "recovery_first") for k in OUTCOMES},
            }


def check_scorecard(root, rows):
    actual = {(r["budget_seconds"], r["method"]): r for r in rows if r["group"] == "all"}
    with (root / "results/budget-scorecard.csv").open(newline="") as stream:
        for expected in csv.DictReader(stream):
            row = actual[int(expected["search_budget_seconds"]), expected["method"]]
            for k in ("formula_denominator", "prediction_denominator", "formula_recovered",
                      "formula_undecided", "selected_nrmse_le_0_1", "tasks_recovered_at_least_once",
                      "tasks_recovered_all_ten"):
                assert row[k] == int(expected[k]), (row["budget_seconds"], row["method"], k)
            if row["method"] != "FormaGP":
                for criterion in ("prediction", "recovery_first"):
                    for outcome in OUTCOMES[:3]:
                        k = f"{criterion}_{outcome}"
                        assert row[k] == int(expected[f"formagp_{k}"]), (row["budget_seconds"], row["method"], k)

    old_method = dict(zip(METHODS, ("formagp", "pysr", "operon", "dsr", "ai_feynman_2", "gplearn", "tf4sr"), strict=True))
    old = {(r["group"], old_method[r["method"]]): r for r in rows if r["budget_seconds"] == 900}
    with (root / "results/900s/manuscript-scores-by-class.csv").open(newline="") as stream:
        for expected in csv.DictReader(stream):
            row = old[expected["group"], expected["method"]]
            fields = {"applicable_tasks": "eligible_tasks", "formula_recovered": "equivalent",
                      "formula_denominator": "with_reference", "prediction_denominator": "eligible_task_seeds",
                      "finite_predictions": "finite", "selected_nrmse_le_0_1": "nrmse_le_0_1"}
            for key, original in fields.items():
                assert row[key] == int(expected[original]), (row["group"], row["method"], key)
            if row["method"] != "FormaGP":
                for criterion, origin in (("prediction", "prediction"), ("recovery_first", "recovery")):
                    for outcome in OUTCOMES[:3]:
                        assert row[f"{criterion}_{outcome}"] == int(expected[f"{origin}_{outcome}"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for budget in (300, 600, 900):
        path = args.root / "results" / f"{budget}s" / "task-scores.json"
        rows.extend(tables(json.loads(path.read_text())))
    check_scorecard(args.root, rows)
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Verified both published scorecards and wrote {len(rows)} rows to {args.output}.")


if __name__ == "__main__":
    main()
