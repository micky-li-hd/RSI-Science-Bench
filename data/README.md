# Historical reported results

[`results.json`](results.json) contains the published Science Scores for six model–harness pairs and a reported speedup for each of the ten workloads. Each of the 60 entries carries a historical PASS label. Some entries were collaborator-reported without raw Trace and independent-verifier artifacts; the labels must not be treated as proof that all 60 cells passed an isolation audit. The new [`isolated_results.json`](isolated_results.json) is a separate, audit-gated two-model track.

For each workload, the Science Score awards up to five points. The points equal five times the log of the measured speedup divided by the log of the best speedup on that workload. The total is out of 50.

Raw agent traces and verifier logs are not public in this repository and were not supplied for every historical entry.
