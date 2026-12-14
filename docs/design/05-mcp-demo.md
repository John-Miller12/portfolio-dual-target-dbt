# Design 05: Ask both platforms (side-by-side app)

Status: **revision 2, proposed (2026-12-14).** Nothing is built. A1–A8 are for review.

Revision 2 rewrites the design around your goal. **One question, asked once, is answered by both platforms' AI layers, side by side, with a verdict on whether the answers match.** Revision 1 had Claude call each platform's managed MCP server. That's now an optional learning step (appendix A), because MCP is for an AI client choosing tools, and this app has no AI client in the middle. The file name is kept so links don't break.

**Goal:** a person types a business question. Cortex Analyst (Snowflake) and Genie (Databricks) each show:
- how they understood it;
- the SQL they wrote;
- the answer.

The app then says whether the two answers are the same. It runs on localhost first. Public hosting on Streamlit Community Cloud is a stretch goal (A8).

**Snowflake deadline:** the app needs a live Snowflake account. The trial ends around 2026-12-21. You plan to keep the account (pay as you go); if that slips, record the app before then.

## 1. How it works

```mermaid
flowchart LR
  U(["Person"]) --> APP["Streamlit app<br/>streamlit_app.py"]
  APP -->|"question"| P["platforms/<br/>shared with the NL check"]
  P -->|"Cortex Analyst REST API<br/>as SVC_MCP, key pair"| CA["Cortex Analyst<br/>over semantic.sales"]
  CA -->|"interpretation + SQL"| P
  P -->|"run the SQL as READER"| SV[("Snowflake<br/>semantic.sales")]
  P -->|"Genie Conversation API<br/>as svc_mcp, scope genie"| GN["Genie space<br/>over semantic.sales"]
  GN -->|"description + SQL"| P
  P -->|"run the SQL, read-only scope"| MV[("Databricks<br/>semantic.sales")]
  P -->|"two result sets"| V{"verdict<br/>normalize() and compare"}
  V --> APP
```

Everything the app calls is already proven by the NL check (design 03, step 4e): the same APIs, the same identities and the same comparison. The app adds a screen, not new access.

**What each platform returns, and what the app shows:**

| | Cortex Analyst | Genie |
|---|---|---|
| How it understood the question | Its restatement ("This is our interpretation of your question: …") | The description attached to its query |
| The SQL | A `sql` block | The query attachment |
| The answer | Rows, from running the SQL as `READER` | Rows, from running the SQL with the read-only scope |
| No answer | Text asking for clarification, often with suggested questions | Text asking for clarification |

## 2. The screen

```
┌──────────────────────────────────────────────────────────────┐
│ Retail sales · <n> customers · <n> orders · <first>–<last>   │
│ Ask about revenue, margin, discounts and returns, by region, │
│ customer segment, age band, product category or time.        │
│ Try: [Net revenue by region] [Return rate by category] [...] │
├──────────────────────────────────────────────────────────────┤
│ [ Ask a question                                         ] ⏎ │
├──────────────────────────────┬───────────────────────────────┤
│ Snowflake · Cortex Analyst   │ Databricks · Genie            │
│ "Net revenue for each        │ "Sum of net revenue grouped   │
│  customer region"            │  by region"                   │
│ ▸ SQL                        │ ▸ SQL                         │
│ region        net_revenue    │ region        net_revenue     │
│ Aegean         138,815.29    │ Aegean         138,815.29     │
│ …              [bar chart]   │ …              [bar chart]    │
│ 4.2 s                        │ 11.8 s                        │
├──────────────────────────────┴───────────────────────────────┤
│ ✓ Same answer: 5 rows match                                  │
└──────────────────────────────────────────────────────────────┘
```

## 3. Decisions

