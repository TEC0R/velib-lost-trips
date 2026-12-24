---
paths:
  - "dbt/**"
---

# dbt rules

Check every change under `dbt/` against these rules before building or opening a PR.

## Project layout

- `dbt_project.yml` is the skeleton only: paths, layers, and the `+schema` each layer lands in
  (`staging`, `intermediate`, `marts`). Materializations, other configs, descriptions, columns
  and tests go in the layer's `schema.yml` or in the test files, never in `dbt_project.yml`.
- One `schema.yml` per layer folder. Sources live in `models/staging/sources.yml`.
- Each model sets its materialization in its `schema.yml` entry (`config: {materialized: …}`).

## Tests

- `sources.yml` holds freshness only (`warn_after`, no `error_after`). Type and value tests sit
  on the staging models.
- Every test warns and never fails the build:
  - generic and singular tests: `{{ config(severity='warn') }}` in the test file;
  - built-in tests (`not_null`, `unique`, `relationships`, `accepted_values`): `config:` then
    `severity: warn` on each use in `schema.yml`.
- Reuse a generic test from `tests/generic/` before writing a test inline. A new generic test
  gets its entry in `tests/generic/_generic_tests.yml` (what it checks, its arguments, a usage
  line).
- Naming: a generic test is named after what the column must be, like `not_null`
  (`zero_or_one`, `not_negative`); a singular test states its rule in plain words
  (`bike_types_add_up_to_total`).
- No unit tests unless asked.

## Staging SQL

- A `source` CTE reads `{{ source(...) }}` with one explicit `cast` per column, never
  `select *`.
- The final select is the staged step itself (renames, strict casts, derived columns) and
  reads from `source`. No trailing CTE that only repeats the fields.
- 0/1 flags become booleans with a strict cast:
  `case x when 1 then true when 0 then false end`, plus `not_null` (warn) in `schema.yml`.
- The Hive partition column `date` is not kept: the business day is cut in Paris time later.
