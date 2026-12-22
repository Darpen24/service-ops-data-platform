{# The moment open tickets are measured against. Set the as_of var to repeat an earlier report. #}
{% macro as_of() %}
    {%- if var('as_of', none) -%} '{{ var("as_of") }}'::timestamptz {%- else -%} current_timestamp {%- endif -%}
{% endmacro %}
