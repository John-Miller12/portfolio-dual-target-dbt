# Roadmap

What's done and what's left, across phases, numbered in the order they're built. Each phase's decisions live in its design doc in [`design/`](design/); the rules that hold across phases are in [`standards/`](standards/README.md).

**Updated 2026-12-15.**

```mermaid
flowchart LR
  p1["1 · Load<br/>dlt → raw"] --> p2["2 · dbt models<br/>staging · marts"]
  p2 --> p3["3 · Semantic layer<br/>Snowflake · Databricks"]
  p3 --> p4["4 · Side-by-side app<br/>Cortex · Genie"]
  p4 --> p5["5 · CI and parity"]
  p5 --> p6["6 · Showcase<br/>README · trial paths"]
  classDef done fill:#d7f0dd,stroke:#2e7d32
  classDef now fill:#fff4d6,stroke:#b7791f
  class p1,p2,p3 done
  class p4 now
```

## 1–2. Load and dbt models (done)

[Design 01](design/01-data-loading.md), [design 02](design/02-dbt-models.md), [02A](design/02a-governance-rbac.md).

## 3. Semantic layer (done 2026-12-13)

[Design 03](design/03-semantic-layer.md), section D9.

- [x] Turns 1–3: the definition, the renderer, and Snowflake (semantic view, Cortex Analyst, NL check).
- [x] Turn 4, steps 4a–4d: Databricks bootstrap, load, build, the metric view, and the reader check.
- [x] **4e:** the NL check through Genie's Conversation API; all three questions pass.
- [x] **Turn 5:** design 03 closed out as built; 02A records `semantic_readers` membership for editing the Genie space.
- [ ] Small fix, carried into phase 5: DuckDB builds only work from `dbt_scope/` (seed paths), while `dbt_project.yml` says to run from the repo root.

## 4. Ask both platforms (side-by-side app)

[Design 04](design/04-side-by-side-app.md) (revision 4) and [04a](design/04a-app-screen.md) (the screen). Needs live Snowflake: the trial ends around 2026-12-21, and the plan is to keep the account.

- [x] Shared `platforms/` package, used by the NL check and the app; the semantic view's name is a setting.
- [x] A Streamlit app on localhost: one question, Cortex Analyst and Genie side by side (interpretation, SQL, answer), a verdict on whether they match, and a dbt exposure for the app.
- [ ] Screenshots and a recording for the README.
- [ ] Stretch: host it on Streamlit Community Cloud, with its own reader identities, access and spending limits, and an amendment to security standard X11.
- [ ] Optional: the same analysis through each platform's managed MCP server, to show how an AI client reaches it (design 04, appendix A).

## 5. CI and parity

Design 05, not written yet. Inputs gathered so far:

- **Per-PR builds:** `generate_schema_name_for_env`-style prefixes for CI, Slim CI (`state:modified+` with `--defer` to the production manifest), and `dbt clone` for unchanged upstream. Sources keep `raw`; seeds are prefixed like other nodes.
- **Identities:** `svc_pipeline` with a key pair on Snowflake, and GitHub OIDC (no stored secret) on Databricks. Ownership handover from `svc_dev` builds (02A V15).
- **Checks:** dbt-project-evaluator 1.x at error severity, with the exceptions in the [naming standard](standards/naming-and-style.md#dbt-project-evaluator); a manifest script for M2, M4, M5, T2 and T5; secret scanning (GitHub push protection and gitleaks).
- **Governance checks in `checks/`:** the reader check (T9) on both platforms, and the NL check (T10).
- **Parity (T11):** golden questions as dbt saved queries, a committed answer set, and a `semantic_query()` macro (design 03, S5). Possibly Snowflake verified queries from the same questions (V9).
- **The app (design 04, section 5):** unit tests, Streamlit's `AppTest` and `ruff` on every pull request with no credentials; the NL check on demand and when the semantic definition, `platforms/` or the questions change, never scheduled; Community Cloud deploys from `main`, no deploy branch.
- **Proportionate:** static data and little future development, so no nightly jobs, and the simplest option that works.

## 6. Showcase

- **README** for a skimming reader: what it shows, the architecture diagram, and screenshots and recordings (Cortex Analyst, Genie, the reader being refused, CI runs).
- **Ways to try it:**
  - anyone: clone the repo and run the DuckDB build, with no accounts (a one-command quickstart);
  - by invitation: the side-by-side app, hosted (phase 4 stretch), or time-boxed access to the Genie space through `semantic_readers`;
  - everyone else: the recordings.
- Before promoting it: confirm the dataset's licence allows redistributing the CSVs.
