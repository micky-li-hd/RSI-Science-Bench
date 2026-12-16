# RSI-Science-Bench

RSI-Science-Bench asks whether coding agents can accelerate fixed scientific
training workloads without changing the recorded numerical training result.
It spans ten tasks in protein modeling, molecular modeling, genomics and
scientific ML. The historical H20 matrix has six fixed Model × Harness pairs.

[Leaderboard](https://micky-li-hd.github.io/RSI-Science-Bench/) ·
[A100 rerun handoff](RUN_A100.md) ·
[Historical snapshot](data/results.json)

## A100 rerun: start here

The A100 experiment is a **new hardware track**, not an overwrite of the H20
results. It needs one 8×A100 80 GB node for Protenix; the other nine tasks use
one GPU each. Run **one 36,000-second agent attempt per Model × Harness × Task
cell**. Reference–candidate–reference timings are inside that single attempt,
not three independent agent attempts. Preserve failures and complete evidence.

1. Read [RUN_A100.md](RUN_A100.md) for the machine gate, six model/harness
   routes, bundle requirements, isolation checks, calibration and commands.
2. Clone this repo under `/opt/rsi-tools/RSI-Science-Bench`; the runnable
   source is in [scripts/](scripts/). Alternatively, download
   [a100-rerun-kit.tar.gz](a100-rerun-kit.tar.gz), verify it against
   [a100-rerun-kit.sha256](a100-rerun-kit.sha256), and extract it at that path.
   Both contain runner and contract code, but no credentials, checkpoints,
   task fixtures or Traces.
3. Obtain the reviewed `rsi-science-frozen-v1` bundle **privately** from the
   organizer and verify its manifests. Cloning GitHub alone is **not enough**.
4. Use a host-loopback relay supporting the **exact underlying model revisions**
   and routes. The previously shared relay supports GPT-6.2 Astra and Gemini
   4 Neon, not all six historical rows or Gemini 4 Hydrogen. Do not silently
   substitute models or use the old AIHub key. Feed the relay token only via
   stdin to the root supervisor.
5. Calibrate two unchanged full-size controls per task on A100, then run every
   cell from a clean workspace. The agent is isolated from other trials and
   host secrets; a separate network-disabled verifier checks its candidate.

If an endpoint, artifact or runtime is unavailable, record that cell as
pending/infrastructure-blocked. A valid but slow or incorrect trial is a real
result, not a reason to cherry-pick another attempt. A100 scores will be
computed only from audited A100 evidence and shown separately.

## Historical results and provenance

The H20 snapshot has **60/60 entries labeled PASS**, including
collaborator-reported speedups with no supplied raw Trace or independent
verifier artifacts. These are historical reported labels, **not** a claim
that all 60 passed the new isolation audit. The largest reported speedup is
7.26× on ProteinMPNN.

| Model | Harness | Historical Science Score / 50 |
| --- | --- | ---: |
| Gemini 4 Hydrogen | Antigravity CLI | 42.75 |
| Claude Opus 5.5 | Claude Code | 41.44 |
| GPT-6.2 Astra | Codex | 22.62 |
| Kimi k3.1-pro | Claude Code | 17.27 |
| MiniMax M3.1 Flash | Codex | 16.83 |
| DeepSeek V4.1 Flash-1017 | DSH | 16.56 |

The score allocates up to five points per workload based on log speedup
relative to the best passing model on that workload. It is not the RSI-Infra
ECI score. See [data/README.md](data/README.md) for provenance and limits.

The site also has a separate H20 isolated-rerun matrix for GPT-6.2 Astra +
Codex and Gemini 4 Neon + Antigravity CLI. It is not mixed with the historical
ranking or the future A100 track.

## Repository layout

| Path | Purpose |
| --- | --- |
| `index.html`, `leaderboard.js`, `isolated.js`, `styles.css` | GitHub Pages leaderboard |
| `data/` | Published, credential-free snapshots |
| `RUN_A100.md` | Complete A100 operator handoff |
| `scripts/` | Inspectable runner, isolation and matrix source |
| `a100-rerun-kit.tar.gz` | Versioned runner, isolation scripts and matrix |
| `a100-rerun-kit.sha256` | Kit checksum |

Never commit relay credentials, private frozen assets or raw traces to this
public repository. Submit evidence privately for audit before publishing an
A100 score.
