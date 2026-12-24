{% test unique_combination_of_columns(model, combination_of_columns) %}

{{ config(severity='warn') }}

{#- Documented in _generic_tests.yml (single source of truth for what each test checks). -#}

select
    {{ combination_of_columns | join(', ') }},
    count(*) as n_rows
from {{ model }}
group by {{ combination_of_columns | join(', ') }}
having count(*) > 1

{% endtest %}
