# velib-lost-trips

- Every change goes through its own pull request. An agent never merges one: the owner reviews
  and merges.
- Rules for the dbt project: [.claude/rules/dbt.md](.claude/rules/dbt.md). They load when a
  file under `dbt/` is touched; check every dbt change against them.
