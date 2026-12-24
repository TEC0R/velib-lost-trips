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
| `station_information` | once a day, 04:17 Europe/Paris (03:17 UTC in winter, 02:17 UTC in summer) | one Parquet file: name, position, capacity |

An external scheduler ([cron-job.org](https://cron-job.org)) starts both feeds by calling
the workflow's `workflow_dispatch` API. The workflow also declares GitHub cron lines, but
GitHub's scheduler has not fired one since the repo was created (on 2026-12-24: 0
`schedule` runs, 17 manual runs), so they are not a working backup. If both ever fire
close together, a guard skips any `station_status` snapshot taken less than 3 minutes
after the previous one, so there are no duplicate snapshots. `station_information` has
no guard.

A second workflow, [watchdog.yml](.github/workflows/watchdog.yml), runs every 30 minutes
(at :11 and :41). It reads the commits of `main` through the GitHub API (no download of
`raw/`) and fails when the last `data: station_status` commit is more than 20 minutes
old. GitHub's failed-run e-mail then alerts the owner, if the notification settings send
it. Its limit: it relies on GitHub's cron, which has not fired yet in this repo. It
protects only once its own schedule has actually run, and it cannot alert if GitHub
Actions itself is down. Check that protection is live with
`gh run list --workflow watchdog.yml --event schedule`: a `success` line about every 30
minutes means it is. A single red run can be a delayed trigger (a gap of 1,613 s between
two snapshots has happened in normal running): act on two red runs in a row.

Test it by hand: Actions tab, `watchdog`, Run workflow, set max age to `0`. The run turns
red with the age and the last snapshot in its log.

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
```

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
