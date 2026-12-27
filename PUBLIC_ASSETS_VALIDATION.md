# Public input preparation: observed validation, 2026-12-27

Scope: preparing **new** public inputs for A100-DDP-v2, not recovering the old
H20 fixture, training a model to convergence, or generating a scored agent run.

[Machine-readable validation](downloads/public-assets-validation-20261227.json)
· [Preparation guide](PUBLIC_ASSETS.md)

## What was actually executed

- Resolved 37 public download objects to explicit source commits, HF revisions,
  file lengths and SHA-256 hashes. The reviewed lock fingerprint is
  `2ddf169c77a790ce6cfa32ecd6404aa3347fceba89f703abf275059f22849bc3`.
- Prepared all ten task-input directories from that lock on Linux, including
  the real official Protenix CPU preprocessing of 5SAK.
- Created a second **fresh** output root with `unshare --net` and
  `--offline --projects all --protenix-preprocess`. All ten completed without
  network access. The complete cache was already present; this does not mean
  the initial download itself needs no network.
- Verified every per-task manifest. Comparing the two builds found **no byte
  differences in their actual input files** (status/provenance bookkeeping is
  excluded from that comparison). All evaluated models should nevertheless
  share one frozen materialization, rather than independently rebuilding it.
- Passed 23 offline asset safety/consistency tests and the existing 7 verifier
  evidence-structure tests. The latter are not a real Harbor isolation test.
- Loaded all three cached scientific MLM checkpoints from their pinned local
  Transformers source and ran finite-logit CPU forwards, including a repeat in
  a network-disabled namespace: ChemBERTa `[1,26,600]`, ESM-2 `[1,64,33]`,
  Nucleotide Transformer `[1,64,4107]`. These are loadability checks, not scores.

The tested host exposes two A100-SXM4-40GB cards, but this round used CPU input
preparation. **No two-GPU training result is claimed by these checks.**
Preparation used Python 3.12.11 / PyTorch 2.7.1 in dedicated venvs; the operator's
base environment and ongoing jobs were not upgraded or restarted. Checkpoint
checks additionally used tokenizers 0.22.0, huggingface-hub 0.34.1 and safetensors
0.5.3. Requirements and scripts are published, not embedded site credentials.

## Protenix input, explicitly versioned

The official 5SAK parser produced **437 tokens before training crop** and
**3 sampling-index rows**. The input contract specifies crop384, seed 20261227,
query-only protein MSA (no fabricated evolutionary homologues) and no external
template search hits. Bioassembly, indices, query alignments and relative input
paths are recorded in `PROTENIX_INPUT_CONTRACT.json`.

This is a newly generated scientific input, **not proof that it matches the old
H20 MSA or exact historical sample**. The old eight-rank recipe is preserved as
historical task-source material; the new two-rank runtime must use the new
contract and still pass its release gates.

## What is not finished by this change

The formal A100-DDP-v2 release remains **0/10 tasks**. These checks do not
complete the ten actual two-rank training entry points, calibrated independent
verifiers, unchanged controls, one-GPU negative controls, or Harbor isolation /
ATIF adapter acceptance. The builder is deliberately still closed.

No LLM API call or formal matrix trial was started during asset validation.
Do not turn `runtime_inputs_complete` into a leaderboard PASS. It only means
the published input materialization completed and its files were checked.

## Re-run the relevant checks

In a Linux preparation environment with the dependencies in the guide:

```bash
python3 scripts/prepare_public_assets.py prepare \
  --root /absolute/path/new-inputs --cache /absolute/path/download-cache \
  --projects all --protenix-preprocess
python3 scripts/prepare_public_assets.py verify \
  --root /absolute/path/new-inputs --projects all
python3 -m unittest discover -s scripts -p 'test_public_assets.py' -v
python3 -m unittest discover -s scripts -p 'test_harbor_verifier.py' -v
```

To reproduce the strong offline check, use another fresh dedicated root with
the **same complete cache** and run the prepare command under `unshare --net`,
adding `--offline`. If the cluster cannot create a network namespace, do not
disable its security policy; report the offline-mode check as such instead.
