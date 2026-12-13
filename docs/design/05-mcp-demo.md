# Design 05: MCP demo

Status: **revision 1, proposed (2026-12-13).** Nothing is built. M1–M4 are for review; V1–V5 are checked in turn 1.

**Goal:** Claude answers business questions about the retail data through each platform's managed MCP server: Cortex on Snowflake, Genie on Databricks. Claude sees only the semantic layer, through the AI query tool (02A control ③), never raw SQL access. Screenshots and recordings from this phase feed the README (roadmap phase 6).

**Deadline:** the Snowflake trial ends around 2026-12-21. The Snowflake half comes first, and its screenshots are taken before that date, whether or not the account is kept afterwards.

## 1. What the managed servers offer

*Read in the docs on 2026-12-13.*

| | Snowflake | Databricks |
|---|---|---|
| Server | An `MCP SERVER` object in a schema, created in SQL: `CREATE MCP SERVER … FROM SPECIFICATION $$ tools: … $$` | Built in. **Genie Agent** (one space): `https://<host>/api/2.0/mcp/genie/<space_id>`, public preview, enabled by an admin under Previews. **Genie One** (all spaces you can see): `system.ai.genie_one_mcp`, generally available. |
| Tool over our semantic layer | `CORTEX_ANALYST_MESSAGE` over the semantic view **returns the SQL only; it doesn't run it.** `CORTEX_AGENT_RUN` exposes a Cortex Agent, which runs Cortex Analyst's SQL and returns the answer; Snowflake recommends this for business questions. | Genie writes the SQL and runs it; the tool returns the answer and the rows. No general SQL tool on the same server. |
| Caller privileges | `USAGE` on the server, and access to each tool's object (`SELECT` on the semantic view; for an agent, `USAGE` on the agent and the `SNOWFLAKE.CORTEX_AGENT_USER` database role). | The Genie space's sharing list and its data (`SELECT` on the metric view, already granted to `semantic_readers`). |
| How Claude signs in | Snowflake OAuth through a security integration. Claude Desktop and claude.ai use a **public client with PKCE**: a person signs in. Personal access tokens also work, but a service user needs a network policy for them. | OAuth U2M (a person signs in), OAuth M2M (a service principal), or a personal access token. Scope `genie` for a Genie Agent. |

## 2. Proposed design

```mermaid
flowchart LR
  subgraph claude["Claude (Desktop or claude.ai)"]
    C1["Snowflake connector"]
    C2["Databricks connector"]
  end
  P(["You, signed in as the demo reader<br/>(OAuth, MFA)"]) --> claude
  C1 -->|"OAuth · role READER"| S["MCP SERVER RETAIL.SEMANTIC.SALES_MCP<br/>one tool: CORTEX_AGENT_RUN"]
  S --> A["Cortex Agent<br/>tool: Cortex Analyst over semantic.sales"]
  A --> SV[("semantic.sales<br/>semantic view")]
  C2 -->|"OAuth U2M · scope genie"| G["Genie Agent MCP<br/>space over semantic.sales"]
  G --> MV[("semantic.sales<br/>metric view")]
  S -.->|"no SQL tool"| X["raw · staging · marts"]
  G -.->|"no SQL tool"| X
```

| # | Decision | Proposal | Why |
|---|---|---|---|
| M1 | **Snowflake tool** | **A Cortex Agent** (`CORTEX_AGENT_RUN`), whose only tool is Cortex Analyst over `semantic.sales`, with execution on `RETAIL_WH`. Not the bare `CORTEX_ANALYST_MESSAGE` tool. | The bare tool hands Claude SQL it can't run without a SQL tool, which control ③ forbids. The agent runs only Analyst-generated SQL against the semantic view, so control ③ holds and Claude gets answers. |
| M2 | **Databricks tool** | **The Genie Agent MCP for our one space**, if the preview can be enabled on Free Edition (V3). Fallback: Genie One. | Genie Agent reaches exactly one space, matching the single semantic view on Snowflake. Genie One reaches every space the person can see, and needs grants on `system.ai`. |
| M3 | **Who Claude signs in as** | **A dedicated person-type demo reader on each platform:** a Snowflake user `MCP_READER` (password and MFA, default role `READER`, nothing else granted), and a Databricks user in `semantic_readers`. You sign in as them in Claude's connectors. | Not your admin user, which would give Claude admin reach (X6). Not `SVC_MCP` or `svc_mcp`: Claude's connectors sign in a person, and a token stored in a client config is a credential that works with no one present (X11). A person-type reader keeps a person in the loop, and the same pattern later gives interviewers access (roadmap phase 6). |
| M4 | **Where it's set up** | **Snowflake:** a Snowsight script run as `ACCOUNTADMIN` for the OAuth security integration (`OAUTH_CLIENT_TYPE = 'PUBLIC'`, `ALLOWED_ROLES_LIST = ('READER')`, secondary roles off), since integrations are account-level and `PLATFORM_ADMIN` deliberately can't create them; then `PLATFORM_ADMIN` creates the agent, the MCP server and the demo user, and grants `READER` `USAGE` on both. **Databricks:** the UI (enable the preview, invite the demo user into `semantic_readers`). | Follows 02A's split: account-level objects in a reviewed `ACCOUNTADMIN` script, everything else with the scoped admin. |

**The `semantic_readers` grants and Snowflake's `READER` grants don't change.** Both already cover what the demo reads (02A control ②).

## 3. Turns

1. **Check what the accounts allow (V1–V5).** A short look in each UI before any code.
2. **Snowflake, before 2026-12-21:**
   - the `ACCOUNTADMIN` script for the OAuth integration;
   - `PLATFORM_ADMIN` SQL for the agent, the MCP server, `MCP_READER`, and grants;
   - connect Claude, ask the three NL check questions, and take screenshots.
3. **Databricks:** enable the Genie Agent MCP, invite the demo reader, connect Claude, the same three questions, screenshots.
4. **Close out:** record as built, and add a "talk to the data" section to the roadmap's showcase plan.

## 4. To verify

| # | What | Fallback |
|---|---|---|
| V1 | The Snowflake trial (Standard Edition, `ca-central-1`, cross-region inference) allows `CREATE MCP SERVER` and Cortex Agents | Screenshots of Cortex Analyst in Snowsight and the NL check output only |
| V2 | A Cortex Agent can use Cortex Analyst over a semantic view with execution, and Claude Desktop's OAuth sign-in works with `ALLOWED_ROLES_LIST = ('READER')` | The bare Analyst tool, showing SQL only |
| V3 | Free Edition lets an admin enable the Managed MCP Servers preview | Genie One, with `EXECUTE` on `system.ai.genie_one_mcp` for `semantic_readers` |
| V4 | Free Edition lets you invite a second user (for example, an email alias of yours) into `semantic_readers` | Sign in as yourself for the demo only, noting that Claude then has admin reach; no interviewer access on Databricks |
| V5 | What a demo costs: Cortex Agent and Analyst calls on Snowflake, Genie on Databricks | Fewer questions; recordings instead of live demos |

## 5. Later: a hosted side-by-side demo (stretch goal)

A small public page: a short summary of the dataset, one question box, and Genie's and Cortex's answers side by side. It's recorded on the roadmap, not designed here. It needs Snowflake kept beyond the trial. It also conflicts with security standard X11: a public page answers with no person from this project present, so its credentials would work unattended. Designing it means amending X11 for that case, with tight limits (read-only scopes, the reader identities only, rate limits and spending caps).
