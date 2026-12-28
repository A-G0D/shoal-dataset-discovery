# Discovery evaluation

Run from a clean checkout with Python and SQLite FTS5. No network or persistent catalog is used.

```sh
python3 evaluate.py --datasets 5000 --trials 600 --verbose
```

## Quality on the demo catalog

[Judgments](fixtures/queries.json) are hand-authored examples for the 11 demo datasets (ten synthetic, one CC0). These are development checks with a small domain vocabulary. The labels and vocabulary were built together. They do not measure generalization to other catalogs. There is no learned model.

| Retrieval | Queries | Top 1 hit rate | MRR@10 | Macro recall@3 |
|---|---:|---:|---:|---:|
| Literal FTS5 | 20 | 55% | 0.550 | 50% |
| Expanded FTS5 | 20 | 90% | 0.900 | 90% |
| Column target | 8 | 62.5% | 0.747 | 87.5% |

Literal uses the same index, normalized tokens, AND, prefix search, BM25 field weights and tie break as the app, with the concepts field and query aliases excluded. Expanded search is the service's actual ranker. Each column case asks for one specific corresponding field in another dataset. Other plausible fields can rank ahead of it. Top 1 counts a hit when the first result is relevant. MRR averages reciprocal rank of the first relevant result through position ten, with zeros for misses. Recall averages the fraction of each query's labeled targets in the first three.

Expanded search found the weather observations for “precipitation” and both coordinate datasets for “lat lng”. It missed “bird weight” and “water chemistry” because every term needs a match. The weather site identifier did not retrieve the registry identifier in the first three. Several similarly named station columns have comparable structure. Check the source and units before relying on any suggested relationship.

## Scale run

Two measured runs on a shared Linux x86-64 cloud worker, CPython 3.12.14 and SQLite 3.53.1. One process and one thread used a temporary on-disk database with default journal settings.

| Measure | Observed |
|---|---:|
| Datasets / rows profiled | 5,000 / 320,000 |
| Ingestion wall time | 12.654 s |
| Database size | 6,893,568 bytes |
| Search median | 1.417 ms |
| Search p95 | 5.258 ms |
| Search maximum | 9.049 ms |

Nine deterministic 64-row CSV shapes repeat with unique batch titles. Timed ingestion includes profiling, indexing and a commit per dataset. Generating the CSV strings and creating the empty schema are outside the timer. There are 30 warmups, then 600 sequential queries using random seed 42. One third target a batch, one third use a single keyword, one third use two terms. Each query counts all hits and materializes the first 50 or fewer. P95 uses nearest rank.

The table gives the initial run. A second run after input validation fixes and formatting produced the same quality results and database size, with 14.714 s ingestion and 1.514 / 5.644 / 26.063 ms median / p95 / maximum search times.

This measures the Python catalog layer with a reused connection and warm caches. It excludes HTTP, browser rendering, column scoring and concurrent traffic. The repeated data makes this a metadata volume test. Large individual files and cold starts can behave differently. Timings depend on storage, load and SQLite build.
