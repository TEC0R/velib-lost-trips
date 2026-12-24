{% test within_range(model, column_name, min_value, max_value) %}

{{ config(severity='warn') }}

{#- Documented in _generic_tests.yml (single source of truth for what each test checks). -#}

select {{ column_name }}
from {{ model }}
where {{ column_name }} < {{ min_value }}
   or {{ column_name }} > {{ max_value }}

{% endtest %}
