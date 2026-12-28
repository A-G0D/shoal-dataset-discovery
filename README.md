# Shoal

A local catalog for finding datasets, comparing their schemas and tracing their sources. Index a CSV once, search across the collection and keep the original file wherever you normally store it. Shoal saves metadata in a single SQLite file. It has no row editor, data cleaning pipeline or hosted service.

## Launch

Use Python 3.11+ with SQLite FTS5. No runtime packages, build step, account or network connection are required.

```sh
python3 -c "import sqlite3; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE probe USING fts5(body)')"
python3 server.py --demo
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/) in a browser on the same machine. Stop with Ctrl+C. If the probe fails, use a Python distribution linked to an FTS5-enabled SQLite build. For a busy port pass `--port 8766` and use the printed URL.

* The demo uses `~/.shoal/demo.sqlite`. It seeds an empty database once with ten synthetic coastal examples and the CC0 Palmer Penguins data. Locations, values and lineage in the synthetic examples are illustrative.
* Run `python3 server.py` for a separate blank catalog at `~/.shoal/catalog.sqlite`. Choose an explicit location with `--db ./inventory.sqlite`. With both flags, `--demo` populates the chosen database only when empty.
* For a portable backup, stop the server and copy the database. **Transfer** also exports a versioned JSON snapshot. Import into a blank catalog or one with disjoint titles. The import checks structure, schema hashes, bounds, names and graph integrity before committing. A conflict rolls back the whole import. Snapshots include metadata and lineage only. Use trusted files since content hashes cannot be verified without source rows. The import request limit is 32 MiB. Use the database copy for larger backups.

## Two-minute walkthrough

1. Start the demo. In **Coastal buoy readings**, click the link beside `water_temp_c`. Compare the daily average and air temperature suggestions, then open **Daily water averages**.
2. In **Lineage**, follow the upstream link back to the buoy data. Open **Versions** and select v1 → v3. The row count rises by 10,240, `sensor_code` disappears and `depth_m` changes from integer to decimal.
3. Press `/` and search for `precipitation`. Look for `rainfall_mm` in the weather schema. Search for `flipper` to inspect a real, licensed CSV.
4. Add a dataset from a UTF-8 CSV. The title and source are searchable. Use **Add version** for a revised file and **Link upstream** to identify its sources. The current revision must still match the version you loaded. A stale submission or an exact duplicate of the latest file fails without a write.

## What the catalog records

* CSV files must have a comma-separated header with 1–128 nonblank names, unique after trimming and case folding. Each name is at most 100 printable characters. Limits are 4 MiB, 100,000 data rows, 500,000 cells and the Python CSV field limit (typically 131,072 characters). Blank lines are skipped. Ragged rows, invalid UTF-8, NUL and parser errors fail the request.
* Inference scans every row. Trimmed blanks and literal `NA` are missing. Distinct counts use trimmed nonmissing strings. Lowercase or uppercase true/false, signed integers, decimal and scientific notation, ISO dates and datetimes are recognized. Leading-zero integer strings remain text. Integers and decimals widen to decimal. Other mixed types become text. These rules can misclassify identifiers and legitimate “NA” values.
* The CSV SHA-256 covers the original UTF-8 bytes, including BOM, quoting, whitespace and line endings. Schema SHA-256 covers ordered name/type pairs serialized by Python JSON with ASCII escaping and compact separators. Diffs align columns by exact trimmed name and compare row count, column order, types, missing and distinct counts. A rename appears as a removal and addition. Two files can differ without any statistical changes.
* Metadata search covers latest column names, titles, sources and descriptions. Terms split on punctuation, underscores and camel case. All terms must match a prefix or a recognized concept. SQLite FTS5 BM25 weights are 6 for title, 3 for fields, 1 for source/description and 0.7 for concepts. Enter up to 16 terms. Results break ties by newest dataset ID.
* Similarity uses the small English vocabulary in [profile_csv.py](profile_csv.py). A postings index selects up to 500 fields from other latest schemas by shared concept count, then dataset and column order. Scoring adds up to 70 points for concept Jaccard overlap, 20 for compatible types, five each for similar distinct and missing fractions, and subtracts 20 for conflicting recognized units. Up to 12 rounded scores of 35 or more are shown. These are suggestions. Generic names, homonyms and unit abbreviations can mislead. No join, conversion or lineage link happens automatically.
* Lineage is a manually declared, acyclic graph at dataset level. Links persist across versions. No links are inferred from similarity.

## Local API

The browser uses the same JSON endpoints. IDs and revisions start at one. Column indexes start at zero. GET requests use query parameters. Send POST bodies as UTF-8 `application/json`. Errors have an `error` string. Invalid requests return 400, foreign hosts or origins 403 and storage failures 503.

| Method and path | Inputs and result |
|---|---|
| GET /api/search | Optional `q`, `offset`, `limit` (default 50, maximum 100). Returns total and items |
| GET /api/dataset | `id`, optional `rev`. Returns summary, selected profile, parents and children |
| GET /api/similar | `id`, `rev`, `column`. Returns scored fields and evidence |
| GET /api/diff | `id`, `from`, `to`. Returns row delta and schema/profile changes |
| POST /api/add | New dataset with `title`, `csv`, optional `description`, `source`. Append with `dataset`, `base` (latest revision), `csv`. Returns id and rev |
| POST /api/link | `parent`, `child`, optional boolean `remove` |
| GET /api/export | Complete shoal/1 JSON snapshot |
| POST /api/import | Snapshot object exactly as exported. Assigns new IDs and returns imported count |

For example, start a blank catalog and run these commands in a second terminal.

```sh
base=http://127.0.0.1:8765/api
curl -fsS "$base/add" -H 'Content-Type: application/json' -d '{"title":"Pier readings","csv":"station_id,temp_c\nB1,17.4\n"}'
curl -fsS "$base/search?q=temperature"
curl -fsS "$base/add" -H 'Content-Type: application/json' -d '{"dataset":1,"base":1,"csv":"station_id,temp_c,qc\nB1,17.4,true\n"}'
curl -fsS "$base/diff?id=1&from=1&to=2"
```

## Boundaries

Run on a trusted single-user machine only. The Python HTTP server binds to IPv4 loopback, checks Host and Origin and serves a fixed asset list. It has no authentication or encryption. Other local processes can use the API. Do not expose it via a proxy or tunnel. Only catalog non-sensitive data. Raw CSV is processed in memory. Titles, descriptions, column names, counts and hashes are persisted and can themselves reveal information. The app does not track source files or detect external edits. Re-upload to record a new version. No telemetry, external requests or remote connectors are used at runtime.

## Check the build

```sh
python3 -m unittest -v
python3 evaluate.py --datasets 5000 --trials 600 --verbose
```

For the optional browser workflow install Playwright in a separate environment and point it to a locally installed Chromium. The script starts the real server on temporary ports, uploads two versions, tests an invalid file, restarts, transfers the catalog and checks a phone viewport.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install playwright
CHROMIUM=/path/to/chromium .venv/bin/python smoke.py
```

See [evaluation and limits](BENCHMARKS.md), [source and data notices](SOURCES.md) and the [MIT license](LICENSE).
