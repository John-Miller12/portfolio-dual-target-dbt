# Security standard

Rules for credentials, the salt, roles, and the path an AI takes to the data. The reasoning and the full setup are in [02A](../design/02a-governance-rbac.md); this standard is the short list every change must keep true. The repo is public, so anything committed is published.

**Status (2026-11-30):** X1–X10 are met on DuckDB and Snowflake. Databricks follows in phase 3, turn 4. X1 gains secret scanning in phase 4. `.gitignore` blocks private key files (`*.p8`, `*.pem`) as a second line of defence for X3.

## Rules

| # | Rule | Enforced by |
|---|---|---|
| X1 | **No credential is ever in a repo file.** `profiles.yml` reads every credential with `env_var()`, and Python with `os.environ`. A secret's variable name starts with `DBT_ENV_SECRET_`, so dbt scrubs it from logs; dbt allows those only in `profiles.yml` and `packages.yml`. Non-secret settings (account, user, hosts, key paths) live in the repo-root `.env`, which is gitignored; `.env.example` is the committed template. A secret is never written to `.env`: it would sit in plain text next to the code. | Review → secret scanning (phase 4) |
| X2 | **People sign in through the browser; no secret is stored for a person.** On Snowflake that's OAuth for local applications (password + MFA), for dbt and for dlt (02A section 5, revisions 7 and 10). | Review |
| X3 | **Service identities use encrypted key pairs, kept outside the repo.** Private keys live in `~/.snowflake/` (folder mode 700) and are encrypted with a passphrase kept in the password manager; the passphrase reaches dbt only as `DBT_ENV_SECRET_…`. Keys and passphrases are never pasted into a chat, an issue or a commit. `.gitignore` also ignores `*.p8` and `*.pem`, so a key copied into the repo by mistake isn't committed. | Review · `.gitignore` |
| X4 | **The salt is never in model SQL, compiled SQL, dbt's local files or the repo.** It's generated once, kept in the password manager, and passed only to `bootstrap()`, which refuses to run unless file logging and JSON output are off. Models call `governance.pseudonymize()`, which holds it. The function is created `IF NOT EXISTS`; rotating the salt is a deliberate drop and rebuild (02A section 4). DuckDB's fallback salt is not secret and is for local synthetic data only. | Build (`bootstrap()` guards) · Review |
| X5 | **Raw person identifiers never leave staging.** Every person identifier goes through `pseudonymize()` in staging and the raw column isn't selected. A column that could narrow a group to a few people is generalized or dropped there (exact age becomes `age_band`, city is dropped; 02A G7, G10). | Build (T5) · Review |
| X6 | **Least privilege, one job per identity.** `ACCOUNTADMIN` is used once, for the provisioning script in Snowsight. `PLATFORM_ADMIN` does setup and never holds `MANAGE GRANTS`. Builds run as `TRANSFORMER`, loads as `LOADER`, the AI layer as `READER`. Every dbt target names its role, and no build runs as an admin role (02A sections 5–6). | Review · manual check of `PLATFORM_ADMIN` grants (02A section 8) |
| X7 | **The reader gets the semantic layer and nothing else it doesn't need:** `SELECT` on semantic views and on the tables each one uses, granted by `grant_reader()`; no grant on `raw` or `staging`. A change to what the reader can reach is a 02A revision (control ②). | T9 (manual → CI, phase 4) |
| X8 | **The AI reaches data only through the platform's AI query tool.** The MCP server exposes Cortex Analyst or Genie, with no general SQL tool, and the semantic layer has no customer key dimension (02A control ③, G4). The MCP credentials stay on your machine, not in CI. | Review (phase 5) |
| X9 | **Governance macros fail closed.** A governance macro with no implementation for a target raises at compile time instead of passing raw data through or skipping a grant (`pseudonymize`, `grant_reader`, `bootstrap`). | Build (compile error) |
| X10 | **Changes to a live account are made by a person.** Provisioning, bootstrap and anything that signs in through the browser are run by you, after review. An automated agent may prepare and check them offline, but doesn't run them. | Review |

## What CI will check (phase 4 input)

- Secret scanning (X1), at no cost: GitHub's secret scanning with push protection, which is free on public repositories and blocks a push that contains a known credential format, plus gitleaks in CI for anything GitHub's patterns miss. Design 04 confirms the setup.
- The reader check (T9) on Snowflake and Databricks, which fails if `READER` can query `raw`, `staging`, or a mart no semantic view uses (X7).
- `dbt build` on every target, which runs T5 (X5) and compiles every governance macro (X9).
- CI signs in with `SVC_PIPELINE`'s key pair, stored as a CI secret (02A section 7); it never uses a person's sign-in.
