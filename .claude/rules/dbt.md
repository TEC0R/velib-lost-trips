---
paths:
  - "dbt/**"
---

# dbt rules

Check every change under `dbt/` against these rules before building or opening a PR.

## Project layout

- `dbt_project.yml` holds the skeleton (paths, layers, `+schema`) plus tool settings under
  `flags:`, never a model or test config. The `+schema` of each layer is `staging`,
  `intermediate`, `marts`. Materializations, other configs, descriptions, columns
  and tests go in the layer's `schema.yml` or in the test properties `.yml`, never in `dbt_project.yml`.
- One `schema.yml` per layer folder. Sources live in `models/staging/sources.yml`.
- Each model sets its materialization in its `schema.yml` entry (`config: {materialized: …}`).

## Tests

- `sources.yml` holds freshness only (`warn_after`, no `error_after`). Type and value tests sit
  on the staging models.
- Every test warns and never fails the build:
  - no `{{ config(...) }}` in any `.sql` file (models, generic tests, singular tests): every
    config lives in YAML;
  - built-in and generic tests (`not_null`, `unique`, `relationships`, `accepted_values`,
    `zero_or_one`, …): `config:` then `severity: warn` on each use in `schema.yml`. A generic
    test use without `severity: warn` errors (the generic definition no longer warns by default);
  - singular tests: a properties `.yml` under `tests/` (`tests/_singular_tests.yml`) with
    `data_tests:` and, per test, `name`, `description` and `config:` then `severity: warn`.
    (`flags: partial_parse: false` in `dbt_project.yml` keeps dbt 1.12.8 from dropping it.)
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
