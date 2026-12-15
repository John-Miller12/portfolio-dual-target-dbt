# Testing standard

Which tests every layer needs, from the load through the AI answers. Tests are part of the governance design: T5 and T9 prove the privacy controls in [02A](../design/02a-governance-rbac.md) hold, and T10 and T11 prove that the semantic layer gives the same, correct answers everywhere.

**Status (2026-11-30):** T1–T8 are met and run in `dbt build` or the load. T9 and T10 have been run by hand on Snowflake. T11 is planned for phase 5.

## Rules

| # | Rule | Where | Enforced by |
|---|---|---|---|
| T1 | **Every model and seed has a tested key:** `unique` and `not_null` on its primary key. A key built from several columns gets a single-column surrogate first (design 02, E3). | Staging, marts, seeds | Build · Review that it exists → CI (phase 5) |
| T2 | **Every foreign key has a `relationships` test**, in the layer where the join happens: staging to staging, a fact to its dimensions and to the time spine. | Staging, marts, seeds | Build · Review → CI (phase 5) |
| T3 | **A column with a closed set of values has `accepted_values`** (gender, region, segment, age band, return reason and category). A CASE that maps values has no ELSE, so an unmapped value becomes NULL and fails a test instead of hiding in "Other" (design 02, E9). | Staging, marts | Build · Review |
| T4 | **Marts reconcile to raw:** row counts and the sums of every money and quantity column, plus the identities between them (gross − discount = net). A new mart with money or quantities is added to `assert_marts_reconcile`. | Marts | Build |
| T5 | **Pseudonymization is tested in every model that carries a person key:** 64 hex characters, never a raw ID, and no collisions. A new model with `customer_key` is added to `assert_customer_keys_pseudonymized` (02A, control ①). | Staging, marts | Build · Review that new models are added |
| T6 | **Business rules that span columns are singular tests** (for example, return fields are all set or all NULL). Every new singular test is **shown to fail once** before merge, by running it against deliberately broken data. | Any | Build · Review |
| T7 | **Loads are checked against their source:** a frozen schema contract, row counts, and exact sums of the financial columns (design 01, D6). | Load | Build (the load exits non-zero) |
| T8 | **The semantic definition is checked before anything renders:** unique snake_case names, supported aggregations, documented columns, and the semantic model's `ref()`s match its tables (design 03, S1–S3). | Semantic | Build (compile error) |
| T9 | **The reader reaches only what it should:** as `READER`, a semantic query succeeds; `raw`, `staging`, and any mart no semantic view uses are refused (02A section 8, revision 12). | Each warehouse | Manual (2026-11-29, Snowflake) → CI (phase 5) |
| T10 | **The AI layer answers correctly:** each golden question, asked in English through the platform's AI layer as the reader identity, returns the same rows as the direct semantic query (`checks/nl_check.py`). | Each warehouse | Manual (Snowflake) → CI (phase 5) |
| T11 | **Platforms agree:** every golden question gives the same answer on DuckDB, Snowflake and Databricks, compared with a committed answer set (design 03, S5; design 05). | All targets | CI (phase 5) |

## Conventions

- **Severity is `error`.** No `warn` tests: a test either guards something or is deleted.
- **Singular tests** live in `dbt_scope/tests/`, are named `assert_<what holds>.sql`, and start with a comment saying what they protect and which design or standard rule they come from.
- **Checks outside dbt** (T9–T11) live in `checks/`, run per platform (`uv run python checks/<check>.py <platform>`), and exit non-zero on failure.
- **Generic tests on columns** go in the model's YAML, next to its description (M2).

## Deliberately not required

- **Unit tests for every model.** The models are simple selects; T4 and T6 catch logic errors on real data. Add dbt unit tests when a model has branching logic that real data doesn't exercise.
- **Freshness tests.** The data is static (design 01, D3).
- **`not_null` on every column.** Only on keys, foreign keys and columns a business rule needs. Nullable columns say when they're NULL (M3).

## What CI will check (phase 5 input)

- `dbt build` on every target, which runs T1–T8.
- The reader check (T9) and the NL check (T10) on Snowflake and Databricks, as each platform's reader identity.
- Parity (T11) against the committed golden answers.
- dbt-project-evaluator's `fct_missing_primary_key_tests` for T1 (see [naming and style](naming-and-style.md#dbt-project-evaluator)).
- A manifest check that every column declared as a foreign entity has a `relationships` test (T2). Plain `_id` columns aren't enough to go on: `order_id` on the fact has no table to join to.
- The manifest check also confirms that every model with a `customer_key` column is covered by `assert_customer_keys_pseudonymized` (T5).
