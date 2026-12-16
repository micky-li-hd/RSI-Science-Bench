# A100-DDP-v2: two-card science training benchmark

This is a **new benchmark setting**. Every task must actually train on two
A100 GPUs at the same time. Merely requesting `gpus = 2` in Harbor while the
workload calls only `cuda:0` is not compliant. H20 scores and historical A100
direct-host results must remain separate.

## Per-task training contract

For each of the ten scientific tasks, create a versioned two-rank training
entry point (`torchrun --standalone --nproc_per_node=2` or a documented
equivalent), with one rank bound to each A100. The **global batch**, number of
optimizer updates, data order, seeds, precision, loss reduction and optimizer
state must be specified and frozen for v2. The preferred starting point is
the historical global batch and update count, split over two ranks; when that
is not mathematically possible, record a deliberate v2 value and its reason.
Do not silently double the global batch when moving from one to two cards.

Protenix historically used eight ranks. Its two-rank configuration requires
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
