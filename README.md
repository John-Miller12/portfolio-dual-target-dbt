# One dbt source, two warehouses

**One dbt project builds the same models and semantic layer on Snowflake and Databricks, and a small app checks whether each platform's AI analyst gives the same answer to the same question.**

Ask *"What was net revenue by customer region?"* once: Snowflake's **Cortex Analyst** and Databricks' **Genie** both answer from business definitions written once in dbt, and the app shows whether they agree, and where they don't, why.

**[Try the live app →](https://john-m-portfolio-dual-target-dbt.streamlit.app/)**

![Match: Cortex Analyst and Genie both return net revenue for the same five customer regions, with matching bar charts](docs/images/match.png)

## What this shows

- **One codebase, two platforms.** The same dbt models build on Snowflake and Databricks, with DuckDB for local development. Platform differences live in a handful of dispatched macros, not in the models.
- **A semantic layer generated from one definition.** Metrics, dimensions and synonyms are defined once in dbt's semantic model YAML and rendered by macros into a Snowflake **semantic view** and a Databricks **metric view**.
- **AI parity, measured.** A Streamlit app, *Same Question… Same Answer?*, asks both AI analysts the same question at once and returns a **Match / Mismatch** verdict, with each query broken into clauses so differences are visible, such as one platform silently filtering out empty groups.
- **Governance designed in.** Customer IDs are pseudonymised with a salted hash in staging, and the salt lives in a warehouse function, never in model SQL. AI tools reach only the semantic layer, through read-only reader identities (on Snowflake, also the tables it's built on, which Cortex Analyst requires). Every credential that can change an account needs a person present (browser sign-in with MFA, or a secret typed in per session).
- **Tested.** 55 dbt tests on every build, including an exact reconciliation of the marts back to the raw data, and a natural-language check that each AI layer answers a set of golden questions correctly. On both warehouses, the reader identity was checked to be refused everywhere outside the semantic layer; automating that is part of CI (phase 5).
- **Decisions on the record.** Every phase starts with a design doc with numbered decisions and diagrams, and cross-phase standards cover metadata, testing, naming and security.

## How it fits together

```mermaid
flowchart LR
  csv[("Kaggle CSVs")] -->|dlt| raw[("raw")]
  raw -->|dbt| stg["staging<br/>casts · pseudonymised IDs"]
  stg --> marts["marts<br/>order-line fact · dimensions"]
  marts --> def["semantic definition<br/>15 metrics · 10 dimensions"]
  def -->|Snowflake| sv["semantic view"] --> ca["Cortex Analyst"]
  def -->|Databricks| mv["metric view"] --> gn["Genie"]
  ca --> app{{"Same Question… Same Answer?<br/>Match / Mismatch"}}
  gn --> app
```

The same pipeline runs on all three targets; the semantic layer is built on the two warehouses.

## The side-by-side app

Type a question, or pick a suggested one, and the page builds downward as the work progresses: both platforms sign in, ask their AI and run its SQL at the same time, each step shown live. When both are done, it shows:

- a bold **Match** or **Mismatch**, with one line saying why;
- for each platform: how it understood the question, a chart, the result table, the query's clauses (grouped by, measures, filters, sort, limit) with anything only one side added highlighted, and the SQL;
- the rows that differ, when they do.

![Mismatch: asked an open question about gender segments, Cortex Analyst returns 11 columns and Genie 16, and Genie also leaves out customers whose gender isn't recorded](docs/images/mismatch.png)

*An open question shows where they diverge: asked how the data segments by gender, Cortex Analyst returned 11 columns, Genie 16, and Genie quietly left out customers whose gender isn't recorded. The live progress for both platforms is above the verdict.*

It runs [live on Streamlit Community Cloud](https://john-m-portfolio-dual-target-dbt.streamlit.app/), or locally, under its own read-only identities. Design: [04](docs/design/04-side-by-side-app.md), [04a](docs/design/04a-app-screen.md).

## Try it locally (no accounts needed)

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11 or 3.12. This loads the data into DuckDB and builds and tests every model:

```bash
git clone https://github.com/John-Miller12/portfolio-dual-target-dbt.git
cd portfolio-dual-target-dbt
uv sync
uv run python load/pipeline.py duckdb      # load the CSVs, checked against row counts and sums
cd dbt_scope
uv run dbt deps
DBT_DUCKDB_PATH=../.local/dev.duckdb uv run dbt build --target duckdb   # 9 models, 2 seeds, 55 tests
```

The semantic layer and the app need Snowflake and Databricks accounts; the setup is in [02A](docs/design/02a-governance-rbac.md) (identities and grants) and [03](docs/design/03-semantic-layer.md) (the semantic layer).

## The data

A public retail dataset from Kaggle ([hyerdrac/retail-data](https://www.kaggle.com/datasets/hyerdrac/retail-data)): 1,000 customers, 10,000 orders and 30,271 order lines from January 2021 to June 2026, across 100 products in 10 categories, with returns and their reasons. The marts form a star around one fact at order-line grain. Customer IDs are replaced by salted pseudonyms in staging, exact age becomes an age band, and city is dropped.

## Repository tour

| Path | What it holds |
|---|---|
| [`load/`](load/) | dlt pipeline and the table contract for `raw` |
| [`dbt_scope/`](dbt_scope/) | the dbt project: staging, marts, the semantic definition and the macros that render it per platform |
| [`app/`](app/) | the side-by-side Streamlit app |
| [`platforms/`](platforms/) | each platform's AI query layer as the reader: ask, run, compare (shared by the app and the checks) |
| [`checks/`](checks/) | checks outside dbt, such as the natural-language check against golden questions |
| [`admin/`](admin/) | one-time account setup run by a person |
| [`docs/design/`](docs/design/) | one design doc per phase, with numbered decisions |
| [`docs/standards/`](docs/standards/README.md) | rules that hold across phases: metadata, testing, naming and style, security |
| [`docs/roadmap.md`](docs/roadmap.md) | what's done and what's next |

## Status

Phases 1–4 are done: loading, dbt models, the semantic layer on both platforms, and the side-by-side app. Next is **phase 5, CI and parity**: per-pull-request builds, automated governance and metadata checks, and a cross-platform parity suite on golden questions. See the [roadmap](docs/roadmap.md).

## Built with

dbt (Snowflake, Databricks and DuckDB adapters) · dlt · Snowflake Cortex Analyst · Databricks Genie · Streamlit · sqlglot · uv
