# Metadata standard

What every model, column and semantic field must say about itself, and where that text ends up. Descriptions reach dbt docs, the warehouse (as comments), and the AI query layers (Cortex Analyst, Genie), which read them to answer questions. So they are part of the product, not decoration.

**Status (2026-11-30):** M1–M7 are met by the repo.

## Rules

| # | Rule | Enforced by |
|---|---|---|
| M1 | **Every model, seed, source and source table has a description.** A model or seed description starts with its grain: "One row per …". | Review → CI (phase 4) |
| M2 | **Every column of every model and seed is listed in YAML with a description.** A brief description is fine for a column whose name says it all (`product_name: Product name.`). Source columns are exempt: `load/tables.yml` is the contract for `raw`. | Review → CI (phase 4) |
| M3 | **A description says what the name doesn't.** Include it whenever it applies: the formula of a derived column (`gross_amount - discount_amount`), when it's NULL ("NULL unless is_returned"), units or range ("0 to 0.4"), rounding, what a key joins to, and "before/after returns" for money. Don't restate the name. | Review |
| M4 | **Descriptions are written to the warehouse.** `persist_docs` (relation and columns) is on for staging, marts and seeds in `dbt_project.yml` (design 02, E10). The semantic folder renders its own comments. | Review → CI (phase 4) |
| M5 | **Semantic fields are fully described.** Every entity, dimension and metric column is documented on its model; every metric has a description; synonyms live in `config.meta.synonyms` and never overlap between two fields or match another field's name (design 03, H12). | Build (column check, design 03 S3) · Review → CI (phase 4) for descriptions and synonyms |
| M6 | **A semantic model's fact carries business context** in `semantic_model.config.meta`: `description` (what the data answers, in business terms) and, when questions are ambiguous, `ai_instructions` (routing rules such as "return rate means unit_return_rate"). | Review |
| M7 | **Metadata is public.** It is published to the warehouse, the AI layer and dbt docs, so it holds no credentials, no data about a real person, and nothing about an employer. | Review |

## Deliberately not required

- **Owners, groups and tags on models.** It's a one-person project; add them if a team joins.
- **`docs` blocks.** Descriptions are short enough to live inline.
- **Column descriptions on sources** (M2): dlt's contract already types and checks them at load.
- **Personal-data tags on columns.** Nothing would read them: privacy comes from hashing in staging and from READER seeing only the semantic layer (02A), not from masking rules, and `customer_key` is the only pseudonymous column. The risk a tag would cover, a new model with `customer_key` that skips the pseudonymization test, is a CI check in T5 instead. Add tags if a masking policy or another consumer needs them.

## What CI will check (phase 4 input)

dbt-project-evaluator (1.x, see [naming and style](naming-and-style.md#dbt-project-evaluator)) checks that models and sources have descriptions (M1). It doesn't check columns, so a small script over dbt's `manifest.json`, run in CI on every target, fails when:
- a seed has no description (M1);
- a model or seed column in the warehouse has no YAML description (M2);
- `persist_docs` is off for staging, marts or seeds (M4);
- a metric has no description, or two semantic fields share a synonym (M5).

How the two are wired into CI is decided in design 04.
