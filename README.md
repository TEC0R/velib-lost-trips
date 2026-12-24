# velib-lost-trips

How many Velib' trips are lost because a station has no bike or no free dock,
and which stations should be rebalanced each morning to win them back.

## The story

Velib' is Paris's bike-sharing network: about 1,500 stations. At rush hour, a rider
who finds their station empty, or a full station at the end of the ride, often gives
up. Each of those moments is a trip the operator loses.

This project treats the operator as a client. The question is: **which stations
should the rebalancing teams refill or empty before the morning peak, and how many
trips would that save?** The answer goes from raw data to a daily rebalancing list.

The [scoping note](docs/scoping-note.md) defines the two metrics, lost trips at empty
stations and detours at full ones, with their scope and limits.

## Where the data comes from

The Velib' Metropole open-data feed (GBFS) gives the present state of every station:
bikes available (mechanical and electric), free docks, and whether the station rents
and returns. It keeps no history. A snapshot that is not taken is lost for good, so
collection started on 24 December 2026, before anything else was built.

### Licence of the data

The feed is published under the
[Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/summary/), as
stated on its [data.gouv.fr page](https://www.data.gouv.fr/datasets/velib-velos-et-bornes-disponibilite-temps-reel).
The snapshots in `raw/`, and any database derived from them and published here, are
therefore also under the ODbL.

Data: © Smovengo / Syndicat Autolib' Vélib' Métropole.

## What runs today

A GitHub Actions workflow ([collect.yml](.github/workflows/collect.yml)) runs
[collect.py](collector/collect.py):

| Feed | When | What one run writes |
|---|---|---|
| `station_status` | every 5 minutes | one Parquet file, one row per station (about 1,500 rows, 24 KB) |
| `station_information` | once a day, 03:17 UTC | one Parquet file: name, position, capacity |

Two triggers start `station_status`: an external scheduler that calls the workflow's
`workflow_dispatch` API every 5 minutes, and GitHub's own cron as a backup. When both
fire close together, a guard skips any snapshot taken less than 3 minutes after the
previous one, so there are no duplicates.

Files are partitioned by UTC day:

```
raw/station_status/date=2026-12-24/20261224T101500Z.parquet
raw/station_information/date=2026-12-24/20261224T031700Z.parquet
```

Each row keeps every column of the feed, plus `fetched_at` (when the snapshot was
taken) and `feed_last_updated` (when the publisher last refreshed the feed).
`last_reported` is the station's own clock, not the snapshot time.

Read everything collected so far with DuckDB:

```sql
select date, count(*) as station_rows
from 'raw/station_status/*/*.parquet'
group by date
order by date;
```

Known limits: a trigger can be late or missed, so small gaps are expected (two
snapshots are between 3 and about 8 minutes apart); a failed run writes nothing rather
than a fake snapshot.

## Run dbt locally

The dbt project in [dbt/](dbt/) reads the Parquet files under `raw/` in place, through
DuckDB: there is no load step. Its sources check freshness on `fetched_at`
(`station_status` warns after 15 minutes, errors after 1 hour).

```bash
git pull                                   # fetch the latest snapshots (about 7 MB a day)
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r dbt/requirements.txt
cd dbt                                     # dbt finds profiles.yml here
../.venv/bin/dbt debug
../.venv/bin/dbt source freshness
../.venv/bin/dbt test --select source:velib       # source checks: flags are 0 or 1
../.venv/bin/dbt build --select stg_station_status  # builds the staging view and runs its tests
```

`stg_station_status` is the staging view of `velib.station_status`: one row per station
per snapshot, renamed and cast, nothing filtered. Its tests are described in
`dbt/models/staging/schema.yml`; the check that a station exists in `station_information`
only warns, because a station opened during the day appears there at the next daily
snapshot.

The DuckDB database (`dbt/velib.duckdb`) is local and ignored by git.

Each layer lands in its own schema: `staging`, `intermediate` and `marts`, set in
[dbt/dbt_project.yml](dbt/dbt_project.yml). The descriptions, columns and tests of each
layer's models live in that layer's `schema.yml`.

## What comes next

1. An Airflow DAG: load the snapshots incrementally, add the weather, then refresh
   the dbt models.
2. dbt models in layers (staging, intermediate, marts), with tests, unit tests and
   contracts, run on DuckDB and BigQuery. The project and its sources exist; the
   models come next.
3. Volume handling: about 440,000 rows a day, partitions, incremental models, bytes
   scanned measured.
4. A semantic layer: the "empty station at peak hour" rate defined once.
5. The deliverables: a scoping note, a dashboard, a daily rebalancing list, and a
   five-page readout with three recommendations.
