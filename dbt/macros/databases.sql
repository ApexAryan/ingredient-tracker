{# The few places where DuckDB and Snowflake need different SQL. Everything else is shared. #}

{# True when the pattern appears anywhere in the text. #}
{% macro contains_pattern(text, pattern) -%}
{%- if target.type == 'snowflake' -%}
(regexp_instr({{ text }}, $${{ pattern }}$$) > 0)
{%- else -%}
regexp_matches({{ text }}, '{{ pattern }}')
{%- endif -%}
{%- endmacro %}

{# Joins a row to each value in its list, as a column named "ingredient". #}
{% macro each_ingredient(list) -%}
{%- if target.type == 'snowflake' -%}
cross join lateral (select value::string as ingredient from table(flatten(input => {{ list }})))
{%- else -%}
cross join unnest({{ list }}) as list(ingredient)
{%- endif -%}
{%- endmacro %}
