{% test zero_or_one(model, column_name) %}

{{ config(severity='warn') }}

{#- Documented in _generic_tests.yml (single source of truth for what each test checks). -#}

select {{ column_name }}
from {{ model }}
where
    {{ column_name }} is not null
    and {{ column_name }} not in (0, 1)

{% endtest %}
