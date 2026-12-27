# Harbor first-user protocol (A100)

This is the **new external-user track**, not a rerun of the historical H20
execution harness. Harbor owns the job, sandbox, agent rollout and ATIF
trajectory. A frozen, separate verifier owns the final R–C–R correctness and
speedup verdict. The first external user must validate the commands and report
every failing prerequisite before the track is called reproducible.

## Resource contract and readiness

- The intended **A100-DDP-v2** workload runs two training ranks, one on each
  A100, for **all ten tasks**. The second card is not idle capacity. See
  [A100_DDP_V2.md](A100_DDP_V2.md) for the training and verification contract.
- None of the ten v2 workloads is released yet. The published historical
  commands use one GPU on nine tasks and eight GPUs on Protenix. The builder
  fails closed until a task-specific two-rank implementation and independent
  verifier have been calibrated. The commands below are an acceptance
  checklist for a future release, **not a currently runnable recipe**.
- The copy-paste [first-user agent prompt](FRIEND_HANDOFF_PROMPT.md) separates
  cluster preflight from the still-required two-rank implementation work.
- Keep the same A100 pair for baseline calibration and all model rows on a
  task. Never mix the H20, historical direct-host A100, and A100-DDP-v2 scores.
- Start with `--n-concurrent 1`, `--max-retries 0`, and one fresh agent attempt
  per cell. Keep failed trials and ATIF trajectories. A verifier's three timing
  arms are not three independent agent attempts.

## What is public, and what is private

The [2026-12-26 source handoff](TASK_ASSETS.md) now supplies the preserved
instructions, workloads and judges for ten tasks and pinned runtime source for
ProteinMPNN/FNO. Its `TASK_STATUS.json` identifies the remaining missing assets.
The historical complete `rsi-science-frozen-v1` was not delivered or recovered.
For the new setting, use [public input preparation](PUBLIC_ASSETS.md) instead:
the deployment agent downloads locked official source/checkpoints/data and
materializes one versioned fixture before any model trial. It need not obtain
access to an unspecified private package.

This repository provides the task builder, frozen contract, separate verifier
entry point and historical results. It does **not** contain a tested A100
scientific environment image, API credentials or old raw Traces. Verify the new
input directory with `scripts/prepare_public_assets.py verify`; its manifests
also follow the existing `verify_frozen_bundle.py` format. The operator
builds task-specific CUDA images, pins them by digest, records the full image
recipe, driver/CUDA/Python/package inventory, and keeps those images unchanged
for the matrix. Merely installing Harbor is not enough to provide scientific
dependencies.

The inference endpoint belongs to the external operator. Use an endpoint that
the Harbor container can reach, with a stable DNS name; its API key stays in
the operator's secret manager. The task builder allowlists only that DNS name
for the agent phase. The verifier has no network. Do not use the old AIHub key
or publish any credential in the task directory, command arguments, logs or
GitHub. Harbor's `--base-url`/`--api-key-name` options should point at the
operator's endpoint and secret environment variable; confirm their behavior
with the pinned Harbor release before formal runs.

## First task, end to end (after v2 release)

On the external A100 host, install Docker with NVIDIA GPU support and pin one
Harbor release. Check `harbor --version`, `docker info`, and that a container
can see two A100s. Do not proceed if Harbor's selected Docker backend cannot
honor `gpus = 2`, `network_mode = "allowlist"`, and the separate no-network
verifier on that release. Run `harbor lint` on the generated task, then perform
an unchanged-candidate calibration and an isolation probe before paying for a
ten-hour agent trial. Record those preflight artifacts privately.

```bash
git clone https://github.com/micky-li-hd/RSI-Science-Bench.git
cd RSI-Science-Bench
python3 scripts/prepare_public_assets.py verify \
  --root /absolute/path/rsi-public-inputs-v2 --projects proteinmpnn
python3 scripts/build_harbor_task.py \
  --task proteinmpnn \
  --bundle /absolute/path/rsi-public-inputs-v2 \
  --output /private/harbor-tasks/proteinmpnn-a100 \
  --image 'REGISTRY/science-runtime@sha256:REPLACE_WITH_64_HEX_DIGEST' \
  --api-host relay.example.org --gpus 2
harbor lint /private/harbor-tasks/proteinmpnn-a100
harbor run --path /private/harbor-tasks/proteinmpnn-a100 \
  --agent nop --n-concurrent 1 --max-retries 0
harbor run --path /private/harbor-tasks/proteinmpnn-a100 \
  --agent nop --n-concurrent 1 --max-retries 0
```

