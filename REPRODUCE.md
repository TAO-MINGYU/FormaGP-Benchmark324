# Replaying the report and rerunning search

`scripts/rebuild_tables.py` regenerates the manuscript's aggregate and
task-class results from the stored adjudications. `scripts/plot_search_budgets.py`
plots the matched short budgets and the separate historical 900-second
reference. Both operate on archived outcomes and execute no fits. The
release assets contain the exact data and final fit records needed for
independent analysis.

## Recorded execution

The archived request manifests store the actual method identifiers (including
the historical internal identifier for FormaGP), task and ODE component,
random seed, input hashes, resource track and requested search budget. At
each budget the policy bytes in `protocol/<budget>s/comparison-policy.json`
match the recorded SHA-256.

- `scripts/runner/` contains the benchmark worker, candidate checkpoint
  handling, fit supervisor and method adapters used for the short-budget runs.
- `scripts/original/short-budget/` preserves the per-fit launcher, pool,
  scoring rules, and native recovery review workflow.
- `scripts/original/b7-900s/`, `formagp-round9/` and `operon-900s/` preserve
  the corresponding historical campaign scripts. Machine-local paths in
  these orchestration scripts are shown as path placeholders.
- `scripts/original/comparison-rules/` contains the two task-level vote rules.
  The native checks use the frozen reference expressions and probe policy.

To reproduce a native fit, extract the input archive into a run directory.
Build the recorded environment for the chosen method and populate its source
directory from `software/provenance/upstream-source-lock.json`. Place the
matching policy at
`scripts/runner/manifests/formal/fair-comparison-v2.json` in a scratch copy
of the adapter. Select a request from the matching archive and point its
`data` and `source_root` fields at the extracted inputs and the local source
directory, respectively. Preserve all scientific fields and the input
hashes. Run the archived launcher with one logical thread on a reserved
physical core. The pool and Slurm scripts document the original batch layout.

Exact historical FormaGP native reruns require the runtime snapshots
identified by the protocol records, and DSR and TF4SR require their pinned
source and applicable environment or model assets. Publicly distributed
solver releases and historical runtime identities are tracked separately in
`software/`. The exact report can be checked from this archive independently
of those runtime dependencies.
