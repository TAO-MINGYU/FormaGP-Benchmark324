# Software and configurations

| Method | Recorded identity |
| --- | --- |
| FormaGP, 300/600 s | Frozen 0.1.0-equivalent source with original runtime metadata. Frontend commit starts at `4c848524`, Core commit at `91b09551`. The recorded wheel, full commits, runtime module version and package paths are in the corresponding protocol receipts. |
| FormaGP, 900 s | Round 9 development snapshot. Frontend build uses historical version 0.2.3. The Core is identified by its source-archive SHA-256. Full identities appear in [the Round 9 record](../protocol/900s/formagp-round9.json). |
| PySR | PySR 2.0.0b3, SymbolicRegression.jl 2.0.0-beta.8, Julia 1.10.3. |
| Operon | PyOperon 0.6.1 with the native double-precision build. The short-budget and historical rerun fingerprints appear in their respective protocol receipts. |
| DSR | Deep Symbolic Optimization PyTorch checkout `85f88faf3ff95636f0011764b30e13f7bb82b54c`, Torch 2.3.1. |
| AI Feynman 2.0 | Installed distribution `aifeynman==2.0.7` with the recorded Fortran backend. |
| gplearn | `gplearn==0.4.2`. |
| TF4SR | Transformer4SR checkout `2cd6748ba3a848b09ac2d06a78045dac32e7b083` and the checkpoint digest listed in the provenance. |

The [provenance](provenance/) directory records source URLs, package versions,
and the TF4SR checkpoint and Operon binary identities. The
[environment locks](environments/) preserve the external baselines' Python and
Julia dependencies. The older B7 Operon environment record identifies its
base package. The double-precision native extension used in this study is
identified separately by the per-campaign receipts.
