{#
    Post-hook on everything dbt builds: give the object to the transformers
    group (02A section 5, revision 15, V15).

    Databricks makes the creator the owner, and only an owner can replace an
    object. Your builds run as svc_dev and CI's as svc_pipeline, so without a
    shared owner neither could rebuild what the other built. Owned by the
    group, any member can.

    Snowflake: a no-op, since objects are already owned by the TRANSFORMER
    role, whoever signs in. DuckDB: no roles, a no-op. Any other target
    raises, so a new platform decides ownership on purpose.
#}
{% macro hand_to_transformers() %}
    {{ return(adapter.dispatch('hand_to_transformers', 'retail')()) }}
{% endmacro %}

{% macro default__hand_to_transformers() %}
    {{ exceptions.raise_compiler_error(
        "hand_to_transformers() is not implemented for target type '" ~ target.type ~ "' (02A section 5)"
    ) }}
{% endmacro %}

{% macro duckdb__hand_to_transformers() %}{% endmacro %}

{% macro snowflake__hand_to_transformers() %}{% endmacro %}

{% macro databricks__hand_to_transformers() %}
    {%- set kind = 'view' if model.config.materialized in ['view', 'metric_view'] else 'table' -%}
    alter {{ kind }} {{ this }} owner to `transformers`
{%- endmacro %}
