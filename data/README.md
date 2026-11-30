# Public data snapshot

`results.json` is the single public data source for the leaderboard. It contains
the six model–harness pairs, ten tasks, 60 final PASS results, final speedups,
score values, non-sensitive status metadata, and historical sensitivity records.

All 60 records in `records` are scored PASS results. Thirteen contain
`"verification_record_visibility": "internal_not_published"`; their verifier
records and raw Traces exist internally but are not part of the public release.
This visibility field is an evidence-access label, not a verification status.

`trace_captured: true` records that a Trace was captured during evaluation. No
raw Trace files are included in this repository. The snapshot also excludes
credentials, hostnames, remote paths, candidate workspaces, and verifier logs.

The `superseded_records`, `repeat_records`, and `redo_records` arrays preserve
non-sensitive historical and sensitivity-check summaries. They never replace
the 60 final records or contribute separately to the Science Score.

`score` uses a 0–50 equal-task aggregate:

```text
5 × Σ_task ln(PASS speedup) / ln(best PASS speedup on that task)
```

This is not the original RSI-Infra ECI score.
