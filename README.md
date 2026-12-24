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
The [episode rules](docs/episode-rules.md) fix the grain, key, opening and closing rules of
the empty and full station episodes that the intermediate layer will build, and list the
three questions the owner decided on 24 December 2026.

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

Every file of a feed must have the same columns, in the same order, with the same types,
or the dbt glob over `raw/<feed>/` breaks. The collector holds that contract in
`CONTRACT` ([collect.py](collector/collect.py)) and checks each snapshot before writing
it. A column removed, added or retyped by the API makes the run exit with code 2 and
write nothing, so the `collect` run turns red and GitHub e-mails the owner. That snapshot
is lost for good, and so is each following one until the contract is updated to the new
schema, in the same change as the dbt staging model: at the 5-minute cadence, up to 12
`station_status` snapshots an hour. A visible gap is better than a file that breaks the
glob.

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

The rules every dbt change follows are in [.claude/rules/dbt.md](.claude/rules/dbt.md).

The dbt project in [dbt/](dbt/) reads the Parquet files under `raw/` in place, through
DuckDB: there is no load step. Its sources check freshness on `fetched_at`
(`station_status` warns after 15 minutes; freshness only warns, it never errors).

```bash
git pull                                   # fetch the latest snapshots (about 7 MB a day)
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r dbt/requirements.txt
cd dbt                                     # dbt finds profiles.yml here
../.venv/bin/dbt debug
../.venv/bin/dbt source freshness
../.venv/bin/dbt build --select stg_station_status  # builds the staging view and runs its tests
../.venv/bin/dbt build --select stg_station_information  # same for the station descriptions
```

Where the checks sit: sources (`dbt/models/staging/sources.yml`) hold freshness only; the
type and value tests live on the staging models. Every test warns and never fails the
build (severity is set on each test, see "Reusable data tests"): read the warnings in the
dbt output, in the `WARN` lines and in the final summary of `dbt build`
(`Done. PASS=… WARN=… ERROR=…`).

`stg_station_status` is the staging view of `velib.station_status`: one row per station
per snapshot, renamed and cast, nothing filtered. Its tests are described in
`dbt/models/staging/schema.yml`; the check that a station exists in `station_information`
warns on an orphan, which is expected for a few hours because a station opened during the
day appears there at the next daily snapshot. The three flags (`is_installed`,
`is_renting`, `is_returning`) are cast strictly: only 0 and 1 become false and true, any
other value becomes null and the `not_null` test warns.

`stg_station_information` is the staging view of `velib.station_information`: one row per
station per daily snapshot (name, position, capacity, payment methods), renamed and cast,
nothing filtered and nothing deduplicated, so a station appears once per snapshot. Its key
is `station_id` plus `fetched_at`; position is checked by `within_range` (inside the Paris
area) and capacity by `not_negative`, both warnings. The singular test
`bikes_and_docks_fit_station_capacity` also warns for each station whose bikes plus free
docks exceeded its capacity in the last 24 hours (seen since 2026-12-24). Which snapshot
is the current one for a station is decided later, in the intermediate layer.

### Staging model structure

Every staging model has two parts: a `source` CTE that forces the types, and a final select
that is the staged step itself. The `source` CTE reads `{{ source(...) }}` with one explicit
`cast` per column (the type the source has, so no value changes), never `select *`. The
final select does the renames, the strict casts and the derived columns, reads from
`source`, and no trailing CTE only repeats the fields.

```sql
with source as (
    select
        cast(station_id as bigint) as station_id,
        cast(fetched_at as timestamptz) as fetched_at,
        ...
    from {{ source('velib', 'station_status') }}
)

select
    station_id,
    stationCode as station_code,
    ...
from source
```

The DuckDB database (`dbt/velib.duckdb`) is local and ignored by git.

Each layer lands in its own schema: `staging`, `intermediate` and `marts`, set in
[dbt/dbt_project.yml](dbt/dbt_project.yml). Rule: `dbt_project.yml` holds the skeleton
(paths, layers, `+schema`) plus tool settings under `flags:`, never a model or test config;
materializations, other configs, descriptions, columns and tests live in that layer's
`schema.yml` (and in the test properties `.yml`).

## Reusable data tests

The project's generic tests live in [dbt/tests/generic/](dbt/tests/generic/) and are
described in [dbt/tests/generic/_generic_tests.yml](dbt/tests/generic/_generic_tests.yml)
(what each checks, its arguments, a usage line; they also show in `dbt docs`). Before
writing a test inline in a properties file, reuse one of them or add a new generic test
there, with its entry in that file. `zero_or_one` is in the glossary and not used for now.

Rule: tests warn and never fail the build. No `{{ config(...) }}` in any `.sql` file: every
config lives in YAML. Severity is set on each use of a built-in or generic test
(`not_null`, `unique`, `relationships`, `accepted_values`, `not_negative`, `within_range`, …)
with `config:` then `severity: warn` in the `schema.yml`; a generic test use without it
errors. Singular tests are declared in
[dbt/tests/_singular_tests.yml](dbt/tests/_singular_tests.yml) with `config:` then
`severity: warn`. Not in `dbt_project.yml`. Read the warnings in the dbt output: the `WARN`
lines and the final summary of `dbt build`.

`flags: partial_parse: false` in `dbt/dbt_project.yml` keeps dbt 1.12.8 from dropping the
severity of the singular tests after a `.sql` edit.

Naming: a generic test is named after what the column must be, like dbt's `not_null`
(`zero_or_one`, `not_negative`); a singular test (`dbt/tests/*.sql`) says the rule it checks
in plain words (`bike_types_add_up_to_total`).

## What comes next

1. An Airflow DAG: load the snapshots incrementally, add the weather, then refresh
   the dbt models.
2. dbt models in layers (staging, intermediate, marts), with tests, unit tests and
   contracts, run on DuckDB and BigQuery. The project, its sources and the
   first staging model exist; the intermediate and marts models come next.
3. Volume handling: about 440,000 rows a day, partitions, incremental models, bytes
   scanned measured.
4. A semantic layer: the "empty station at peak hour" rate defined once.
5. The deliverables: a scoping note, a dashboard, a daily rebalancing list, and a
   five-page readout with three recommendations.
