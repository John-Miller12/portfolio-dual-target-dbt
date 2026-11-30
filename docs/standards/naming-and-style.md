# Naming and style standard

How things are named and how SQL is written, so that every model reads the same way and the same SQL runs on DuckDB, Snowflake and Databricks. N rules cover names and folders; Q rules cover how code is written.

**Status (2026-11-30):** N1–N7 and Q1–Q8 are met by the repo. Automated checks come from dbt-project-evaluator in phase 4; see [the evaluator section](#dbt-project-evaluator) for where this project differs from its defaults.

## Names and folders

| # | Rule | Enforced by |
|---|---|---|
| N1 | **Folders are flat and by layer:** `models/staging/`, `models/marts/`, `models/semantic/`, with no source subfolder (design 02, E7). Macros are grouped by concern (`macros/governance/`, `macros/semgen/`); a small cross-platform helper sits at the top of `macros/`. The name `governance` points to one folder only (02A, G9). | Review · evaluator with exceptions → CI (phase 4) |
| N2 | **One YAML file per folder and kind, named `_<folder>__<kind>.yml`:** `_staging__sources.yml`, `_staging__models.yml`, `_marts__models.yml`, `_seeds__seeds.yml` (E7). A model's tests and descriptions live in its own folder's file. | Review · evaluator (`fct_test_directories`) → CI (phase 4) |
| N3 | **Model names say their layer and grain:** `stg_<source table>` in staging (one source, so no `stg_<source>__` part); `fct_<event, plural>` (`fct_order_lines`) and `dim_<entity, plural>` (`dim_customers`) in marts; a business domain in semantic (`sales`). A helper model whose name a tool expects keeps that name (`time_spine_daily`). | Review · evaluator with exceptions → CI (phase 4) |
| N4 | **Columns are lowercase snake_case, with suffixes that say what they hold:** | Review |
| | • `<entity>_id` for an identifier from the source; `order_line_id` for a built key (E3) | |
| | • `<entity>_key` for a pseudonym (`customer_key`); never `_id`, so a hashed value is never mistaken for a raw one (02A) | |
| | • `is_<state>` for booleans; `<event>_date` for dates; `<event>_at` for timestamps | |
| | • `<what>_amount` for money on a line; `unit_<what>` for money per unit; `_rate` for a fraction from 0 to 1 | |
| | • a column keeps its name from staging to marts unless its meaning changes | |
| N5 | **Semantic names are business words:** metrics are what people ask for (`net_revenue`, `order_count`, `unit_return_rate`); dimensions keep their mart column name. Alternatives go in synonyms (M5), not in a second field. | Build (design 03, S1) · Review |
| N6 | **Tests and checks are named for what holds:** singular tests `assert_<what holds>.sql`; checks outside dbt `checks/<what>_check.py` (testing conventions). | Review |
| N7 | **Warehouse names are fixed across platforms:** schemas `raw`, `staging`, `marts`, `semantic`, `governance` on every target. Snowflake roles are `LOADER`, `TRANSFORMER`, `READER`, `PLATFORM_ADMIN`; service users are `SVC_<PURPOSE>`; Databricks groups are lowercase plurals (`transformers`) (02A section 6). | Build (`generate_schema_name`) · Review |

## SQL style

| # | Rule | Enforced by |
|---|---|---|
| Q1 | **Lowercase keywords and functions; uppercase types** in casts (`order_id::STRING`, `unit_price::DECIMAL(18, 2)`). | Review |
| Q2 | **Casts use `::`, and anything with more than one part is wrapped in parentheses first:** `(order_date::STRING \|\| ' ' \|\| order_time)::{{ type_timestamp_ntz() }}`. `::` binds more tightly than `\|\|` and arithmetic (E8). | Review |
| Q3 | **Only SQL that is native on all three platforms.** Anything that differs goes in a macro dispatched in the `retail` namespace, with an implementation per adapter that needs one (`type_timestamp_ntz`). Its `default__` may fall back to standard SQL, unless a wrong guess would be unsafe; then it raises (governance macros, X9). | Build (DuckDB) · CI (phase 4) on every target |
| Q4 | **Every staging and mart model has the same shape:** | Review |
| | • a header comment that starts with the grain ("One row per …") and names the design decisions it implements | |
| | • import CTEs first, one per `ref()` or `source()`, each `select * from …` and named after what it reads (`orders`), or `source` in staging | |
| | • then logic CTEs, then a final `select` with an explicit column list | |
| | • `select *` appears only in import CTEs | |
| Q5 | **Joins are explicit and qualified:** `inner join` or `left join`, never a bare `join` or a comma; `on` on its own indented line; when more than one CTE is in `from`, every column is prefixed with its CTE name. | Review |
| Q6 | **Layout:** 4-space indent; a blank line inside each CTE's parentheses; one column per line; always `as` for aliases. Aligning the `as` column is optional. | Review |
| Q7 | **A CASE that maps values has no ELSE,** so an unmapped value becomes NULL and fails a test (E9, T3). A comment says so where it's not obvious. | Review |
| Q8 | **Macros, and semantic models (which are Jinja, not SQL), start with a `{# … #}` block** saying what it does, what it compiles to per platform where that differs, and which design it comes from. | Review |

**Python** (`load/`, `checks/`) follows the same spirit: a module docstring with the usage line (`uv run python <path> <target>`) and the design it implements; settings from `argparse` and environment variables; a failed check exits non-zero.

## dbt-project-evaluator

Phase 4 runs [dbt-project-evaluator](https://dbt-labs.github.io/dbt-project-evaluator/1.0/) in CI. The project is on dbt-core 1.12, so it uses the **1.x line** (2.x needs dbt 2). Its rules cover N1–N3, T1 and the model and source parts of M1. The exact setup is decided in design 04; this standard fixes the policy.

- **Checks fail CI.** Severity is `error` in CI (the package defaults to `warn`), set through `DBT_PROJECT_EVALUATOR_SEVERITY`.
- **Every exception has a reason.** Exceptions go in the project's `dbt_project_evaluator_exceptions` seed, and each row's `comment` names the design decision behind it. A check is turned off only when it can't apply to this project, with the reason in `dbt_project.yml`.
- **Known differences from its defaults:**

| Evaluator check | What it expects | This project | Handling |
|---|---|---|---|
| `fct_model_directories`, `fct_source_directories` | Staging models and source YAML in `staging/<source name>/` | Flat `staging/` with one source (E7) | Exception |
| `fct_model_naming_conventions` | Every marts model starts with `fct_` or `dim_` | `time_spine_daily` is a time spine, named for the semantic layer (design 03) | Exception |
| `fct_model_naming_conventions` | A model outside the known folders is "other", prefixed `rpt_` | `semantic/sales` is named by business domain (N3) | Exception, or a `semantic` model type if 1.x supports one (design 04) |
| `fct_sources_without_freshness` | Every source has a freshness check | The data is static (design 01, D3) | Check off |

The first run in phase 4 will show any differences this table misses. Each one is fixed or added here with its reason.
