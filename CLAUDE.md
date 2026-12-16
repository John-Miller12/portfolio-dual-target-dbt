# CLAUDE.md

**One dbt source, two warehouses.** dlt loads a public Kaggle retail dataset (hyerdrac/retail-data) into `raw`. One dbt project builds the same staging, marts and semantic layer on Snowflake and Databricks, with DuckDB for local development. The project also has parity checks, and a side-by-side app that asks Snowflake's and Databricks' AI query tools the same question and compares the answers.

This is a public portfolio repo. Everything in it is published.

## Layout

| Path | What it holds |
|---|---|
| `load/` | dlt pipeline and its table contract (design 01) |
| `dbt_scope/` | the dbt project; it has its own [CLAUDE.md](dbt_scope/CLAUDE.md) |
| `app/` | the side-by-side app (`streamlit_app.py`, design 04 and 04a) and its own `requirements.txt` for Streamlit Community Cloud; the user runs it, since it signs in to both warehouses |
| `platforms/` | each platform's AI query layer as the reader (ask, run, compare), shared by the app and the NL check (design 04, A3) |
| `checks/` | checks outside dbt, such as the NL check (testing standard T9–T11) |
| `admin/` | one-time scripts run by a person in a warehouse UI (02A section 5) |
| `docs/design/` | one design doc per phase, with numbered decisions |
| `docs/standards/` | rules that hold across phases: metadata (M), testing (T), naming and style (N, Q), security (X) |

## Running things

You may run **DuckDB only**:

```bash
uv run python load/pipeline.py duckdb                          # from the repo root
cd dbt_scope && DBT_DUCKDB_PATH=../.local/dev.duckdb uv run dbt build --target duckdb
```

Warehouse settings (account, user, hosts, key path) are in the repo-root `.env`, which is gitignored and holds no secrets; `.env.example` is its committed template. Commands that need them use `uv run --env-file .env …`. Don't read `.env` into the conversation, and never add a secret to it.

**Never run anything against Snowflake or Databricks:** no dbt command with a warehouse target (`compile` included, since it connects), no warehouse load, no check against a warehouse. The user runs these, because they need a browser sign-in with MFA or a key passphrase at the keyboard. Give the exact commands, then wait for the results.

## How we work

- **Small turns.** A few files per turn. Stop for review before the next step.
- **New development starts with a design.** A new model, macro, check, platform or phase gets a design in `docs/design/` first, with a mermaid diagram, approved before any code. Fixes, tweaks and small changes don't need a design; they follow the standards.
- **Design docs are revised, not rewritten.** Bump the revision in the status line, say what changed and why, and keep decision IDs stable (E11, 02A G4). Commit each doc's revision on its own.
- **Standards are rules.** Follow `docs/standards/`, and cite rule IDs in reviews. A change to a standard goes in its own commit, with the reason.
- **Branches:** one per phase, off an up-to-date `main`; never stack branches. Commit and push only when asked.
- **Check before claiming.** Before saying the repo meets something, read the code, or run it on DuckDB.

## Working notes

Things learned in this repo that save time:

- **Keep it proportionate.** Static data, a portfolio project, little future development: prefer the simplest option that works. No scheduled jobs or extra deploy branches unless asked.
- **Numbers mean build order.** Phases and design docs are numbered in the order they're built; renumber rather than build out of order.
- **The shell is macOS bash 3.2.** Don't nest a heredoc inside `$(...)`. For anything longer than a line of Python, write a script to the session scratchpad and run that.
- **Check `.env` without reading it:** a script that reports each variable's format (set, UUID, quotes), never its value.
- **Check warehouse Jinja offline:** render the macro with plain `jinja2` and stub `target`, `log`, `run_query` and `exceptions`. `dbt compile` with a warehouse target connects, so it's off limits.
- **Confirm adapter behaviour in the installed source** (`.venv/lib/python3.11/site-packages/`) before relying on docs: dbt-databricks, dlt and the Databricks SDK have each differed from what the docs implied.
- **Compare warehouse results with DuckDB.** When the user pastes warehouse output, check the same figures against `.local/dev.duckdb` (read-only).
- **Unity Catalog group changes take a few minutes** to reach a service principal; retry before debugging grants.

## Security

The full rules are in [security.md](docs/standards/security.md). In short:

- **No credential in any file.** Profiles read credentials with `env_var()`. A secret's variable name starts with `DBT_ENV_SECRET_`.
- **Never ask for secrets.** Don't ask the user to paste, and never print, a private key, passphrase, token or the salt.
- **The salt reaches only `bootstrap()`,** which runs with `--log-level-file none` and `--no-write-json`. It never appears in model SQL.
- **Raw customer IDs never leave staging** (`pseudonymize()`).
- **Public data only.** Nothing about a real person, and nothing about an employer.
