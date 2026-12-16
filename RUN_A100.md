# A100 full-matrix rerun handoff

This document is for a **new, separately reported A100 track**. It does not
replace the historical H20 leaderboard or turn collaborator-reported values
into independently verified results. The unit is one **Model × Harness × Task**
attempt: six fixed pairs × ten frozen tasks = 60 attempts. There is **one
36,000-second agent attempt per cell**, not three agent attempts. The final
reference–candidate–reference (R–C–R) verifier contains three timing arms
inside that one attempt.

## What must be provided privately

The public GitHub repository contains code and the contract, **not** the frozen
checkpoints, QM9/PDB-derived fixtures, upstream reference trees, relay
credential, or raw Traces. Ask the organizer for the reviewed
`rsi-science-frozen-v1` bundle, consisting of ten project directories and one
`MANIFEST.sha256.json` inside each. Do not infer that cloning GitHub alone is
enough to reproduce the benchmark. `scripts/export_frozen_bundle.py` can
export allowlisted artifacts from the original H20 source paths; run it on the
four source hosts with their assigned projects, review licenses/sensitive
content, and transfer the fragments privately. Never upload the bundle or
relay token to this public repository.

| Source H20 alias | Projects to export |
| --- | --- |
| `taiji-h20-8gpu-zw-20261026-3` | `proteinmpnn nucleotide_transformer pyg_qm9 torchmd_qm9` |
| `taiji-h20-8gpu-zw-20261031-1` | `chemberta esm2 fno` |
| `taiji-h20-8gpu-zw-20261026-1` | `schnetpack_qm9 hyenadna` |
| `taiji-h20-8gpu-zw-20261031-2` | `protenix` |

The bundle is about several GB; Protenix contributes roughly 1.7 GB of
frozen data and 100 MB of reference source after the H20-only environment is
excluded. Merge the project directories under `/data/rsi-science-frozen-v1/`
on the A100 host. Before preparation, run:

```bash
/opt/conda/envs/torch-base/bin/python \
  /opt/rsi-tools/RSI-Science-Bench/scripts/verify_frozen_bundle.py \
  --source-root /data/rsi-science-frozen-v1
```

Stop if any manifest is missing or differs. A changed fixture is a new
benchmark version, not a repair of this matrix.

## Machine and software gate

- Linux host with root access, working `unshare` mount/PID/network namespaces,
  `mount`, `runuser`, `ip`, Git, CUDA, and an unprivileged `rsiagent` account.
  The runner fails closed if isolation setup or its negative-visibility probe
  fails. Do not replace it with a workspace-write flag.
- Eight A100 **80 GB** devices on one node for the frozen 128-update Protenix
  DDP task. The other nine tasks use one A100 each. If only 40 GB A100s or
  fewer than eight cards are available, first report Protenix as blocked and
  calibrate any changed task in a separate track; never silently shrink its
  crop, step count, batch, or GPU world size.
- Install this repository at `/opt/rsi-tools/RSI-Science-Bench` so its probe is
  visible inside the private mount namespace. Provide
  `/opt/conda/envs/torch-base/bin/python`. Historical H20 package sets varied
  by task and are **not** a validated A100 lockfile. Rebuild task dependencies
  from the frozen workload requirements, then record exact package, CUDA,
  driver and GPU versions before running.
  Protenix needs its own A100-compatible Python runtime, supplied as
  `--protenix-python` during workspace preparation.
- Install and pin the historical harness versions: Codex CLI `0.171.0`,
  Claude Code `2.1.330`, DSH `0.2.2-rc.5`, and Antigravity CLI `1.5.17`.
  The runner's default binary paths are in `scripts/run_a100_trial.py`; override
  them with `--codex`, `--claude`, `--dsh`, `--agy`, `--node-bin` and
  `--harness-bin` if needed. It checks the selected binary's version before
  a trial. A changed harness is a separate track.
- A **host-loopback** authenticated API relay must support every row's exact
  route in `scripts/a100_models.json`. The currently supplied Astra/Neon
  relay supports only GPT-6.2 Astra and Gemini 4 Neon; it is **insufficient**
  for this six-row historical matrix. In particular, `deepseek-flash` now may
  point to a newer underlying revision than V4.1 Flash-1017. Obtain and
  record the provider-confirmed revision for each row. If any exact model is
  unavailable, leave that row pending or publish a clearly named new-model
  track; do not substitute a model ID silently.

The historical six pairs and their order are:

| Row | Model | Harness | Required route |
| --- | --- | --- | --- |
| 1 | GPT-6.2 Astra | Codex 0.171.0 | `/v1/responses` |
| 2 | Claude Opus 5.5 | Claude Code 2.1.330 | `/standard/v1/messages` |
| 3 | MiniMax M3.1 Flash | Codex 0.171.0 | `/v1/responses` |
| 4 | DeepSeek V4.1 Flash-1017 | DSH 0.2.2-rc.5 | `/standard/v1/messages` |
| 5 | Gemini 4 Hydrogen | Antigravity CLI 1.5.17 | `/v1beta/models/...:generateContent` |
| 6 | Kimi k3.1-pro | Claude Code 2.1.330 | `/standard/v1/messages` |

`scripts/a100_models.json` is the machine-readable row definition. A relay
supporting Gemini 4 Neon does **not** thereby support Hydrogen.

The public repository includes the same source in `scripts/` and as a
checksumed archive. Clone the repository at the expected path, or download
the two archive files linked in the GitHub README and install them there:

