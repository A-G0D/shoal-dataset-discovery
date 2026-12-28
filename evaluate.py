"""Reproducible offline retrieval check and local scale benchmark."""

import argparse
import json
import math
import platform
import random
import sqlite3
import statistics
import tempfile
import time
from contextlib import closing
from pathlib import Path

import catalog
import demo
from profile_csv import words

LABELS = Path(__file__).parent / "fixtures" / "queries.json"


def literal(db, query):
    expr = " AND ".join(f'"{w}"*' for w in words(query))
    hits = db.execute(
        """SELECT dataset.title FROM dataset JOIN search ON dataset.id=search.rowid
        WHERE search MATCH ? ORDER BY bm25(search,6,3,1,0.7),id DESC LIMIT 10""",
        ("{title fields notes} : (" + expr + ")",),
    )
    return [r[0] for r in hits]


def metrics(pairs):
    ranks = [
        next((i for i, x in enumerate(predicted[:10], 1) if x in truth), None)
        for predicted, truth in pairs
    ]
    recalls = [
        len(set(predicted[:3]) & set(truth)) / len(truth) for predicted, truth in pairs
    ]
    return {
        "n": len(ranks),
        "top1": sum(r == 1 for r in ranks) / len(ranks),
        "mrr@10": round(statistics.mean(1 / r if r else 0 for r in ranks), 4),
        "recall@3": round(statistics.mean(recalls), 4),
    }


def quality(db, verbose=False):
    catalog.init(db)
    demo.seed(db)
    labels = json.loads(LABELS.read_text())
    datasets = {d["title"]: d for d in catalog.search(db)["items"]}
    baseline, expanded, columns = [], [], []
    for q, expected in labels["datasets"].items():
        assert set(expected) <= datasets.keys()
        predicted = [item["title"] for item in catalog.search(db, q, limit=10)["items"]]
        baseline.append((literal(db, q), expected))
        expanded.append((predicted, expected))
        if verbose:
            print(q, "=>", predicted[:3])
    for src, field, dest, target in labels["columns"]:
        item = datasets[src]

        def names(d):
            return [
                c["name"] for c in catalog.version(db, d["id"], d["rev"])["columns"]
            ]

        assert target in names(datasets[dest])
        matches = catalog.similar(db, item["id"], item["rev"], names(item).index(field))
        predictions = [(m["title"], m["name"]) for m in matches]
        columns.append((predictions, [(dest, target)]))
        if verbose:
            print(src, field, "=>", predictions[:3])
    return {
        "literal": metrics(baseline),
        "expanded": metrics(expanded),
        "column_target": metrics(columns),
    }


def benchmark(db, path, count, trials):
    catalog.init(db)
    samples = [demo.series(fields.split(), 64) for _, _, _, fields in demo.EXAMPLES]
    start = time.perf_counter()
    for i in range(count):
        title, desc, _, _ = demo.EXAMPLES[i % len(samples)]
        catalog.add(
            db, samples[i % len(samples)], f"{title} batch {i:06}", desc, "Benchmark"
        )
    elapsed = time.perf_counter() - start
    rng = random.Random(42)

    def query(i):
        if i % 3 == 0:
            return f"batch {rng.randrange(count):06}"
        if i % 3 == 1:
            return rng.choice(
                ["rain", "swel", "phosphate", "kelp", "depth", "velocity", "site"]
            )
        return rng.choice(
            ["avg water", "wind speed", "station code", "lng lat", "flow speed"]
        )

    durations = []
    for i in range(trials + 30):
        q = query(i)
        start = time.perf_counter_ns()
        hits = catalog.search(db, q, limit=50)
        duration = (time.perf_counter_ns() - start) / 1e6
        assert hits["total"] > 0, q
        if i >= 30:
            durations.append(duration)
    durations.sort()
    return {
        "datasets": count,
        "rows_profiled": count * 64,
        "ingest_s": round(elapsed, 3),
        "db_bytes": path.stat().st_size,
        "search_trials": trials,
        "p50_ms": round(statistics.median(durations), 3),
        "p95_ms": round(durations[math.ceil(0.95 * trials) - 1], 3),
        "max_ms": round(max(durations), 3),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datasets", type=int, default=1000)
    parser.add_argument("--trials", type=int, default=300)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    if args.datasets < 9 or args.trials < 1:
        parser.error("Use at least 9 datasets and 1 trial.")
    print(
        platform.system(),
        platform.machine(),
        "Python",
        platform.python_version(),
        "SQLite",
        sqlite3.sqlite_version,
    )
    with closing(catalog.connect(":memory:")) as db:
        print(json.dumps(quality(db, args.verbose), indent=2))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "scale.sqlite"
        with closing(catalog.connect(path)) as db:
            print(json.dumps(benchmark(db, path, args.datasets, args.trials), indent=2))
