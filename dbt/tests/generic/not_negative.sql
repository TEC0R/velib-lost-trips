{% test not_negative(model, column_name) %}

{{ config(severity='warn') }}

{#- Documented in _generic_tests.yml (single source of truth for what each test checks). -#}

select {{ column_name }}
from {{ model }}
where {{ column_name }} < 0

{% endtest %}
