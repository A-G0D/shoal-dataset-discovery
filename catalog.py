"""SQLite store. Each public write owns a single transaction."""

import json
import re
import sqlite3

from profile_csv import (
    Invalid,
    TYPES,
    changes,
    concept,
    label,
    profile,
    require,
    schema_hash,
    score,
    search_terms,
    tokens,
    words,
)

DDL = """
CREATE TABLE IF NOT EXISTS dataset(
    id INTEGER PRIMARY KEY, title TEXT UNIQUE COLLATE NOCASE, description TEXT, source TEXT,
    rev INTEGER DEFAULT 0, rows INTEGER, width INTEGER);
CREATE TABLE IF NOT EXISTS version(
    dataset INTEGER REFERENCES dataset, rev INTEGER, body TEXT,
    PRIMARY KEY(dataset,rev));
CREATE TABLE IF NOT EXISTS edge(
    parent INTEGER REFERENCES dataset, child INTEGER REFERENCES dataset,
    PRIMARY KEY(parent,child));
CREATE INDEX IF NOT EXISTS upstream ON edge(child);
CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(title, fields, notes, concepts);
CREATE TABLE IF NOT EXISTS posting(
    term TEXT, dataset INTEGER REFERENCES dataset, col INTEGER,
    PRIMARY KEY(term,dataset,col)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS posting_owner ON posting(dataset);
"""
FORMAT = "shoal/1"
MAX_TRANSFER = 32 * 1024 * 1024


def number(n, maximum=2**63 - 1, minimum=1):
    require(type(n) is int and minimum <= n <= maximum, "Invalid number.")
    return n


def shape(obj, keys):
    require(type(obj) is dict and set(obj) == set(keys.split()))


def validate(v):
    shape(v, "rows columns sha256 schema")
    rows = number(v["rows"], 100000)
    cols = v["columns"]
    require(type(cols) is list and 1 <= len(cols) <= 128 and rows * len(cols) <= 500000)
    for c in cols:
        shape(c, "name type distinct nulls")
        require(
            label(c["name"]) == c["name"]
            and isinstance(c["type"], str)
            and c["type"] in TYPES
        )
        filled = rows - number(c["nulls"], rows, 0)
        number(c["distinct"], filled, int(filled > 0))
        require((filled == 0) == (c["type"] == "empty"))
    require(len({c["name"].casefold() for c in cols}) == len(cols))
    require(isinstance(v["sha256"], str) and re.fullmatch("[0-9a-f]{64}", v["sha256"]))
    require(schema_hash(cols) == v["schema"], "Schema checksum mismatch.")


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def init(db):
    db.executescript(DDL)


def _new(db, title, description, source):
    try:
        return db.execute(
            "INSERT INTO dataset(title,description,source) VALUES (?,?,?)",
            (label(title), label(description, 320, True), label(source, 80)),
        ).lastrowid
    except sqlite3.IntegrityError as err:
        raise Invalid(
            "That title already exists. Use Add version or choose another title."
        ) from err


def _index(db, key, versions, start=0):
    for rev, v in enumerate(versions, start + 1):
        db.execute("INSERT INTO version VALUES (?,?,?)", (key, rev, json.dumps(v)))
    cols = v["columns"]
    db.execute(
        "UPDATE dataset SET rev=?, rows=?, width=? WHERE id=?",
        (rev, v["rows"], len(cols), key),
    )
    title, desc, source = db.execute(
        "SELECT title,description,source FROM dataset WHERE id=?", (key,)
    ).fetchone()
    fields = " ".join(c["name"] for c in cols)
    parts = [" ".join(words(t)) for t in (title, fields, desc + " " + source)]
    concepts = " ".join(sorted({concept(w) for part in parts for w in part.split()}))
    db.execute("DELETE FROM search WHERE rowid=?", (key,))
    db.execute(
        "INSERT INTO search(rowid,title,fields,notes,concepts) VALUES (?,?,?,?,?)",
        (key, *parts, concepts),
    )
    db.execute("DELETE FROM posting WHERE dataset=?", (key,))
    db.executemany(
        "INSERT INTO posting VALUES (?,?,?)",
        ((t, key, i) for i, c in enumerate(cols) for t in sorted(tokens(c["name"]))),
    )


def summary(db, key):
    row = db.execute("SELECT * FROM dataset WHERE id=?", (number(key),)).fetchone()
    require(row, "Dataset not found.")
    return dict(row)


def add(db, csv, title="", description="", source="Local CSV", dataset=None, base=None):
    v = profile(csv)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if dataset is None:
            key, rev = _new(db, title, description, source), 0
        else:
            key = number(dataset)
            rev = summary(db, key)["rev"]
            require(
                rev == number(base), "A newer version exists. Reload before adding."
            )
            require(
                version(db, key, rev)["sha256"] != v["sha256"],
                "Identical to the latest version.",
            )
        _index(db, key, [v], rev)
    return {"id": key, "rev": rev + 1}


