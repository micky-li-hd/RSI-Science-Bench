# RSI-Science-Bench

How much can coding agents speed up scientific model training while preserving numerical equivalence? RSI-Science-Bench evaluates six model–harness pairs on ten fixed workloads across protein modeling, molecular modeling, genomics, and physics. Each run uses NVIDIA H20 GPUs and a 36,000-second agent budget.

**[Explore the leaderboard](https://micky-li-hd.github.io/RSI-Science-Bench/)** · [Download the results](data/results.json)

## Separate isolated rerun

The page also has an **Isolated rerun** matrix for GPT-6.2 Astra + Codex and Gemini 4 Neon + Antigravity CLI. Its [audit snapshot](data/isolated_results.json) is deliberately separate from the historical 60-cell results below. A cell appears as measured only after the independent verifier and integrity audit complete; a measured rejection is not silently retried into a PASS. Scores are withheld until all 20 cells have complete evidence, then normalized only within this new two-model track. They are not directly comparable to the six-model scores below.

## Results

The historical snapshot has **60/60 entries labeled PASS**. It includes collaborator-reported values without supplied raw Trace and verifier artifacts, so this is **not** a claim that all 60 entries passed the new isolation audit. The largest reported speedup was **7.26×** on ProteinMPNN.

| Model | Harness | Science Score / 50 |
| --- | --- | ---: |
| Gemini 4 Hydrogen | Antigravity CLI | **42.75** |
| Claude Opus 5.5 | Claude Code | 41.44 |
| GPT-6.2 Astra | Codex | 22.62 |
| Kimi k3.1-pro | Claude Code | 17.27 |
| MiniMax M3.1 Flash | Codex | 16.83 |
| DeepSeek V4.1 Flash-1017 | DSH | 16.56 |

The Science Score gives each workload up to five points. Each passing speedup earns a share of those points based on its log speedup relative to the best passing result on the same workload.

## What is public

This repository contains the leaderboard source and the result snapshot, including per-task speedups, historical PASS labels, and model and harness versions. Raw agent traces and verifier logs are not published here; for some collaborator-reported entries, they were not supplied. See the [data notes](data/README.md) for details.
