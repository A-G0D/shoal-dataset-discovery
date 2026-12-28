"""One-pass CSV profiling and deterministic discovery features."""

import csv
import datetime as dt
import hashlib
import io
import json
import re

MAX_CSV = 4 * 1024 * 1024
TYPES = {"empty", "boolean", "integer", "decimal", "date", "datetime", "text"}
NUMBER = {"integer", "decimal"}


class Invalid(ValueError):
    pass


def require(condition, message="Invalid catalog format."):
    if not condition:
        raise Invalid(message)


def label(value, limit=100, optional=False):
    require(
        isinstance(value, str)
        and len(value) <= limit
        and value.isprintable()
        and (value.strip() or optional),
        f"Expected plain text up to {limit} characters.",
    )
    return value.strip()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def schema_hash(columns):
    fields = [[c["name"], c["type"]] for c in columns]
    return sha(json.dumps(fields, separators=(",", ":")).encode())


def infer(value):
    if value.lower() in ("true", "false"):
        return "boolean"
    if re.fullmatch(r"[+-]?(0|[1-9][0-9]*)", value):
        return "integer"
    if re.fullmatch(
        r"[+-]?(?:(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?|[0-9]+[eE][+-]?[0-9]+)",
        value,
    ):
        return "decimal"
    if re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            dt.datetime.fromisoformat(value)
            return "date" if len(value) == 10 else "datetime"
        except ValueError:
            pass
    return "text"


def profile(data):
    require(isinstance(data, str) and "\0" not in data, "Expected UTF-8 CSV text.")
    raw = data.encode()
    require(len(raw) <= MAX_CSV, "CSV exceeds 4 MiB.")
    reader = csv.reader(
        io.StringIO(data.removeprefix("\ufeff"), newline=""), strict=True
    )
    try:
        names = next(reader, [])
        require(1 <= len(names) <= 128, "Expected 1–128 column names.")
        names = [label(n) for n in names]
        require(
            len(set(n.casefold() for n in names)) == len(names),
            "Duplicate column names.",
        )
        columns = [dict(name=n, type="empty", nulls=0) for n in names]
        unique = [set() for n in names]
        rows = 0
        for row in reader:
            if not row:
                continue
            require(
                len(row) == len(names),
                f"Wrong field count near line {reader.line_num}.",
            )
            rows += 1
            require(
                rows <= 100000 and rows * len(names) <= 500000,
                "Too many rows or cells.",
            )
            for col, seen, value in zip(columns, unique, row):
                value = value.strip()
                if value in ("", "NA"):
                    col["nulls"] += 1
                    continue
                seen.add(value)
                old, new = col["type"], infer(value)
                if old == "empty":
                    col["type"] = new
                elif old != new:
                    col["type"] = "decimal" if {old, new} == NUMBER else "text"
    except csv.Error as err:
        raise Invalid(f"Invalid CSV near line {reader.line_num}.") from err
    require(rows, "Include at least one data row.")
    for col, seen in zip(columns, unique):
        col["distinct"] = len(seen)
    return dict(
        rows=rows, columns=columns, sha256=sha(raw), schema=schema_hash(columns)
    )


# Small, inspectable vocabulary, shared by the two indexes.
GROUPS = """temperature temp thermal
latitude lat
longitude lon lng
station site
identifier id code
precipitation rain rainfall
speed velocity
wind winds
wave waves swell
ocean sea marine
height elevation altitude
time timestamp datetime observed recorded
date day
species taxon
mass weight
oxygen o2
depth bathymetry
current currents
tide tidal tides
salinity salt
count abundance quantity
price cost
amount total
product item sku
region area
year annual
quality qc
average avg mean"""
ALIASES = {
    alias: line.split()[0] for line in GROUPS.splitlines() for alias in line.split()
}
UNITS = set("m mm cm km c f k kg g mg l s ms h knots mph kph psu pct".split())


def words(text):
    return re.findall(r"[^\W_]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower())


def concept(word):
    return ALIASES.get(word, word)


def tokens(name):
    return {concept(w) for w in words(name)} - UNITS


def search_terms(query):
    keys = words(query)
    require(0 < len(keys) <= 16, "Use 1–16 search terms.")
    return " AND ".join(f'("{w}"* OR "{concept(w)}")' for w in keys)


def score(a, b, rows_a, rows_b):
    left, right = tokens(a["name"]), tokens(b["name"])
    overlap = left & right
    if not overlap:
        return None
    types = {a["type"], b["type"]}
    compatible = "empty" not in types and (len(types) == 1 or types <= NUMBER)
    ua, ub = (set(words(c["name"])) & UNITS for c in (a, b))
    conflict = bool(ua and ub and ua != ub)
    score = 70 * len(overlap) / len(left | right) + 20 * compatible
    for key in ("distinct", "nulls"):
        score += 5 * (1 - abs(a[key] / rows_a - b[key] / rows_b))
    return dict(
        score=round(score - 20 * conflict),
        concepts=sorted(overlap),
        compatible=compatible,
        unit_warning=conflict,
    )


def changes(before, after):
    a, b = ({c["name"]: c for c in v["columns"]} for v in (before, after))
    common = a.keys() & b.keys()
    return dict(
        rows=after["rows"] - before["rows"],
        added=sorted(b.keys() - a.keys()),
        removed=sorted(a.keys() - b.keys()),
        reordered=[k for k in a if k in common] != [k for k in b if k in common],
        changed=[
            dict(name=k, field=f, before=a[k][f], after=b[k][f])
            for k in sorted(common)
            for f in ("type", "nulls", "distinct")
            if a[k][f] != b[k][f]
        ],
    )
