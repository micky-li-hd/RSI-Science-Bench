#!/usr/bin/env python3
"""Offline CPU loadability check for the three downloaded scientific MLMs.

Not an LLM API call, optimizer trial, performance score or DDP acceptance test.
Run in an isolated scientific preparation environment with the pinned source's
dependencies (in particular tokenizers>=0.22.0,<=0.23.0).
"""
import argparse
import json
import os
from pathlib import Path
import sys

from prepare_public_assets import load_lock, sha256, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--project", choices=("chemberta", "esm2", "nucleotide_transformer"), required=True)
    parser.add_argument("--lock", type=Path, default=Path(__file__).with_name("public_assets.lock.json"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    task = args.root.resolve() / args.project
    out = args.out.resolve()
    if out.is_relative_to(args.root.resolve()):
        parser.error("write checks outside frozen inputs")
    lock = load_lock(args.lock)
    status = verify(task, args.project, sha256(args.lock))
    if not status["runtime_inputs_complete"]:
        parser.error("input materialization incomplete")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ["HF_HOME"] = str(out.parent / "hf-check-cache")
    os.environ["HF_MODULES_CACHE"] = str(out.parent / "hf-check-cache/modules")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.path.insert(0, str(task / "reference/src"))
    import torch
    from transformers import AutoModelForMaskedLM, AutoTokenizer
    torch.set_num_threads(2)
    model_dir = task / "model"
    # The published HF Python files are pinned and checksum-verified before
    # allowing the NT checkpoint's custom model/config implementation to load.
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True, trust_remote_code=True)
    model = AutoModelForMaskedLM.from_pretrained(model_dir, local_files_only=True, trust_remote_code=True).cpu().eval()
    text = "CC(=O)OC1=CC=CC=C1C(=O)O" if args.project == "chemberta" else (task / "sequences.txt").read_text().splitlines()[0]
    batch = tokenizer([text], return_tensors="pt", truncation=True, max_length=64)
    with torch.inference_mode():
        result = model(**batch)
    if result.logits.ndim != 3 or not torch.isfinite(result.logits).all().item():
        raise RuntimeError("cached model forward has invalid logits")
    report = {"project": args.project, "model_revision": lock["models"][args.project]["revision"],
              "lock_sha256": sha256(args.lock), "cache_loadable": True,
              "cpu_forward_finite": True, "logits_shape": list(result.logits.shape),
              "device": "cpu", "a100_ddp_released": False, "formal_score": None}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
