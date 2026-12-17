# Design 02A: Governance, RBAC and customer ID masking

Status: **revision 20**. G1–G11 are decided. Revision 4 added G9, where the name `governance` may live in the dbt project. Revision 5 added G10: `city` is dropped in staging. Revision 6 records the Snowflake account (2026-11-21), adds the cross-region inference setting to provisioning, and sets how people and dbt sign in (section 5). Revision 7 (2026-11-23) moves your own sign-in to the browser with MFA, so no secret is stored for your user. Because Snowflake blocks `ACCOUNTADMIN` from that sign-in, provisioning becomes a SQL script run in Snowsight instead of a dbt macro. Revision 8 (2026-11-23) records Snowflake provisioning as done, keeps the salt out of dbt's local files (section 4), lets `TRANSFORMER` create the seed tables in `raw` (section 6), and creates the function with `IF NOT EXISTS`. Revision 9 (2026-11-25) records Snowflake bootstrap as done and V5 as mostly resolved. Revision 10 has your local dlt loads sign in the same way, as `LOADER`. Revision 11 resolves V5: `SVC_MCP` was created by a bootstrap rerun (2026-11-29). Revision 12 (2026-11-29) widens control ② to the tables a semantic view uses, because Cortex Analyst needs them, and adds control ③: the MCP server exposes only the AI query tool. Revision 13 (2026-12-04) renames the reader check's example mart to `dim_date` (design 02, E11); no semantic view uses it, so the reader must still be refused. Revision 14 (2026-12-07) designs the Databricks side now that the workspace exists: V2 is resolved, you sign in through the browser, the scoped admin service principal is dropped, the reader starts with `SELECT` on the metric view only (V13), and CI is planned to sign in without a stored secret. Revision 15 (2026-12-09) revises G11 to follow security standard X6 and the new X11: your builds and loads run as the `svc_dev` service principal, whose secret you type in per session, not as your admin user. Tables are handed to the `transformers` group (V15). Revision 16 (2026-12-12) records turn 4's Databricks results: V15 resolved, V13 resolved for SQL (Genie follows in design 03 step 4e), and `svc_mcp`'s token scope, which is read-only SQL. Revision 17 (2026-12-13) records the Genie setup: V13 is fully resolved, the Genie space is shared with `semantic_readers`, `svc_mcp`'s secret holds two narrow scopes, and you are a member of `semantic_readers` so you can edit the space. Revision 18 (2026-12-15) renumbers the later phases to the order they're built: phase 4 is the side-by-side app (design 04, first planned as an MCP demo) and phase 5 is CI and parity (design 05); control ③ now describes the app, and an MCP server, if one is added, follows the same rule. Revision 19 (2026-12-17) adds the hosted app's own reader identities, `SVC_APP` and `svc_app` (design 04, A8), the one exception to security standard X11. Revision 20 (2026-12-17): the workspace only offered `svc_app`'s secret `sql:restricted-query`, not the read-only `sql:read:restricted-query`, so the app takes its SQL scope from a setting; `SELECT` through `semantic_readers` is still all it can do with data. V1, V3 and V4 are resolved, V5 is deferred, and V2 has a cost-based fallback.

This is a child of design 02. It covers who can see what on each platform, how customer IDs are hidden, and the one-time admin setup.

## 1. Goal and threat model

**Goal:** a role that reads the semantic layer (the reader: the identity the side-by-side app and the checks use) can **never see a raw customer ID**, through any path. Analysis still needs to work: counting distinct customers, and joining facts to customers.

**What we're protecting against:**
- A reader querying tables directly instead of the semantic layer.
- A reader reaching raw IDs through a view, a join, or a dimension exposed by mistake.
- Recovering raw IDs from hashed values. **This one matters here:** the IDs are `CSTMR0001` to `CSTMR1000`, so an unsalted hash can be reversed by hashing all 1,000 candidates. **The protection rests entirely on the salt staying secret.**

**Not in scope:** the data is synthetic, and gender, region and segment are low-risk attributes. Exact age (G7) and city (G10) are dropped in staging. Only the age band and region go downstream.

