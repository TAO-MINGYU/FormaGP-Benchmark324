# Source and attribution

The archive uses the exact frozen splits from the FormaGP benchmark. The
materialization selects the registered tasks, fixes the train/validation/test
partitions, and stores normalized column names and the applicable targets.
The split hashes in `INPUTS.sha256` identify the bytes used by the runners.
Dataset source terms continue to apply.

| Origin | Logical tasks | Provenance |
| --- | ---: | --- |
| Keijzer, Korns, Nguyen and Vladislavleva functions | 39 | Synthetic data generated for this study from the equations cited in the manuscript |
| SRSD–Feynman | 218 | Original and irrelevant-variable datasets by Matsubara, Chiba, Igarashi and Ushiku. Frozen generator revision [7a002b4](https://github.com/omron-sinicx/srsd-benchmark/tree/7a002b4919f910976573ad43174a67517891c52a) |
| ODEBench | 53 | Numerically generated state/derivative samples from the published ODEBench systems. Frozen [ODEBench revision 4cab636](https://github.com/GPBench/ODEBench/tree/4cab6369135be24a6b15444f12671861fd32fd44), described by [d'Ascoli et al.](https://openreview.net/forum?id=TzoHLiGVMo) |
| SRBench 2025 | 14 | Six black-box and eight first-principles tasks from the frozen [SRBench protocol](https://github.com/cavalab/srbench/tree/dc3f6daa93bf10955df8775256a6f8644f38fd93) and [PMLB dataset revision](https://github.com/EpistasisLab/pmlb/tree/7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68/datasets) |

The SRSD authors published the six data subsets under CC BY 4.0. Attribution
follows [Rethinking Symbolic Regression Datasets and Benchmarks for Scientific Discovery](https://data.mlr.press/assets/pdf/v01-3.pdf)
and the [upstream dataset catalog](https://github.com/omron-sinicx/srsd-benchmark).
The original data are redistributed here as frozen CSV splits. See the
[CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/).

The PMLB dataset collection is released under the MIT license. Its pinned
license is included in [notices/PMLB-LICENSE.txt](notices/PMLB-LICENSE.txt).
The black-box source datasets are recorded with their upstream OpenML entries.

| Dataset | OpenML | OpenML license field |
| --- | --- | --- |
| SWD | [1028](https://www.openml.org/d/1028) | Public |
| USCrime | [1089](https://www.openml.org/d/1089) | Public |
| BNG low birth weight | [1193](https://www.openml.org/d/1193) | public domain |
| BNG echocardiogram months | [1199](https://www.openml.org/d/1199) | public domain |
| PM10 | [522](https://www.openml.org/d/522) | Public |
| Apnea | [557](https://www.openml.org/d/557) | Public |

SRBench tasks are scored for prediction in this campaign. The reference file
covers the 353 scalar targets used for formal recovery scoring, including all
components of the 53 ODEBench systems.
