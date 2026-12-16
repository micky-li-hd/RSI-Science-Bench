# A100 rerun scripts

This source matches the checksumed `a100-rerun-kit.tar.gz` in the repo root. Read [RUN_A100.md](../RUN_A100.md) before launching. The frozen fixtures and relay credentials are private and are not in this repository.

`a100_tasks.json` fixes the ten verifier commands; `a100_models.json` fixes the six Model × Harness rows. `prepare_official_row.py` and `bootstrap_clean_git.py` create clean workspaces. `calibrate_a100.py` runs unchanged controls. `run_a100_trial.py`, `formal_trial.py`, `mount_isolate.py`, `sandbox_probe.py` and `aihub_proxy.py` run the isolated trial and independent verifier. The exporter and verifier prepare the private frozen bundle.

Despite its historical filename, `aihub_proxy.py` uses `--relay` for the friend-provided loopback relay; the A100 path does not use the old AIHub key. Never commit raw traces, assets or tokens.
