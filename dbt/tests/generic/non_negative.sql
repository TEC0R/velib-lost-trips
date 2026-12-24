{% test non_negative(model, column_name) %}

{#- Fails for each row where the column is below zero. NULL passes: add not_null to forbid it. -#}

select {{ column_name }}
from {{ model }}
where {{ column_name }} < 0

{% endtest %}