The two `nop` jobs are **unchanged-candidate controls**, not model trials.
For each, inspect the verifier's `final.json`: `exact` must be true and
`accepted` false. Preserve both job IDs, full outputs and A100 inventory.
If either control differs, stop; do not loosen the numerical or noise gate.

Keep generated task/job directories operator-controlled: verifier integrity and
trial isolation are required even when the upstream data itself is public.
Its agent image sees a fresh candidate and the original task instruction; its
separate verifier image contains an independently copied frozen reference and
judge. Harbor transfers only declared candidate/report artifacts to the
verifier. The verifier writes `/logs/verifier/final.json`, judge stdout/stderr,
and numeric `/logs/verifier/reward.txt` (1 only for `exact=true`,
`accepted=true` and complete two-rank evidence). It also writes
`/logs/verifier/evidence-check.json`; all R-C-R arms must report two A100
ranks, matching final rank states, the same global batch and update count.
A zero reward, missing trajectory or missing final JSON must
not be advertised as PASS.

After the environment and endpoint checks, one Codex pilot trial can be run
with the operator's configured secret variable. Do not put the secret value in
the shell command or task TOML:

```bash
harbor run --path /private/harbor-tasks/proteinmpnn-a100 \
  --agent codex --model PROVIDER_CONFIRMED_MODEL_ID \
  --base-url https://relay.example.org/v1 \
  --api-key-name RSI_RELAY_TOKEN \
  --n-concurrent 1 --max-retries 0
```

Inspect the Harbor job directory for `agent/trajectory.json` (ATIF), native
agent logs, verifier `final.json`, reward, job config, GPU/image inventory,
and the candidate diff. Run Harbor's trajectory validator on the ATIF file.
Check that the agent could not read the private verifier image, another
trial's files, host home, Docker socket or API secret. If any isolation check
fails, invalidate the run before scoring. Keep the unredacted trajectory
private; publish only after a credential/path review.

## Expanding the matrix

Build a fresh private v2 task from the same verified bundle for each of the ten
two-rank workloads, then run each Model × Harness cell once from a fresh
task/container and fixed image. Codex and Claude Code are built-in Harbor
agents; their **exact historical CLI versions and provider revisions still
need to be pinned and confirmed**. DSH and Antigravity are not listed among
Harbor's built-in agents, so their historical rows require audited custom
Harbor agent adapters that emit ATIF, or remain pending. A relay that only
serves GPT-6.2 Astra and Gemini 4 Neon cannot be assumed to serve Opus,
MiniMax, DeepSeek, Kimi, or historical Gemini 4 Hydrogen. No model alias or
Harness substitution may silently fill a row.

| Historical model | Required Harness | Harbor readiness |
| --- | --- | --- |
| GPT-6.2 Astra | Codex 0.171.0 | Built-in agent; pin version/route and validate ATIF |
| Claude Opus 5.5 | Claude Code 2.1.330 | Built-in agent; pin version/route and validate ATIF |
| MiniMax M3.1 Flash | Codex 0.171.0 | Built-in agent; exact model endpoint required |
| DeepSeek V4.1 Flash-1017 | DSH 0.2.2-rc.5 | Custom Harbor adapter required |
| Gemini 4 Hydrogen | Antigravity CLI 1.5.17 | Custom Harbor adapter required; Neon is not Hydrogen |
| Kimi k3.1-pro | Claude Code 2.1.330 | Built-in agent; exact model endpoint required |

The current task builder rejects all ten v2 tasks; it does **not** claim a
complete 60-cell open-source reproduction. The first-user acceptance gate is:
(0) both A100s show sustained training activity on the reference and
candidate, with two rank outputs and the expected global batch; (1) frozen
bundle verified; (2) CUDA image and GPU reservation validated; (3) agent
cannot see verifier/host secrets or other trials; (4) Harbor produces a valid
ATIF trajectory; (5) unchanged control is correctly rejected by the verifier;
(6) a candidate trial produces an auditable final verdict. Only then should
the validated image digest and exact Harbor release be frozen for wider use.

Harbor task format, separate verifiers and ATIF are documented by the
[Harbor project](https://github.com/harbor-framework/harbor).
