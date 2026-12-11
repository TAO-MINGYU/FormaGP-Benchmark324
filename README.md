# FormaGP 324-task benchmark

This repository contains the reproducibility materials for the 324-task study
in *Genetic programming for symbolic regression with FormaGP and
FormaGPCore.jl*. It covers the seven-method 900-second comparison and the
four-method 300- and 600-second comparisons. The historical 900-second FormaGP
configuration was a Round 9 development snapshot. FormaGP's two shorter runs
used the same frozen configuration corresponding to version 0.1.0.

## Get the data and final results

Download the [paper-reproduction release](https://github.com/TAO-MINGYU/FormaGP-Benchmark324/releases/tag/paper-reproduction).
The input archive contains the exact 1,101 documented train, validation, and
test CSVs for 367 scalar targets and 324 logical tasks. It expands to
`data/tabular/` and `data/ode/`. The task index and file hashes are in
[`data/`](data/). Source terms and attribution are in [Data sources](data/SOURCES.md).

| Requested search budget | Methods | Planned scalar fits |
| --- | --- | ---: |
| 300 s | FormaGP, PySR, Operon, DSR | 14,680 |
| 600 s | FormaGP, PySR, Operon, DSR | 14,680 |
| 900 s | FormaGP, PySR, Operon, DSR, AI Feynman 2.0, gplearn, TF4SR | 25,690 |

The three compressed result files contain one archived outcome per scalar
slot, including inapplicable and invalid cases. The 300- and 600-second
archives and the main 900-second baselines retain selected expressions,
metrics and frontier digests wherever the original terminal record exposes
them. The 900-second FormaGP and Operon records come from their separately
scored archives. Full binary checkpoints, individual prediction arrays and
complete original candidate stores are larger than the released result
records. Their presence or hashes are recorded where available.

## Verify the paper tables

The [task scores](results/) and method-eligibility and recovery flags in this
repository are sufficient to regenerate the manuscript tables. The budget
scorecard and task-class results preserve the same denominators as the paper.
Run the following after downloading the release assets to the repository root.

```sh
sha256sum -c SHA256SUMS
sha256sum -c ASSETS.sha256
tar --zstd -xf frozen-inputs.tar.zst
sha256sum -c data/INPUTS.sha256
python scripts/rebuild_tables.py --output /tmp/formagp-324-recomputed.csv
python scripts/plot_search_budgets.py results/budget-scorecard.csv /tmp/formagp-324-budgets.pdf
```

Table verification uses Python 3.11 or later. The plot command also requires
Matplotlib. The table script verifies the manuscript's 900-second
task-class table and the three-budget four-method scorecard against the
published task records. This is an exact report replay from the adjudicated
archive. Native search reruns are a separate procedure.

## Rerun individual searches

[Protocol](protocol/) contains the request manifests, seeds, exact comparison
policy files and configuration pins. [Software](software/) identifies the
solver versions, source revisions, dependencies and native build receipts.
[Replay and reruns](REPRODUCE.md) describes the original runner layout and
which runtime assets are needed to rerun the different arms.

## Companion benchmarks

The [96 designed tasks](https://github.com/TAO-MINGYU/FormaGP-Benchmark96) and the
[five mechanism studies](https://github.com/TAO-MINGYU/FormaGP-Mechanism-Benchmarks)
have their own frozen data and result archives. Together with this repository,
they cover the three benchmark sections of the manuscript.
