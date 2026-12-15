# Standards

Rules that every change to this repo follows. They differ from the design docs in [`docs/design/`](../design/): a design doc records the decisions for one phase, while a standard is a rule that holds across phases. A standard usually comes from a design decision, and says where it came from.

| File | Covers | Rule IDs |
|---|---|---|
| [metadata.md](metadata.md) | Descriptions, comments in the warehouse, semantic-layer metadata | M1–M7 |
| [testing.md](testing.md) | Required tests per layer, governance tests, AI answer and parity checks | T1–T11 |
| [naming-and-style.md](naming-and-style.md) | Names, folders, SQL style, dbt-project-evaluator policy | N1–N7, Q1–Q8 |
| [security.md](security.md) | Credentials, the salt, roles, the AI access path, a person in the loop | X1–X11 |

## Where the standards apply

```mermaid
flowchart LR
  csv[(CSV)] --> load["dlt load<br/>T7"]
  load --> raw[("raw<br/>sources: M1")]
  seeds["dbt seeds<br/>M1 M2 M4 · T1 T2"] --> raw
  raw --> stg["staging<br/>M1–M4 · T1–T3 T5"]
  stg --> marts["marts<br/>M1–M4 · T1–T6"]
  marts --> sem["semantic<br/>M5 M6 · T8"]
  sem --> ai["AI query layer · app<br/>T9 T10"]
  marts -.-> par{{"parity across<br/>platforms · T11"}}
  sem -.-> par
```

## How a rule is enforced

Each rule names one of these, and the stage it moves to when that's planned.

| Label | Meaning |
|---|---|
| **Build** | `dbt build` (or the load) fails when the rule is broken. Already in place. |
| **Review** | Checked by reading the change. Not automated yet. |
| **CI (phase 5)** | Planned: checked automatically on every pull request, in phase 5 (design 05), by dbt-project-evaluator or a small manifest script. |

A rule enforced by **Review** today should name how it becomes automatic, or say why it stays manual.

## Changing a standard

The same as a design doc: change it in a commit of its own, with the reason in the commit message, and update the code to match in the same branch. A change that weakens a rule says what risk it accepts.

## Scope

- Applies to `dbt_scope/`, `load/` and `checks/`, on every target.
- New development (a new model, macro, check or platform) starts with a design in `docs/design/` and follows these standards. Fixes and small changes follow the standards and don't need a design first.
