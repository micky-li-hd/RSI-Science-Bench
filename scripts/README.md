# A100 rerun scripts

Missing task inputs: start with [`PUBLIC_ASSETS.md`](../PUBLIC_ASSETS.md) and
`prepare_public_assets.py prepare/verify`. The fixed public release lock
replaces waiting for the undelivered historical private bundle. Deployment-time
downloads do not call an LLM, start a formal attempt or enable the DDP builder.

The external-user Harbor path is documented in
[`HARBOR_FIRST_USER.md`](../HARBOR_FIRST_USER.md). It uses
`build_harbor_task.py` to make a **private** Harbor task from the verified
bundle and `harbor_verifier.py` in a separate, no-network verifier image.
The user-requested A100-DDP-v2 track requires both GPUs for training on all
ten tasks. The historical final commands do not satisfy this contract, so
`build_harbor_task.py` currently rejects all tasks rather than producing
misleading two-GPU scores. See [`A100_DDP_V2.md`](../A100_DDP_V2.md).
`harbor_verifier.py` checks the frozen judge's two-rank R-C-R evidence before
rewarding; run `python3 -m unittest -v scripts/test_harbor_verifier.py` from
the repo root. This is a structural test, not a Harbor isolation test.
The older `run_a100_trial.py`/`formal_trial.py` path is a direct-host
provenance runner, not a Harbor trajectory producer. Do not mix the tracks.

The historical direct-host source here matches the checksumed
`a100-rerun-kit.tar.gz` in the repo root. Start the new external-user track
with Harbor, not that archive. Do not launch a model before verifying the
versioned frozen inputs and unchanged controls per task.

`a100_tasks.json` freezes the ten verifier commands. `a100_models.json`
freezes the six Model × Harness rows. `prepare_official_row.py` and
`bootstrap_clean_git.py` make clean workspaces; `run_a100_trial.py` launches
one isolated agent attempt; `formal_trial.py`, `mount_isolate.py`,
`sandbox_probe.py` and `aihub_proxy.py` implement supervision, masking,
preflight and the relay proxy. `calibrate_a100.py` performs the two unchanged
controls. The bundle exporter and verifier are for private artifact transfer.

Despite its historical filename, `aihub_proxy.py` uses `--relay` to forward
to the friend-provided loopback relay; the A100 instructions do **not** use
the old AIHub key. Never commit relay tokens, raw Traces or frozen assets.
