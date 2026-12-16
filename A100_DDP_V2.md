# A100-DDP-v2: two-card science training benchmark

This is a **new benchmark setting**. Every task must actually train on two
A100 GPUs at the same time. Merely requesting `gpus = 2` in Harbor while the
workload calls only `cuda:0` is not compliant. This track starts from **zero
results**: H20 scores, speedups, baselines and historical A100 direct-host
results are not inputs to its verification, normalization or leaderboard.

## Per-task training contract

For each of the ten scientific tasks, create a versioned two-rank training
entry point (`torchrun --standalone --nproc_per_node=2` or a documented
equivalent), with one rank bound to each A100. The **global batch**, number of
optimizer updates, data order, seeds, precision, loss reduction and optimizer
state must be specified and frozen **for this new setting**. Choose a feasible
two-A100 global batch and update count for each task, document the per-rank
batch and gradient accumulation, and use those same values for its A100
reference and every agent candidate. There is no requirement to preserve the
old H20 global batch, update count or wall time.

Protenix's new two-rank configuration requires
its own batch/gradient-accumulation, data-sharding and checkpoint validation;
it cannot reuse the eight-rank command with only `CUDA_VISIBLE_DEVICES=0,1`.
All tasks need an A100 baseline measured under **the same two-rank contract**
as their candidate. The agent may optimize implementation, not training
semantics.

## Independent acceptance

The Harbor agent container can edit only the candidate workspace. The frozen
reference, fixtures, tests and verifier live in a separate network-disabled
image. Both reference and candidate must run two ranks and pass the workload's
scientific equivalence check (losses and, where specified, parameter/optimizer
state or predictions). Keep the existing R–C–R timing structure and noise
gate, but recalibrate thresholds on A100 rather than transplanting H20 times.
Collect per-rank logs, world size, visible GPU IDs, utilization/memory for
both cards, global-batch evidence, image digest, job config, ATIF trajectory
and verifier output. The verifier must reject a one-GPU fallback even if it
is numerically correct or fast. A missing verifier artifact is not PASS.

## Release gate

Each task is independently marked ready only after its two-rank reference and
candidate pass unchanged controls twice on A100, the verifier rejects a
deliberately single-rank candidate, and isolation probes show no access to
other trials or private verifier files. Only then may the builder emit its
Harbor task. At present **0/10 tasks meet this gate**; the builder rejects all
ten. The historical `a100_tasks.json` remains provenance, not a v2 command
matrix. Publish v2 results only after recording the exact task revision and
baseline calibration; never backfill them with historical scores.

## New scores

After all ten A100 tasks are ready, run each selected Model × Harness pair
under the same v2 task/image/agent budget. Compute each cell's speedup from
that task's **two-A100 reference** and its independently verified candidate;
then recompute the model total from the ten new cells. Historical H20 points
must not fill missing A100 cells or set the A100 score normalization. A failed
or missing A100 cell remains failed or missing, not inherited from H20.
