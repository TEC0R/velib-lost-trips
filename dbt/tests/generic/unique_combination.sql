{% test unique_combination(model, combination_of_columns) %}

{#- Fails for each combination of the given columns that appears more than once.
    Tests the grain on its own columns; dbt's built-in unique takes a single column. -#}

select
    {{ combination_of_columns | join(', ') }},
    count(*) as n_rows
from {{ model }}
group by {{ combination_of_columns | join(', ') }}
having count(*) > 1

{% endtest %}
