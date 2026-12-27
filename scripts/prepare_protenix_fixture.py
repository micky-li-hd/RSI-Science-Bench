#!/usr/bin/env python3
"""Deployment-only CPU preprocessing of the pinned public 5SAK task input.

Called on a NEW staging workspace by prepare_public_assets.py. This makes a
new query-only-MSA fixture, not a claim to recover the old H20 fixture. It
does not import training, download weights, start a GPU or mark DDP ready.
"""
import argparse
import csv
import gzip
import importlib.metadata
import json
import os
from pathlib import Path
import pickle
import random
import re
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging-task", type=Path, required=True)
    args = parser.parse_args()
    root = args.staging_task.resolve()
    if not root.is_dir() or not root.name.startswith(".protenix.preparing-"):
        parser.error("requires a new Protenix preparation staging directory")
    fixture = root / "assets/data/researchboost_fixture"
    source = root / "reference"
    data_root = root / "assets/data"
    if (fixture / "bioassembly").exists():
        parser.error("refusing to overwrite already processed fixture")
    for relative in ("common/components.cif", "common/components.cif.rdkit_mol.pkl",
                     "researchboost_fixture/mmcif/5sak.cif"):
        if not (data_root / relative).is_file():
            parser.error("missing locked public raw input: " + relative)
    os.environ["PROTENIX_ROOT_DIR"] = str(data_root)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    sys.path.insert(0, str(source))
    import numpy as np
    import torch
    from protenix.data.pipeline.data_pipeline import DataPipeline

    random.seed(20261227)
    np.random.seed(20261227)
    torch.manual_seed(20261227)
    # Use the real official parser/tokenizer and its training-data filters.
    indices, assembly = DataPipeline.get_data_from_mmcif(
        fixture / "mmcif/5sak.cif", pdb_cluster_file=None, dataset="WeightedPDB")
    if not indices or not assembly or "token_array" not in assembly:
        raise RuntimeError("official preprocessing returned no usable training data")
    if len(assembly["token_array"]) < 384:
        raise RuntimeError("5SAK does not support the specified crop384 task")
    indices = sorted(indices, key=lambda row: tuple(str(row.get(k, "")) for k in
                    ("pdb_id", "type", "chain_1_id", "chain_2_id", "entity_1_id", "entity_2_id")))
    required = {"type", "pdb_id", "cluster_id", "entity_1_id", "chain_1_id", "mol_1_type"}
    if any(not required.issubset(row) for row in indices):
        raise RuntimeError("official indices schema changed")
    assembly_dir = fixture / "bioassembly"
    assembly_dir.mkdir()
    # Gzip timestamp and filename are fixed to avoid irrelevant archive drift.
    with (assembly_dir / "5sak.pkl.gz").open("xb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
            pickle.dump(assembly, stream, protocol=4)
    columns = sorted(set().union(*(row.keys() for row in indices)))
    with (fixture / "indices_384.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(indices)
    (fixture / "pdb_ids_384.txt").write_text("5sak\n")
    mapping = {}
    for entity, sequence in sorted(assembly["sequences"].items()):
        if not re.fullmatch("[A-Z]+", sequence):
            raise RuntimeError("invalid canonical polymer sequence")
        if "polypeptide" not in assembly["entity_poly_type"].get(entity, ""):
            continue
        directory = "5sak_entity_" + str(entity)
        msa_dir = fixture / "msa" / directory
        msa_dir.mkdir(parents=True)
        # A genuine one-row query alignment, not fabricated evolutionary hits.
        for filename in ("pairing.a3m", "non_pairing.a3m"):
            (msa_dir / filename).write_text(">query_5sak_entity_" + str(entity) + "\n" + sequence + "\n")
        mapping[sequence] = directory
    if not mapping:
        raise RuntimeError("no protein sequence available for query MSA")
    for name in ("rna_msa", "template_mmcif"):
        (fixture / name).mkdir()
    (fixture / "sequence_to_msa.json").write_text(json.dumps(mapping, sort_keys=True, indent=2) + "\n")
    (fixture / "empty_rna_mapping.json").write_text("{}\n")
    contract = {
        "schema_version": 1, "release": "public-assets-v2-20261227", "pdb_id": "5sak",
        "source": "locked RCSB mmCIF processed by pinned official Protenix DataPipeline",
        "historical_fixture_recovered": False, "a100_ddp_released": False,
        "crop_size": 384, "seed": 20261227, "indices_rows": len(indices),
        "num_tokens_before_training_crop": len(assembly["token_array"]),
        "msa_mode": "query-only; no evolutionary search or fabricated homologues",
        "template_mode": "no external template search hits",
        "paths_are_relative_to": "assets/data",
        "bioassembly_dir": "researchboost_fixture/bioassembly",
        "indices": "researchboost_fixture/indices_384.csv",
        "pdb_list": "researchboost_fixture/pdb_ids_384.txt",
        "msa_dir": "researchboost_fixture/msa",
        "sequence_to_msa": "researchboost_fixture/sequence_to_msa.json",
        "note": "The 2-rank runtime must resolve these paths outside frozen inputs and pass all A100 release gates.",
        "preparation_versions": {name: importlib.metadata.version(name) for name in
                                 ("torch", "numpy", "biotite", "rdkit", "pandas")},
    }
    (root / "PROTENIX_INPUT_CONTRACT.json").write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"pdb_id": "5sak", "indices_rows": len(indices),
                      "tokens": len(assembly["token_array"]), "preprocessed": True,
                      "a100_ddp_released": False}))


if __name__ == "__main__":
    main()
