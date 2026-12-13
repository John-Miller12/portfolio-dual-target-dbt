{#
    Post-hook for semantic models: grant the reader role SELECT on this
    object and on the tables it uses (02A section 6, control 2, revision 12).

    The tables are this model's refs, which render_semantic() checks match the
    semantic definition, so a mart no semantic view uses is never granted.
    Returns the grants as SQL (one per line, ';'-separated) instead of running
    them, so rendering at compile time grants nothing.

    DuckDB has no roles, so it is a no-op. Snowflake: plain SQL on a semantic
    view needs only SELECT on the view; Cortex Analyst also needs SELECT on its
    tables. USAGE on the marts schema comes from bootstrap(). The marts use
    copy_grants, so a rebuild keeps these grants.
    Databricks: SELECT on the metric view only. Views run with their owner's
    rights, so the reader should need nothing on the marts (02A section 6,
    V13); widen to the tables, as on Snowflake, only if V13 fails.
    The default raises so a semantic model can't be built on a warehouse
    without its grant being defined.
#}
{% macro grant_reader() %}
    {{ return(adapter.dispatch('grant_reader', 'retail')()) }}
{% endmacro %}

{% macro default__grant_reader() %}
    {{ exceptions.raise_compiler_error(
        "grant_reader() is not implemented for target type '" ~ target.type ~ "' (02A section 6)"
    ) }}
{% endmacro %}

{% macro duckdb__grant_reader() %}{% endmacro %}

{% macro snowflake__grant_reader() %}
    {%- for node_id in model.depends_on.nodes if node_id.startswith('model.') -%}
        {%- set node = graph.nodes[node_id] -%}
        {%- set table = api.Relation.create(database=node.database, schema=node.schema, identifier=node.alias) %}
    grant select on table {{ table }} to role READER;
    {%- endfor %}
    grant select on semantic view {{ this }} to role READER
{%- endmacro %}

{% macro databricks__grant_reader() %}
    grant select on table {{ this }} to `semantic_readers`
{%- endmacro %}
