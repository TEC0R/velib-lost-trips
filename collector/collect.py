"""Collect one snapshot of a Velib' GBFS feed and store it as a Parquet file.

The feed only shows the present state of the stations: a snapshot that is not
taken is lost for good. Each run writes one file, partitioned by UTC day:

    raw/<feed>/date=YYYY-MM-DD/YYYYMMDDTHHMMSSZ.parquet

The file name repeats the UTC date, so it stays unique even outside its folder.

Every file of a feed must carry the same columns and types, or the dbt glob over
raw/<feed>/ breaks. CONTRACT below says which ones, in which order. A snapshot
that does not match it (column added, removed or retyped) fails the run with
exit code 2 and nothing is written: the owner extends the contract on purpose.

Usage: python collector/collect.py station_status|station_information [--root .]
"""

import argparse
import datetime as dt
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import duckdb

BASE_URL = "https://velib-metropole-opendata.smovengo.cloud/opendata/Velib_Metropole/"
FEEDS = ("station_information", "station_status")
ATTEMPTS = 3

# Columns the API must return, in the order they are stored, with the DuckDB
# type stored in the Parquet file. Same names, order and types as the files
# already under raw/. fetched_at and feed_last_updated come last.
CONTRACT = {
    "station_status": {
        "station_id": "BIGINT",
        "num_bikes_available": "BIGINT",
        "numBikesAvailable": "BIGINT",
        "num_bikes_available_types": "STRUCT(mechanical BIGINT, ebike BIGINT)[]",
        "num_docks_available": "BIGINT",
        "numDocksAvailable": "BIGINT",
        "is_installed": "BIGINT",
        "is_returning": "BIGINT",
        "is_renting": "BIGINT",
        "last_reported": "BIGINT",
        "stationCode": "VARCHAR",
        "station_opening_hours": "JSON",
    },
    "station_information": {
        "station_id": "BIGINT",
        "stationCode": "VARCHAR",
        "name": "VARCHAR",
        "lat": "DOUBLE",
        "lon": "DOUBLE",
        "capacity": "BIGINT",
        "station_opening_hours": "JSON",
        "rental_methods": "VARCHAR[]",
    },
}


# What `read_json_auto` may infer for a stored type, when it is not that type.
# station_opening_hours is null for every station today: DuckDB infers the
# type "NULL" and stores it as JSON. Any real value infers another type, which
# fails the check, as it should: the contract is then wrong, not the feed.
INFERRED_AS = {"JSON": {"JSON", '"NULL"'}}


class SchemaDrift(Exception):
    """The API columns or types differ from CONTRACT."""


def fetch(feed: str) -> dict:
    """Return the feed payload, retrying before giving up.

    A failed run writes nothing: a visible gap is better than a fake snapshot.
    """
    # The server answers 403 to Python's default User-Agent.
    request = urllib.request.Request(
        f"{BASE_URL}{feed}.json",
        headers={"User-Agent": "velib-snapshot-collector/1.0"},
    )
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.load(response)
            if not payload["data"]["stations"]:
                raise ValueError("the feed returned no station")
            return payload
        except Exception as error:  # network, HTTP, JSON or shape error
            print(f"attempt {attempt}/{ATTEMPTS} failed: {error}", file=sys.stderr)
            if attempt == ATTEMPTS:
                raise
            time.sleep(10 * attempt)
    raise AssertionError("unreachable")


def check_contract(feed: str, found: dict) -> None:
    """Raise SchemaDrift unless `found` (column -> type) equals the feed contract.

    DuckDB infers the types from the values: a text where a number was, a float
    in an integer column or an all-null column shows up as a different type.
    """
    expected = CONTRACT[feed]
    problems = [f"column removed: {c}" for c in expected if c not in found]
    problems += [f"column added: {c} ({t})" for c, t in found.items() if c not in expected]
    problems += [
        f"type changed: {c} {expected[c]} -> {t}"
        for c, t in found.items()
        if c in expected and t not in INFERRED_AS.get(expected[c], {expected[c]})
    ]
    if problems:
        raise SchemaDrift(f"{feed} does not match CONTRACT in collect.py: " + "; ".join(problems))


def write_parquet(feed: str, payload: dict, fetched_at: dt.datetime, out: Path) -> int:
    """Write every station row with all API columns, plus when it was fetched.

    The inferred schema is checked before anything is written, then the columns
    are selected by name in contract order: the order of the top-level columns in
    the API response does not matter. Inside a struct it does: the field order
    inferred from the first station is checked, so a reorder there fails the run
    like any other drift.
    """
    feed_last_updated = int(payload.get("lastUpdatedOther") or payload["last_updated"])
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "stations.json"
        src.write_text(json.dumps(payload["data"]["stations"]))
        con = duckdb.connect()
        con.execute(f"create table api as select * from read_json_auto('{src}', format = 'array')")
        found = {name: kind for name, kind, *_ in con.execute("describe api").fetchall()}
        check_contract(feed, found)
        columns = ", ".join(f'cast("{name}" as {kind}) as "{name}"' for name, kind in CONTRACT[feed].items())
        # Values below come from this script, not from the feed: safe to inline.
        con.execute(
            f"""
            create table snapshot as
            select
                {columns},
                timestamptz '{fetched_at.isoformat()}' as fetched_at,
                to_timestamp({feed_last_updated}) as feed_last_updated
            from api
            """
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        con.execute(f"copy snapshot to '{out}' (format parquet, compression zstd)")
        return con.execute("select count(*) from snapshot").fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("feed", choices=FEEDS)
    parser.add_argument("--root", default=".", help="folder that holds raw/")
    args = parser.parse_args()

    fetched_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    payload = fetch(args.feed)
    out = (
        Path(args.root)
        / "raw"
        / args.feed
        / f"date={fetched_at:%Y-%m-%d}"
        / f"{fetched_at:%Y%m%dT%H%M%SZ}.parquet"
    )
    try:
        rows = write_parquet(args.feed, payload, fetched_at, out)
    except SchemaDrift as error:
        print(f"schema drift, nothing written: {error}", file=sys.stderr)
        sys.exit(2)
    print(f"{rows} stations written to {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
