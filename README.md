# RSI-Science-Bench

RSI-Science-Bench asks whether coding agents can accelerate fixed scientific
training workloads without changing the recorded numerical training result.
It spans ten tasks in protein modeling, molecular modeling, genomics and
scientific ML. The historical H20 matrix has six fixed Model × Harness pairs.

[Leaderboard](https://micky-li-hd.github.io/RSI-Science-Bench/) ·
[Harbor first-user guide](HARBOR_FIRST_USER.md) ·
[Historical direct-host A100 handoff](RUN_A100.md) ·
[Historical snapshot](data/results.json)

## External-user A100 rerun: start here

The requested public protocol is now **Harbor-first**: Harbor runs the agent
and records its ATIF trajectory; a separate, network-disabled verifier checks
the frozen scientific task. The new A100 track does not overwrite H20 results.
Reserve two A100s per trial for the nine ordinary workloads. Their current
training contracts normally use one of those cards. Frozen Protenix is an
eight-GPU DDP exception: running it on two cards would create a new workload,
not an exact rerun. Run **one 36,000-second agent attempt per cell**;
reference–candidate–reference timing is within that attempt.

1. Follow [HARBOR_FIRST_USER.md](HARBOR_FIRST_USER.md): verify the private
   frozen bundle, pin an A100 scientific image, generate one private Harbor
   task, run isolation/calibration checks, then one pilot agent trial.
2. The task builder and verifier are inspectable in [scripts/](scripts/).
   The older [RUN_A100.md](RUN_A100.md) and
   [a100-rerun-kit.tar.gz](a100-rerun-kit.tar.gz) describe a **different
   direct-host runner**, retained for provenance, not the default Harbor
   protocol. Do not mix their trajectories or scores.
3. Your own inference endpoint must support the **exact model revision**.
   Do not use the old AIHub key. Keep credentials out of this public repo and
   review ATIF traces before sharing them.

This is a **first-user release candidate, not a claim of 60/60 reproducibility**.
The frozen data, pinned A100 image and external endpoint are not published
here. DSH/Antigravity need custom Harbor agents; two-card Protenix needs a new
version. An unavailable cell stays pending. A valid slow or incorrect attempt
is a real result, not a reason to cherry-pick a different attempt.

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