**Design principle:** no control depends on a paid feature tier or on a feature that may not exist on Databricks Free Edition (V1).

## 2. Two controls

```mermaid
flowchart LR
  subgraph raw["raw · real IDs"]
    R["customers.customer_id<br/>orders.customer_id<br/>CSTMR0001…"]
  end
  subgraph stg["staging"]
    S["customer_key =<br/>pseudonymize(customer_id)<br/>raw ID dropped"]
  end
  subgraph marts["marts"]
    M["customer_key only<br/>64-char hex"]
  end
  subgraph sem["semantic"]
    V["metric customer_count<br/>no customer dimension"]
  end
  R -->|"① static pseudonymization"| S --> M --> V

  RD(["READER role"]) -->|"② SELECT on<br/>semantic objects"| V
  RD -->|"② SELECT on the tables<br/>a semantic view uses"| M
  RD -.->|"no grant"| S
  RD -.->|"no grant"| R
  APP(["side-by-side app · SVC_MCP"]) -->|"③ AI query path only,<br/>no SQL box"| V
```

| # | Control | What it guarantees | Where it lives in dbt |
|---|---|---|---|
| ① | **Static pseudonymization in staging.** `customer_key` is a salted SHA-256 hash of the ID. The raw `customer_id` is not selected. | Raw IDs **don't exist** in staging, marts or the semantic layer. The marts are built from staging, so the masking persists into them by construction. | The `pseudonymize()` macro, called in `stg_customers` and `stg_orders` |
| ② | **RBAC grants.** The reader gets `SELECT` on semantic views and metric views, and on **the tables each one uses** (revision 12). | The reader can't reach `raw`, `staging`, or any mart a semantic view doesn't use. What it can reach is already pseudonymous (①). | `grant_reader()` post-hook on semantic models (view and its tables), `copy_grants` on the marts, and `bootstrap` (`USAGE` on `marts`) |
| ③ | **The app exposes only the AI query path** (Cortex Analyst on Snowflake, Genie on Databricks): a person types a question, and only the SQL those services generate is run, as the reader. There's no box for SQL. An MCP server, if one is added (design 04, appendix A), follows the same rule: the AI query tool only. | A person, or Claude through MCP, can ask questions of the semantic layer but can't query tables directly, even though `READER` could. | The app (design 04) |

