"""Collect one snapshot of a Velib' GBFS feed and store it as a Parquet file.

The feed only shows the present state of the stations: a snapshot that is not
taken is lost for good. Each run writes one file, partitioned by UTC day:

    raw/<feed>/date=YYYY-MM-DD/YYYYMMDDTHHMMSSZ.parquet

The file name repeats the UTC date, so it stays unique even outside its folder.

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


def write_parquet(payload: dict, fetched_at: dt.datetime, out: Path) -> int:
    """Write every station row with all API columns, plus when it was fetched."""
    feed_last_updated = int(payload.get("lastUpdatedOther") or payload["last_updated"])
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "stations.json"
        src.write_text(json.dumps(payload["data"]["stations"]))
        out.parent.mkdir(parents=True, exist_ok=True)
        con = duckdb.connect()
        # Values below come from this script, not from the feed: safe to inline.
        con.execute(
            f"""
            create table snapshot as
            select
                *,
                timestamptz '{fetched_at.isoformat()}' as fetched_at,
                to_timestamp({feed_last_updated}) as feed_last_updated
            from read_json_auto('{src}', format = 'array')
            """
        )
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
    rows = write_parquet(payload, fetched_at, out)
    print(f"{rows} stations written to {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
