# RSI-Science-Bench

[Open the live leaderboard](https://micky-li-hd.github.io/RSI-Science-Bench/)

RSI-Science-Bench is a static science-domain model × harness leaderboard. It
contains one frozen workload per project across ten protein, molecule, genomics,
and physics tasks, all run on NVIDIA H20 GPUs with a 36,000-second agent limit.
It is a companion to [RSI-Infra Bench](https://ai4ai-for-anything.github.io/blog/rsi-infra-bench/leaderboard/index.html),
not a directly comparable score.

## Current snapshot

- **60/60 published model–task results are PASS.**
- Six model–harness pairs are evaluated on ten tasks each.
- Thirteen PASS results use verifier records and raw Traces that are retained
  internally and are not included in this public repository.
- Evidence visibility does not change a result's PASS status or its contribution
  to the Science Score.

## What is public

The repository publishes the static leaderboard, the final speedups, PASS
status, non-sensitive result metadata, and the scoring inputs in
[`data/results.json`](data/results.json). It does **not** publish raw agent
Traces, verifier logs, candidate patches, remote paths, machine names,
credentials, or frozen run workspaces. In other words, `trace_captured: true`
means that a Trace exists in the internal evaluation record; it is not a link
to an open-source Trace.

For 13 entries, `verification_record_visibility` is set to
`internal_not_published`. The leaderboard labels these entries as PASS with
internal evidence rather than as unverified submissions.

## Score

For each task, a PASS result with speedup `S` earns
`ln(S) / ln(best PASS speedup for that task)`. The ten task values are summed
and multiplied by 5, producing a score from 0 to 50. This reuses the per-task
logarithmic normalization, but not the original RSI-Infra ECI fit.

## Repository layout

```text
.
├── index.html          # Static leaderboard page
├── leaderboard.js     # Rendering and score/status presentation
├── styles.css          # Page styles
└── data/
    ├── README.md       # Public-data and evidence policy
    └── results.json    # Versioned public leaderboard snapshot
```

## View locally

The page fetches `data/results.json`, so serve the directory over HTTP rather
than opening `index.html` directly:

```bash
python3 -m http.server 8000
```

Then open <http://localhost:8000>.

## Release policy

Public release archives contain only the files listed above. Git metadata,
pull-request history, internal audit artifacts, and raw Traces are intentionally
excluded. Results remain static until `data/results.json` is reviewed and a new
snapshot is released.