**Why ② covers the tables (revision 12).** Plain SQL on a semantic view runs with the owner's rights, so `SELECT` on the view is enough. **Cortex Analyst also requires `SELECT` on the view's underlying tables** ([Snowflake best practices](https://docs.snowflake.com/en/user-guide/views-semantic/best-practices-dev)). *Found 2026-11-29:* the NL check, run as `SVC_MCP`, was refused with "tables in the semantic model do not exist or are not authorized." The grants follow the semantic view's own table list, so a mart no view uses stays closed. Someone holding `SVC_MCP`'s key could query those tables with SQL; ③ keeps Claude from doing so, and ① keeps what's there pseudonymous.

**Raw IDs therefore exist only in `raw`, which only LOADER and TRANSFORMER can read.** That's the full exposure.

**Why ① and not query-time masks on the marts:** a mask is evaluated for the **querying** role, even through a view. Masking `customer_key` for the reader would also mask it inside the reader's semantic-view queries. All customers would collapse into one masked value, and `customer_count` would always be 1.

**The semantic layer** exposes `customer_count` (`COUNT(DISTINCT customer_key)`) and customer attributes (segment, region, age band). It does **not** expose `customer_key` as a dimension (G4).

### Dropped: dynamic masking on raw (G8)

Revision 1 added a third control: masking policies on the raw ID columns as defense in depth. It's now dropped:

- **Snowflake:** masking policies need Enterprise Edition. That costs more per credit and might not stay affordable after the trial. Per V1, the design doesn't depend on it.
- **Databricks:** column masks aren't tied to a paid tier there. But masking only one platform would make the two governance setups differ for little gain, and it depends on V2.
- **What's lost:** protection only if someone grants `raw` to a reader by mistake. The phase 5 access check covers that case: it fails CI if the reader can query `raw` (section 8).
- **Reversible:** this could be added later on Databricks alone, as an `on-run-start` hook, without changing any models.

## 3. Pseudonymization (control ①)

```sql
-- stg_customers.sql (sketch)
select
    {{ pseudonymize('customer_id') }} as customer_key,
    ...
from {{ source('raw', 'customers') }}
```

The same macro runs in `stg_orders`, so the keys in the fact table and the customer dimension match, and joins work.

| Target | What `pseudonymize(col)` compiles to | Where the salt lives |
|---|---|---|
| DuckDB | `sha256('<dev salt>' \|\| ':' \|\| col)` | The `PII_SALT` environment variable, with a fixed fallback for development. Local only, synthetic data. |
| Snowflake | `governance.pseudonymize(col)` | Inside a **secure SQL UDF** created at bootstrap. Its definition is hidden from roles that don't own it. |
| Databricks | `governance.pseudonymize(col)` | Inside a **Unity Catalog SQL function** created at bootstrap. Only `transformers` get `EXECUTE` (V3). |

On every platform the function computes `sha2(salt || ':' || customer_id, 256)` and returns a 64-character hex string. With the same salt, all three platforms give identical keys.

## 4. Where the salt lives

dbt allows secret environment variables only in `profiles.yml` and `packages.yml`, **not in model SQL**. A salt passed in through a normal `env_var()` would appear in compiled SQL under `target/`, in dbt logs and in the warehouse's query history. So **the salt never appears in model SQL.** Models call a function, and the function holds the salt.

- **Setting it:** the salt is passed once, at bootstrap: `dbt --log-level-file none run-operation bootstrap --no-write-json --target <platform>_admin --args "{salt: $SALT}"`, with `SALT` read into an unexported shell variable. It appears in that one admin query in query history, which only admins can see.
- **Not in dbt's local files (revision 8).** *Checked:* by default dbt writes `--args` and the macro's SQL to `logs/dbt.log`, and the args to `target/run_results.json`, in plain text. `bootstrap()` refuses to run unless file logging is off and JSON output is disabled, and its own log lines show the salt as `<redacted>`.
- **No silent rotation.** The function is created with `IF NOT EXISTS`, so rerunning bootstrap with a mistyped salt can't change every customer key. Rotating the salt means dropping the function on purpose, then rebuilding.
- **Databricks (V3, resolved):** the salt is written into the function's definition. Databricks has a password-vault feature ("secret scopes") that SQL can read, which would keep the salt out of the function body, but it's an extra mechanism with uncertain Free Edition support. Not used. Limiting `EXECUTE` on the function to `transformers` keeps its body away from readers.
- **Rotating it:** replace the function and rebuild. Every key changes together, and nothing stores keys between builds, so nothing breaks.

## 5. Admin model: a scoped platform-admin role (G6)

**Principle:** whoever does admin work, in Snowsight or through dbt, should spend as little time as possible in high-trust roles. `ACCOUNTADMIN` is used **once**, for one script, and a scoped role does everything after that.

### Snowflake: three levels of trust

```mermaid
flowchart TD
  AA["ACCOUNTADMIN<br/>Snowsight worksheet<br/>one-time"] -->|"provision_platform_admin.sql"| PA
  PA["PLATFORM_ADMIN<br/>target: snowflake_admin<br/>daily admin role in Snowsight"] -->|"bootstrap()"| OBJ["database · schemas · roles<br/>service users · grants<br/>pseudonymize()"]
  PA -.->|"owns, grants"| L["LOADER · dlt"]
  PA -.->|"owns, grants"| T["TRANSFORMER · dbt<br/>target: snowflake (you)<br/>CI target in phase 5"]
  PA -.->|"owns, grants"| RD["READER · app"]
  SYS["SYSADMIN"] -->|"inherits"| PA
```

**`admin/snowflake/provision_platform_admin.sql`**, run once as `ACCOUNTADMIN` in a Snowsight worksheet. It does only what genuinely needs `ACCOUNTADMIN`:

| Step | Why it needs ACCOUNTADMIN |
|---|---|
| `CREATE ROLE PLATFORM_ADMIN`, granted to `SYSADMIN` (the standard hierarchy) and to your user | A starting point for the role tree |
| Grant `PLATFORM_ADMIN` these account privileges: `CREATE DATABASE`, `CREATE ROLE`, `CREATE USER` | Only an account-level role can grant account-level privileges |
| Create the warehouse (X-Small, `AUTO_SUSPEND = 60`) and a **resource monitor** that caps monthly credits, then hand the warehouse's ownership to `PLATFORM_ADMIN` | Only `ACCOUNTADMIN` can create resource monitors and attach them to a warehouse. Doing it here means `PLATFORM_ADMIN` never needs `CREATE WAREHOUSE`. |
| `ALTER ACCOUNT SET CORTEX_ENABLED_CROSS_REGION = 'AWS_US'` | The account is in AWS `ca-central-1`, where Cortex Analyst isn't hosted natively ([docs](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst)). Cross-region inference lets it run there. Data stays stored in Canada; only each request's payload is processed in a US region, briefly. Account parameters are `ACCOUNTADMIN`-only, and `PLATFORM_ADMIN` deliberately can't set them. |

**Why a script, not a dbt macro.** dbt signs you in through the browser (below), and Snowflake blocks `ACCOUNTADMIN` as the primary role of that sign-in. Unblocking it takes an account-wide setting or a Support request, which would widen the high-trust surface to save one paste. You read the script before running it, which replaces the macro's dry run. Every statement is idempotent (`IF NOT EXISTS`, or a re-applied grant or setting), so a rerun is safe.

**The resource monitor caps warehouse compute only.** Cortex Analyst and other serverless features bill separately and aren't stopped by it. They're watched through the trial's credit balance.

**What `PLATFORM_ADMIN` deliberately does not get:** `MANAGE GRANTS` (which would allow granting anything on any object), integrations, shares, account parameters, billing and usage views, network policies, or any `APPLY ... POLICY` privilege. It can grant privileges on objects it **owns**, which is everything `bootstrap()` creates, and that's all it needs.

**`bootstrap()`**, run as `PLATFORM_ADMIN` through the `snowflake_admin` target. It's idempotent, so safe to rerun:

- **Objects:** the database, and the schemas `raw`, `staging`, `marts`, `semantic` and `governance`.
- **Roles:** `LOADER`, `TRANSFORMER` and `READER`, each granted to `PLATFORM_ADMIN` so the hierarchy stays intact.
- **Users:** `SVC_PIPELINE` and `SVC_MCP`, created as `TYPE = SERVICE` with RSA public keys.
- **The pseudonymize function:** `governance.pseudonymize()` as a secure UDF, with `USAGE` granted to `TRANSFORMER`.
- **Service users** are created only when their public key is passed, so bootstrap can run before every key exists.

**Snowflake provisioning: done 2026-11-23.** The script ran without errors. `SNOWFLAKE$LOCAL_APPLICATION` exists, and `PLATFORM_ADMIN`'s grants hold no `MANAGE GRANTS`.

**Snowflake bootstrap: done 2026-11-25,** without service users. Every statement ran as `PLATFORM_ADMIN`, including future grants and granting the roles it created. The service users are added by a rerun with their public keys (step 3d for `SVC_MCP`, phase 5 for `SVC_PIPELINE`).
- **Grants and future grants:** as in section 6.

**How people and dbt sign in (Snowflake):**
- **You, in Snowsight:** password plus MFA, enrolled in Snowsight. `ACCOUNTADMIN` work happens only here.
- **You, through dbt and dlt** (`snowflake_admin` as `PLATFORM_ADMIN`, `snowflake` as `TRANSFORMER`, and `load/pipeline.py snowflake` as `LOADER`, using the same environment variables): browser sign-in through Snowflake's built-in OAuth for local applications (`authenticator: oauth_authorization_code`, the `SNOWFLAKE$LOCAL_APPLICATION` integration). dbt opens Snowflake's sign-in page, where your password and MFA apply, and the connector caches the tokens in the macOS keychain. No key, password or client secret is stored for your user. ([docs](https://docs.snowflake.com/en/user-guide/oauth-local-applications))
- **Not used:** `externalbrowser` needs single sign-on through an identity provider (SAML), which this account doesn't have. `username_password_mfa` would put your password in an environment variable.
- **Blocked by Snowflake:** `ACCOUNTADMIN`, `SECURITYADMIN` and `ORGADMIN` can't be the primary role of an OAuth sign-in. We keep that default.
- **Service users** (`SVC_PIPELINE`, `SVC_MCP`): key pairs only. They run without a person present, so they can't use a browser, and `TYPE = SERVICE` can't use a password.

**After provisioning,** your day-to-day role in Snowsight is `PLATFORM_ADMIN`. You only switch to `ACCOUNTADMIN` to rerun provisioning or for billing.

**Confirmed:** `PLATFORM_ADMIN` holds every privilege dbt and bootstrap need, but **CI doesn't run as it.** CI runs as `TRANSFORMER` and `LOADER`, which have narrower runtime privileges. That way a leaked CI key can't create users or roles.

### Databricks: no role switching

Databricks has no equivalent of Snowflake's `USE ROLE`. Privileges belong to the identity: a user, a group, or a **service principal** (Databricks' word for a non-human account, like a Snowflake service user). On Free Edition you are automatically a full workspace admin, and that can't be scaled down.

**Revision 15: the identity is the scope.** Revision 14 had you build and load as yourself, through the browser, which meant every build ran with full admin rights. That broke security standard X6 (no build runs as an admin role), and X6 wins: a preference for not handling secrets doesn't outrank least privilege. So your builds and loads run as **`svc_dev`**, a service principal in `transformers` and `loaders`. Its OAuth secret is typed in per session, which keeps a person in the loop (X11) as the browser sign-in did.

**Your admin user does only what needs an admin:** the UI setup, and `bootstrap()`, once and after review. That's the Databricks counterpart of Snowflake's provisioning script run as `ACCOUNTADMIN`. A scoped `platform_admins` principal for bootstrap (revisions 1–13) stays dropped: bootstrap is rare and reviewed, and that principal would be a fourth secret.

```mermaid
flowchart TD
  YOU["You · workspace admin<br/>browser sign-in (MFA)"] -->|"UI, once"| SETUP["groups · service principals<br/>warehouse permissions"]
  YOU -->|"bootstrap() · target databricks_admin"| OBJ["schemas · grants to groups<br/>governance.pseudonymize()"]
  SVCDEV["svc_dev · run by you<br/>OAuth secret typed in per session"] -->|"member of"| TL["transformers · loaders"]
  SVCPIPE["svc_pipeline · CI, phase 5<br/>GitHub OIDC, no stored secret"] -->|"member of"| TL
  TL -->|"dlt load · dbt build · target databricks"| DATA["raw → staging → marts → semantic<br/>owned by transformers"]
  SVCMCP["svc_mcp<br/>OAuth secret typed in per session"] -->|"member of"| SR["semantic_readers"]
  SR -->|"SELECT on metric views"| SEM["semantic.sales"]
  SR -.->|"no grant"| MR["raw · staging · marts"]
```

| Identity | Signs in with | Used for | dbt target |
|---|---|---|---|
| You (workspace admin) | Browser: dbt-databricks `auth_type: oauth` with no client secret. Tokens are cached locally. | UI setup once, then `bootstrap()` | `databricks_admin` |
| `svc_dev`, in `transformers` and `loaders` | OAuth client ID and secret (machine-to-machine), the secret typed in per session | Loads and builds you run | `databricks` |
| `svc_mcp`, in `semantic_readers` | OAuth client ID and secret, the secret typed in per session. **The secret's scope is `sql:read:restricted-query`** (revision 16): its token can only run read-only SQL, a limit on top of the grants. dbt-databricks always requests `all-apis` for a client secret and can't ask for less, so the reader check runs as a script that requests this scope; it becomes a check in `checks/` in phase 5 (T9). Revision 17: the secret now holds two scopes, `sql:read:restricted-query` and `genie` (`genie:read` can't start a conversation), and each connection requests only the one it needs. | The reader check, the NL check through Genie, the side-by-side app (phase 4) | `databricks_reader` (unused while the secret's scope excludes `all-apis`) |
| `svc_app`, in `semantic_readers` | OAuth client ID and secret, held in the hosted app's secrets on Streamlit Community Cloud, scoped to `genie` and `sql:restricted-query` (revision 19; the X11 exception; revision 20: the read-only SQL scope wasn't offered, and the grants limit it to `SELECT`) | The hosted side-by-side app only | none |
| `svc_pipeline`, in `transformers` and `loaders` | Phase 5: GitHub Actions' OIDC token, exchanged through federation (dbt-databricks `auth_type: env-oidc`), so CI stores no secret | CI loads and builds | design 05 |

**`svc_dev` and `svc_pipeline` are kept apart.** CI keeps no secret at all, the audit log shows whether a person or CI ran something, and either one can be revoked alone.

**Tables belong to `transformers` (V15).** Databricks makes the creator the owner, and only an owner can replace a table, so `svc_pipeline` couldn't rebuild what `svc_dev` built. A post-hook on staging, marts and semantic hands each object to the `transformers` group, so any member can rebuild it. dlt's raw tables are handed to `loaders` the same way, in `load/pipeline.py`.

**The personal access token in the `databricks` target is removed.** A token in an environment variable is a long-lived secret with no person present (X11).

## 6. Runtime roles and grants

### Snowflake

| Role | Used by | Privileges (granted by `PLATFORM_ADMIN`) |
|---|---|---|
| `LOADER` | dlt | `USAGE` on the warehouse and database. `USAGE` and `CREATE TABLE` on `raw`. Owns the raw tables. |
| `TRANSFORMER` | dbt (CI, target `snowflake`) | `SELECT` on `raw`, plus future grants. `CREATE TABLE` on `raw` for the dbt seeds (`products`, `categories`), which it then owns (revision 8). `USAGE` and `CREATE TABLE` / `VIEW` / `SEMANTIC VIEW` on `staging`, `marts` and `semantic`. `USAGE` on `governance.pseudonymize()`. |
| `READER` | The app, and the reader and NL checks | `USAGE` on the warehouse, the database, `semantic` and `marts`. **`SELECT` on semantic views and on the tables each one uses**, granted per view by the `grant_reader()` post-hook (revision 12). |

| User | Auth | Default role | Also granted |
|---|---|---|---|
| `SVC_PIPELINE` | Key pair | `TRANSFORMER` | `LOADER` |
| `SVC_MCP` | Key pair | `READER` | none |
| `SVC_APP` | Key pair, held in the hosted app's secrets (revision 19; X11 exception) | `READER` | none |

### Databricks (Free Edition)

Groups and service principals are created in the UI (they can't be created in SQL). Every grant below is made by `bootstrap()`, to groups, never to individual identities. `CAN USE` on the SQL warehouse is set in the UI for all three groups. Revision 14 adds `CREATE VOLUME` on `raw` for `loaders`, because dlt stages its files in a volume there, and `CREATE TABLE` on `raw` for `transformers`, for the seeds (as on Snowflake).

| Group | Members | Privileges (workspace catalog) |
|---|---|---|
| `loaders` | `svc_dev`; `svc_pipeline` (phase 5) | `USE CATALOG`. `USE SCHEMA`, `CREATE TABLE` and `CREATE VOLUME` on `raw`. |
| `transformers` | `svc_dev`; `svc_pipeline` (phase 5) | `USE CATALOG`. `USE SCHEMA`, `SELECT` and `CREATE TABLE` on `raw`. All privileges on `staging`, `marts` and `semantic`, and ownership of what's built there (V15). `USE SCHEMA` on `governance`, and `EXECUTE` on `governance.pseudonymize`. |
| `semantic_readers` | `svc_mcp`; `svc_app` (revision 19); you (revision 17) | `USE CATALOG`. `USE SCHEMA` on `semantic`. **`SELECT` on metric views only**, granted by the `grant_reader()` post-hook.  The Genie space is shared with this group (**Can run**); a space has its own sharing list, separate from data grants. **You are a member** because Genie requires whoever edits a space to be able to read its sources: workspace admin and schema ownership don't grant `SELECT` on an object someone else owns. Membership gives you the metric view only, not `transformers`' build privileges (X6). |

**Why the reader starts narrower than on Snowflake (V13).** On Snowflake, control ② was widened to the tables a semantic view uses, because Cortex Analyst refused without them (revision 12). Databricks views, metric views included, run with their owner's rights, so `SELECT` on the metric view should be enough for SQL and for Genie. The design starts narrow and widens only if the reader or NL check is refused, the same way Snowflake's widening was found.

### Schemas (both platforms)

`raw`, `staging`, `marts`, `semantic` and `governance`.

## 7. Setup and run order

```mermaid
sequenceDiagram
  autonumber
  actor A as You
  participant W as Warehouse
  participant L as dlt (LOADER)
  participant D as dbt (TRANSFORMER)
  participant M as App (READER)

  Note over A,W: One-time
  A->>W: Sign up (Snowflake Standard trial · Databricks Free Edition)
  A->>W: provision_platform_admin.sql as ACCOUNTADMIN in Snowsight (Databricks: UI setup)
  A->>W: bootstrap(salt) as PLATFORM_ADMIN / platform_admins
  Note right of W: schemas, runtime roles,<br/>service users, grants,<br/>pseudonymize()

  Note over L,M: Every CI run
  L->>W: load raw (truncate + insert)
  D->>W: dbt seed, dbt build: staging → marts → semantic
  D->>W: post-hook: grant_reader() on each semantic model
  M->>W: query semantic views / metric views only
```

**Admin checklist** (it goes into a README when the accounts exist):

1. **Snowflake:** start the trial at the start of phase 3, since the 30-day clock starts at signup. **Standard Edition is enough** (V1). Generate RSA key pairs for `SVC_PIPELINE` and `SVC_MCP`.
2. **Databricks:** sign up for Free Edition (done 2026-12-07). In the workspace settings, create the groups `loaders`, `transformers` and `semantic_readers`, and the service principals `svc_dev` (in `transformers` and `loaders`) and `svc_mcp` (in `semantic_readers`), each with an OAuth secret kept in the password manager. Give all three groups `CAN USE` on the SQL warehouse. No personal access token (revisions 14–15).
3. **Salt:** generate it once (`openssl rand -hex 32`) and store it in your password manager.
4. **Provision, then bootstrap,** once per platform.
5. **CI secrets:** the `SVC_PIPELINE` key on Snowflake. Databricks CI needs none: it signs in with GitHub's OIDC token (revision 14). The reader credentials the app uses stay local.

## 8. Verification

| Check | How | When |
|---|---|---|
| No raw IDs after staging | A dbt singular test fails if any `customer_key` in staging or marts matches `CSTMR%`, or isn't 64 hex characters | Phase 2, on DuckDB |
| Joins survive hashing | `relationships` from `fct_order_lines.customer_key` to `dim_customers` | Phase 2 |
| No hash collisions | `COUNT(DISTINCT customer_key)` in marts = `COUNT(DISTINCT customer_id)` in raw = 1,000 | Phase 2 |
| **Reader reaches only what it should** | A Python check connects as `READER` / `semantic_readers`. `SELECT` on `raw`, `staging`, and marts no semantic view uses (such as `dim_date`) must fail, and a semantic query must succeed (revision 12). This replaces the dropped raw masks as the guard against a mistaken grant. | Phase 5, CI |
| PLATFORM_ADMIN is scoped | `SHOW GRANTS TO ROLE PLATFORM_ADMIN` contains no `MANAGE GRANTS` and no `ACCOUNTADMIN` | Phase 3, once |

## 9. Decisions

| # | Decision | Outcome |
|---|---|---|
| G1 | Primary control | **Static pseudonymization in staging** |
| G2 | What a masked value looks like | **The pseudonym**, never `***`. With the dynamic masks dropped (G8), this means `customer_key` is the only form of a customer ID anywhere past `raw`. |
| G3 | Salt location | **Inside a warehouse function**, created at bootstrap. DuckDB uses an environment variable. |
| G4 | Semantic exposure | **`customer_count` only.** No customer key dimension. |
| G5 | How raw masks are applied | ~~An `on-run-start` hook~~. **Superseded by G8**, because there are no raw masks to apply. |
| G6 | Admin role | **Scoped `PLATFORM_ADMIN`**, provisioned once by `ACCOUNTADMIN` through a script run in Snowsight (section 5; a dbt macro until revision 7) |
| G7 | Exact age | **Dropped in staging.** Only `age_band` goes downstream. |
| **G8** | **Dynamic masking on raw** | **Dropped on both platforms.** Raw is protected by grants, and the phase 5 access check enforces that. This supersedes G5. |
| **G9** | **Where the name `governance` lives in the dbt project** | **Either `macros/governance/` or `models/governance/`, never both.** It's the macros folder today. If governance-owned models are ever needed, the governance folder moves or is renamed so the name still points to one place in the project. The warehouse schema `governance`, which holds the pseudonymize function, deliberately shares the name with whichever folder it is. |
| **G10** | **City** | **Dropped in staging.** It's too precise, and next to gender, age band and segment it can narrow a group to a handful of people (the smallest of the 10 cities has 9 customers). `region` (5 values) is the only location attribute downstream. |
| **G11** | **Databricks admin and sign-in** (revision 14, revised in 15) | **Your admin user, through the browser, does the UI setup and `bootstrap()` only. Your builds and loads run as `svc_dev`** (`transformers`, `loaders`), its OAuth secret typed in per session, so no build runs with admin rights (X6) and a person is present (X11). `svc_mcp` reads; `svc_pipeline` runs CI in phase 5 with GitHub OIDC and no stored secret. Objects are owned by `transformers` (V15). No scoped admin principal and no personal access token. |

## 10. To verify when the accounts exist

| # | What, in plain terms | Fallback |
|---|---|---|
| ~~V1~~ | ~~Trial accepts Enterprise~~ | **Resolved:** no design dependency on Enterprise |
| ~~V2~~ *(resolved 2026-12-07: groups, service principals and their OAuth secrets can all be created on Free Edition; the paid-workspace fallback isn't needed)* | Does Databricks Free Edition let us create (a) groups and (b) service principals? | Grants to identities directly, or a paid workspace |
| ~~V13~~ *(resolved 2026-12-12 for SQL and 2026-12-13 for Genie: as `svc_mcp`, all three NL check questions pass through Genie)* | Is `SELECT` on a metric view enough for `semantic_readers`? A `MEASURE()` query returned net revenue by region matching DuckDB to the cent, while `raw`, `staging` and `marts` were refused; Genie answers from the metric view alone. | Widen `databricks__grant_reader()` to the tables, as on Snowflake |
| ~~V15~~ *(resolved 2026-12-12: the load handed raw to `loaders`, the first build handed every model and seed to `transformers`, and a second build by `svc_dev` replaced objects owned by its group)* | A member of `transformers` can hand what it built to the group, after which another member can replace it | You transfer ownership by hand when CI takes over in phase 5 |
| ~~V3~~ | ~~`secret()` inside a function~~ | **Resolved:** the salt goes in the function body, with `EXECUTE` limited to `transformers` |
| ~~V4~~ | ~~Masks through semantic views~~ | **Resolved, it doesn't matter:** everything the semantic layer touches is already pseudonymous (control ①) |
| ~~V5~~ *(resolved 2026-11-29: future grants, role grants and `CREATE USER ... TYPE = SERVICE` all work as `PLATFORM_ADMIN`)* | Snowflake: can `PLATFORM_ADMIN` do everything `bootstrap()` needs without `MANAGE GRANTS`? This includes future grants in schemas it owns, granting roles it created, and `CREATE USER ... TYPE = SERVICE`. | Add the specific missing privilege to `provision_platform_admin.sql`, never `MANAGE GRANTS` as a blanket fix |