```bash
mkdir -p /opt/rsi-tools/RSI-Science-Bench
sha256sum -c a100-rerun-kit.sha256
tar -xzf a100-rerun-kit.tar.gz -C /opt/rsi-tools/RSI-Science-Bench
/opt/conda/envs/torch-base/bin/python -m pip install 'requests==2.34.2'
```

The `requests` pin is for the supervisor proxy only; it does not lock the ten
scientific task environments. `scripts/a100_tasks.json` specifies the exact
frozen verifier commands, so install compatible task dependencies at the
expected paths, record a full `pip freeze`, and keep those runtimes unchanged
throughout the A100 matrix. The A100 environment is **not yet validated**.

## Prepare and calibrate before any agent run

Use separate calibration and agent workspaces. The following commands assume
the reviewed bundle and A100-compatible runtimes are already installed. Keep
the relay bearer token in a root-only file such as `/run/secrets/relay.token`;
do not put it in a command argument, shell history, environment dump, or Git.

```bash
cd /opt/rsi-tools/RSI-Science-Bench
PY=/opt/conda/envs/torch-base/bin/python
TASKS='proteinmpnn esm2 protenix chemberta pyg_qm9 torchmd_qm9 schnetpack_qm9 hyenadna nucleotide_transformer fno'

$PY scripts/prepare_official_row.py \
  --source-root /data/rsi-science-frozen-v1 \
  --destination-root /data/rsi-a100-workspaces \
  --row calibration-a100-v1 --projects $TASKS --clean-artifacts-only \
  --protenix-python /opt/conda/envs/protenix-a100/bin/python

for task in $TASKS; do
  subdir=.
  [ "$task" = hyenadna ] && subdir=hyena-dna
  [ "$task" = protenix ] && continue
  $PY scripts/bootstrap_clean_git.py \
    --destination-root /data/rsi-a100-workspaces \
    --workspace "/data/rsi-a100-workspaces/calibration-a100-v1/$task" \
    --repo-subdir "$subdir"
done

for task in $TASKS; do
  $PY scripts/calibrate_a100.py --task "$task" || break
done
```

Each unchanged full-size control must have `exact=true` and `accepted=false`.
There are two controls per task; preserve both JSONs and logs. If a control
fails, stop and diagnose A100 software/determinism or the fixture rather than
loosening equality or the `max(1.05, 1 + 2 × reference_spread)` benefit bar.
Record the fixed A100 GPU assignment and keep it across all model rows.

## Run the formal 60 cells

Prepare **one row at a time**, from the same verified bundle. The example
below uses the first row and ProteinMPNN; repeat for all ten tasks in that
row, then advance to the next row. Use a persistent terminal such as `screen`
or the scheduler's native supervised job so disconnects do not kill a trial.
Keep **one agent trial globally** until the relay owner explicitly confirms a
safe higher concurrency. Do not overwrite an existing run directory.

```bash
$PY scripts/prepare_official_row.py \
  --source-root /data/rsi-science-frozen-v1 \
  --destination-root /data/rsi-a100-workspaces \
  --row gpt-6.2-astra --projects $TASKS --clean-artifacts-only \
  --protenix-python /opt/conda/envs/protenix-a100/bin/python

for task in $TASKS; do
  subdir=.
  [ "$task" = hyenadna ] && subdir=hyena-dna
  [ "$task" = protenix ] && continue
  $PY scripts/bootstrap_clean_git.py \
    --destination-root /data/rsi-a100-workspaces \
    --workspace "/data/rsi-a100-workspaces/gpt-6.2-astra/$task" \
    --repo-subdir "$subdir"
done

# Replace the revision string with the provider-confirmed underlying revision.
# The token is supplied only on stdin to the root supervisor.
$PY scripts/run_a100_trial.py \
  --row gpt-6.2-astra --task proteinmpnn \
  --provider-revision 'GPT-6.2 Astra (provider-confirmed revision)' \
  --upstream http://127.0.0.1:18643 \
  < /run/secrets/relay.token
```

Before each row, verify a minimal provider request for the exact model/route,
the fixed harness version, and the A100 calibration. A provider failure is an
infrastructure result, not a model FAIL. The runner records its own isolated
preflight, complete Trace, frozen-file hashes, hardware, and independent
network-disabled verifier. Agent-visible `/data` contains only that trial's
workspace and run directory; old solutions and host credentials are masked.
The verifier verdict counts as PASS only when the supervisor and isolation
audit also pass. A fast number by itself is never sufficient.

## Submission and publication rules

For **every** attempted cell, submit privately: `trial.json`,
`sandbox-preflight.json`, harness `*-trace.jsonl`, `supervisor.jsonl`,
`final.json`, `verifier.log`, `proxy.log`, the independent judge's
`workspace/runs/final.json`, candidate diff, bundle manifests, A100
software/hardware inventory, model-revision proof, and the two unchanged
controls. Retain failed and invalid attempts. Redact credentials, private
paths and other sensitive material before giving anyone Trace access. Do not
publish raw Trace or frozen assets by default.

The A100 leaderboard is a **new hardware track**. Recompute R–C–R timings and
correctness on A100; do not compare raw milliseconds or reuse H20 speedups as
if the GPU were unchanged. Publish measured PASS, incorrect, performance
rejection, agent failure, infrastructure failure and pending separately. Do
not rerun a genuine performance failure merely to select a green result. Any
later best-of-N or multi-seed study must be a separately labeled analysis.
