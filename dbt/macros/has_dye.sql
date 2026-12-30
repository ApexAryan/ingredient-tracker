{# True when a label names a numbered artificial dye: "Red 40", "FD&C Yellow No. 5", "Blue #1", "Yellow Lake 5". #}
{% macro has_dye(label) -%}
{{ contains_pattern('upper(' ~ label ~ ')', '\\b(RED|YELLOW|BLUE|GREEN)\\s*(LAKE)?\\s*(NO\\.?|NUMBER|#)?\\s*(40|[1-6])\\b') }}
{%- endmacro %}

{# Wider check for calling a label dye-free: also catches chemical names and typos such as
   "FD&C RED N 40", "ALLURA RED" and "YELLOW 61". When in doubt, the product is left off the list. #}
{% macro may_have_dye(label) -%}
({{ has_dye(label) }} or {{ contains_pattern('upper(' ~ label ~ ')', 'FD ?& ?C|ALLURA|TARTRAZINE|SUNSET YELLOW|BRILLIANT BLUE|ERYTHROSINE|\\b(RED|YELLOW|BLUE|GREEN)\\s*(LAKE)?\\s*(NO?\\.?|#)?\\s*[0-9]') }})
{%- endmacro %}
