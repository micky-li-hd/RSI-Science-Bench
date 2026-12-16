#!/usr/bin/env python3
"""Fail-closed contract checks for the separate A100-DDP-v2 verifier."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harbor_verifier import two_rank_evidence


CONTRACT = {"track": "a100-ddp-v2", "required_world_size": 2}


def valid_result():
    state = "a" * 64
    arm = {
        "world_size": 2,
        "global_batch": 8,
        "steps": 30,
        "mean_step_seconds": 0.2,
        "state_sha256": state,
        "rank_proofs": [
            {"rank": rank, "local_rank": rank, "device_index": rank,
             "gpu": "NVIDIA A100-SXM4-40GB", "peak_memory_mib": 870,
             "state_sha256": state}
            for rank in (0, 1)
        ],
    }
    return {"world_size": 2, "records": {
        name: deepcopy(arm) for name in ("reference_a", "candidate", "reference_b")
    }}


class TwoRankEvidenceTests(unittest.TestCase):
    def test_valid_two_rank_records(self):
        self.assertTrue(two_rank_evidence(valid_result(), CONTRACT)[0])

    def test_rejects_old_one_gpu_result(self):
        result = valid_result()
        result["world_size"] = 1
        self.assertFalse(two_rank_evidence(result, CONTRACT)[0])

    def test_rejects_missing_second_rank(self):
        result = valid_result()
        result["records"]["candidate"]["rank_proofs"].pop()
        self.assertFalse(two_rank_evidence(result, CONTRACT)[0])

    def test_rejects_same_gpu_twice(self):
        result = valid_result()
        result["records"]["candidate"]["rank_proofs"][1]["device_index"] = 0
        self.assertFalse(two_rank_evidence(result, CONTRACT)[0])

    def test_rejects_changed_training_contract(self):
        result = valid_result()
        result["records"]["candidate"]["global_batch"] = 4
        self.assertFalse(two_rank_evidence(result, CONTRACT)[0])

    def test_rejects_divergent_rank_states(self):
        result = valid_result()
        result["records"]["candidate"]["rank_proofs"][1]["state_sha256"] = "b" * 64
        self.assertFalse(two_rank_evidence(result, CONTRACT)[0])

    def test_rejects_missing_contract(self):
        self.assertFalse(two_rank_evidence(valid_result(), {})[0])


if __name__ == "__main__":
    unittest.main()