def search(db, q="", offset=0, limit=50):
    q = label(q, 160, True)
    params = []
    order = "id DESC"
    sql = " FROM dataset"
    if q:
        sql += " JOIN search ON search.rowid=dataset.id WHERE search MATCH ?"
        params.append(search_terms(q))
        order = "bm25(search,6,3,1,0.7),id DESC"
    total = db.execute("SELECT count(*)" + sql, params).fetchone()[0]
    rows = db.execute(
        "SELECT dataset.*" + sql + " ORDER BY " + order + " LIMIT ? OFFSET ?",
        (*params, number(limit, 100), number(offset, minimum=0)),
    )
    return dict(total=total, items=list(map(dict, rows)))


def version(db, key, rev):
    row = db.execute(
        "SELECT body FROM version WHERE dataset=? AND rev=?", (number(key), number(rev))
    ).fetchone()
    require(row, "Version not found.")
    return json.loads(row[0])


def detail(db, key, rev=None):
    d = summary(db, key)
    d["selected"] = d["rev"] if rev is None else number(rev)
    d["profile"] = version(db, key, d["selected"])
    for direction, near, far in (
        ("parents", "child", "parent"),
        ("children", "parent", "child"),
    ):
        d[direction] = list(
            map(
                dict,
                db.execute(
                    f"SELECT id,title FROM dataset JOIN edge ON {far}=id WHERE {near}=? ORDER BY title",
                    (key,),
                ),
            )
        )
    return d


def diff(db, key, older, newer):
    return changes(version(db, key, older), version(db, key, newer))


def similar(db, key, rev, column):
    v = version(db, key, rev)
    a = v["columns"][number(column, len(v["columns"]) - 1, 0)]
    terms = sorted(tokens(a["name"]))
    if not terms:
        return []
    placeholders = ",".join("?" for _ in terms)
    # Rank at most 500 candidates by shared concepts before loading profiles.
    candidates = db.execute(
        f"""
        SELECT dataset, col FROM posting WHERE term IN ({placeholders}) AND dataset!=?
        GROUP BY dataset,col ORDER BY count(*) DESC,dataset,col LIMIT 500""",
        (*terms, key),
    )
    out = []
    cache = {}
    for other, i in candidates:
        if other not in cache:
            d = summary(db, other)
            cache[other] = (d["title"], version(db, other, d["rev"]))
        title, b = cache[other]
        c = b["columns"][i]
        result = score(a, c, v["rows"], b["rows"])
        if result and result["score"] >= 35:
            out.append(
                dict(id=other, title=title, name=c["name"], type=c["type"], **result)
            )
    return sorted(out, key=lambda x: (-x["score"], x["title"], x["name"]))[:12]


def _edge(db, parent, child):
    summary(db, parent)
    summary(db, child)
    loop = db.execute(
        """WITH RECURSIVE descendants(id) AS (
        SELECT ? UNION SELECT child FROM edge JOIN descendants ON parent=id)
        SELECT 1 FROM descendants WHERE id=?""",
        (child, parent),
    ).fetchone()
    require(not loop, "This link would create a cycle.")
    try:
        db.execute("INSERT INTO edge VALUES (?,?)", (parent, child))
    except sqlite3.IntegrityError as err:
        raise Invalid("These datasets are already linked.") from err


def link(db, parent, child, remove=False):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if remove is True:
            result = db.execute(
                "DELETE FROM edge WHERE parent=? AND child=?",
                (number(parent), number(child)),
            )
            require(result.rowcount, "Link not found.")
        else:
            require(remove is False)
            _edge(db, parent, child)
    return {"ok": True}


def export(db):
    entries = []
    for d in db.execute("SELECT * FROM dataset ORDER BY id"):
        item = {k: d[k] for k in ("title", "source", "description")}
        item["versions"] = [
            json.loads(r[0])
            for r in db.execute(
                "SELECT body FROM version WHERE dataset=? ORDER BY rev", (d["id"],)
            )
        ]
        entries.append(item)
    edges = db.execute(
        """SELECT p.title,c.title FROM edge
        JOIN dataset p ON p.id=parent JOIN dataset c ON c.id=child ORDER BY parent,child"""
    )
    return dict(format=FORMAT, datasets=entries, edges=list(map(list, edges)))


def restore(db, snapshot):
    shape(snapshot, "format datasets edges")
    require(
        snapshot["format"] == FORMAT
        and type(snapshot["datasets"]) is list
        and type(snapshot["edges"]) is list
    )
    keys = {}
    with db:
        db.execute("BEGIN IMMEDIATE")
        for d in snapshot["datasets"]:
            shape(d, "title description source versions")
            versions = d["versions"]
            require(type(versions) is list and versions)
            for v in versions:
                validate(v)
            key = _new(db, d["title"], d["description"], d["source"])
            _index(db, key, versions)
            keys[d["title"]] = key
        for pair in snapshot["edges"]:
            require(
                type(pair) is list
                and len(pair) == 2
                and all(isinstance(t, str) and t in keys for t in pair)
            )
            _edge(db, keys[pair[0]], keys[pair[1]])
    return {"imported": len(keys)}