| # | Decision | Proposal | Why |
|---|---|---|---|
| A1 | **How the app reaches each platform** | **Direct APIs:** Cortex Analyst's REST API on Snowflake, Genie's Conversation API on Databricks. No MCP server. | A person asks once and each platform answers; there's no AI client choosing tools, so MCP would only add a layer. Both APIs already work in the NL check. |
| A2 | **Framework** | **Streamlit**: one app file, built-in chat input, columns, tables, SQL blocks and charts. | No frontend to build. It's Python and runs with `uv`, the same as the rest of the repo, and Streamlit Community Cloud can host it (A8). |
| A3 | **Shared code** | **Move the platform clients out of `checks/nl_check.py` into a `platforms/` package** at the repo root: one module per platform (ask, run), plus the comparison (`normalize`). The NL check and the app both import it. The app is `streamlit_app.py` at the repo root, Community Cloud's default file name. | One implementation of "ask a platform", so the app and the NL check can't drift. A check that passes means the app's path works. |
| A4 | **What each side shows** | The interpretation, the SQL (collapsed), the result as a table, a bar chart when the result is one category column plus one number, and the time taken. If there's no SQL, the clarification text instead. | That's the "how each interprets and responds" you asked for. Nothing shows raw JSON. |
| A5 | **The verdict** | **Same answer**, **Different answer**, or **Only one answered**, using the NL check's `normalize()`: values only, numbers rounded to four places, column names and order ignored. A difference shows both result sets. | It makes the equivalence the point of the screen instead of leaving it to the reader. |
| A6 | **The header** | A short summary from one query to the semantic layer when the app starts, cached: customers, orders, and the date range. Plus the NL check's golden questions as buttons. | The numbers can't go stale, and the buttons give a first-time visitor something to try. |
| A7 | **Identities, running locally** | **`SVC_MCP` on Snowflake and `svc_mcp` on Databricks**, the reader identities. Their passphrase and secret are typed in before starting the app, as for the NL check. Both platforms are asked at once, so the slower one sets the wait. | Read-only reach to the semantic layer only (02A controls ② and ③). A person starts the app, so a person is present (X11). |
| A8 | **Public hosting (stretch)** | **Streamlit Community Cloud**, deployed from this public repo, with credentials in the app's secrets settings. It gets **its own identities**, a Snowflake service user and a Databricks service principal, in the reader role and group only. Access, rate and cost limits are decided in that turn (V3, V4). **This needs an X11 amendment:** a hosted app answers with no one from the project present. | Separate identities can be revoked without touching local runs, and the audit log tells them apart. The X11 change is made deliberately, with limits, not by default. |

## 4. Turns

1. **Shared code.** Move the platform clients into `platforms/`, and have the NL check import them, with no change in behaviour. Add `streamlit` to the dependencies. You rerun the NL check on both platforms to confirm.
2. **The app, on localhost.** The layout above, both platforms asked at once, and the verdict. You run it and try the golden questions plus a few of your own.
3. **Show it.** Screenshots and a short recording for the README (roadmap phase 6).
4. **Stretch: hosting.** The X11 amendment, the hosted identities, and access and spending limits, then deploy to Community Cloud.
5. **Optional: MCP** (appendix A).

## 5. To verify

| # | What | When | Fallback |
|---|---|---|---|
| V1 | Cortex Analyst's reply includes a usable restatement of the question, and Genie's query attachment includes a description | Turn 2 | Show the SQL alone as "how it understood" |
| V2 | Asking both at once from Streamlit works: both clients run in threads within Streamlit's session model | Turn 2 | Ask one after the other |
| V3 | Community Cloud can limit an app to invited viewers, or the app can require sign-in (`st.login`), and it installs from `pyproject.toml`/`uv.lock` | Turn 4 | A `requirements.txt` for the app; a simple access code |
| V4 | What a question costs: Cortex Analyst plus warehouse time on Snowflake (Cortex isn't capped by the resource monitor), Genie within Free Edition's quotas | Turn 2 (measure), turn 4 (limits) | Rate limits per session and per day |

## Appendix A: MCP, as a learning step

Optional, after the app. It shows how an AI client like Claude reaches the same analysis through each platform's managed MCP server. This is revision 1's design, checked against the accounts on 2026-12-13.

| | Snowflake | Databricks |
|---|---|---|
| Server | An `MCP SERVER` object. The bare `CORTEX_ANALYST_MESSAGE` tool returns SQL without running it, so a **Cortex Agent** (`CORTEX_AGENT_RUN`) with Cortex Analyst as its only tool is exposed instead; no SQL tool (02A control ③). *The trial supports both (checked 2026-12-13).* | **Genie One** (`system.ai.genie_one_mcp`), generally available, not a preview. *Checked 2026-12-13.* |
| Who Claude signs in as | A person-type demo reader with only `READER`, through an OAuth security integration (public client with PKCE), created by a reviewed `ACCOUNTADMIN` script | A person-type demo user in `semantic_readers` (inviting one is possible; checked 2026-12-13) |

A second option, inside the app: a "via MCP" switch that calls each platform's MCP server instead of its API. That would show that an MCP tool call wraps the same agent call in a standard protocol.
