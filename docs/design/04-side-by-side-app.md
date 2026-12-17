# Design 04: Ask both platforms (side-by-side app)

Status: **revision 8 (2026-12-17).** Revision 8 settles section 6: the hosted app gets its own identities, `SVC_APP` and `svc_app`. **Revision 7 (2026-12-16). A1–A3 and A7–A9 are approved. Turns 1 and 2 are done.** Revision 7 moves the app into `app/` with its own dependency list (A3), and settles hosting as public with no limits under an amended X11 (A8). Revision 4 makes this phase 4 and this design 04, since it's built before CI (now phase 5, design 05); renames the file from `05-mcp-demo.md`; corrects A3's reasoning and lets the clients take the semantic view's name; adds A9 (a dbt exposure) and section 5 (what CI does with the app). Revision 3 moves the screen (section 2, A4–A6, V1–V2) to its own child doc, [04a](04a-app-screen.md), which you may also change directly in the Streamlit code.

Revision 2 rewrites the design around your goal. **One question, asked once, is answered by both platforms' AI layers, side by side, with a verdict on whether the answers match.** Revision 1 had Claude call each platform's managed MCP server. That's now an optional learning step (appendix A), because MCP is for an AI client choosing tools, and this app has no AI client in the middle.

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

In [design 04a](04a-app-screen.md): the layout, what each side shows (A4), the verdict (A5), and the header (A6).

## 3. Decisions

| # | Decision | Proposal | Why |
|---|---|---|---|
| A1 | **How the app reaches each platform** | **Direct APIs:** Cortex Analyst's REST API on Snowflake, Genie's Conversation API on Databricks. No MCP server. | A person asks once and each platform answers; there's no AI client choosing tools, so MCP would only add a layer. Both APIs already work in the NL check. |
| A2 | **Framework** | **Streamlit**: one app file, built-in chat input, columns, tables, SQL blocks and charts. | No frontend to build. It's Python and runs with `uv`, the same as the rest of the repo, and Streamlit Community Cloud can host it (A8). |
| A3 | **Shared code** | **Move the platform clients out of `checks/nl_check.py` into a `platforms/` package** at the repo root: one module per platform (ask, run), plus the comparison (`normalize`). The NL check and the app both import it. **Each client takes the semantic view's name as a setting**, defaulting to production, so CI can point it at a pull request's schema. *Revision 7:* the app is `app/streamlit_app.py`, with `app/requirements.txt` listing only its own imports, pinned to `uv.lock`. Community Cloud reads the dependency file next to the entry point before the repo root's, and the root's `uv.lock` would install all of dbt and dlt; it also always runs from the repo root, so the app puts the root on `sys.path` to import `platforms/`. | *Reasoning corrected in revision 4.* Sharing the code is what stops the app and the NL check drifting apart, and the app could get that by importing from `checks/nl_check.py`. The move is about which way the dependency points: the app is the product and the NL check tests it, so the check should import the product's code, not the reverse. It's a small refactor. |
| A4–A6 | *Moved to [04a](04a-app-screen.md) in revision 3* | | |
| A7 | **Identities, running locally** | **`SVC_MCP` on Snowflake and `svc_mcp` on Databricks**, the reader identities. Their passphrase and secret are typed in before starting the app, as for the NL check. Both platforms are asked at once, so the slower one sets the wait. | Read-only reach to the semantic layer only (02A controls ② and ③). A person starts the app, so a person is present (X11). |
| A8 | **Public hosting** *(revised in revision 7)* | **Streamlit Community Cloud, public: anyone with the URL can use it, with no rate or spending limits** (your decision, 2026-12-16; little traffic is expected). Security standard X11 is amended for exactly this case. Credentials live in the app's secrets settings, never in the repo; root-level secrets become environment variables, so `platforms/` reads them unchanged. With no key file on Cloud, the Snowflake key is given as PEM text (`SNOWFLAKE_MCP_PRIVATE_KEY`). **Its own reader identities, `SVC_APP` (Snowflake) and `svc_app` (Databricks)** (section 6, decided in revision 8); `SNOWFLAKE_READER_USER` and the client ID point the app at them. If use becomes a problem: unpublish, and rotate the secrets if they may have leaked. | The X11 change is made deliberately and in writing. Reader identities only, so even unattended, the app can read the semantic layer and nothing else. |
| A9 | **The app in dbt's lineage** | **A dbt exposure** (`type: application`) on `semantic.sales`, in `models/semantic/_semantic__exposures.yml`, with the hosted URL once there is one. | The app shows in dbt docs as a consumer of the semantic layer, `dbt build -s +exposure:side_by_side_app` builds everything it depends on, and dbt-project-evaluator's exposure rules cover it. |

## 4. Turns

1. ✅ **Shared code (done 2026-12-16).** Move the platform clients into `platforms/`, with the semantic view's name as a setting, and have the NL check import them, with no change in behaviour. Add `streamlit` to the dependencies. You rerun the NL check on both platforms to confirm.
   - *As built:* `ask()` returns an `Answer` (the SQL, the interpretation, any other text), so the app gets the interpretation without another change. The NL check keeps its command through one `sys.path` line. Both platforms pass all three questions.
2. ✅ **The app, on localhost (done 2026-12-16)** ([04a](04a-app-screen.md)): the screen, both platforms asked at once, the verdict, and the exposure (A9).
   - *As built:* `streamlit_app.py`, titled *Same Question… Same Answer?*; `platforms/` gained column names (`query()`), clause parsing with `sqlglot` and the verdict. Tested headless with fake clients, then run live on both platforms. The exposure `side_by_side_app` is enabled only where `semantic.sales` is built. You run it, try the golden questions plus a few of your own, and change the Streamlit code directly where you want.
3. **Show it.** Screenshots and a short recording for the README (roadmap phase 6).
4. **Stretch: hosting.** The X11 amendment, the hosted identities, and access and spending limits, then deploy to Community Cloud.
5. **Optional: MCP** (appendix A).

## 5. What CI does with the app (input to design 05)

Decided with you on 2026-12-15, kept proportionate to a portfolio project on static data:

- **Every pull request, no credentials:** unit tests for `platforms/` (the comparison, the expected SQL, and reading each API's reply from saved samples), Streamlit's headless `AppTest` with fake clients, and `ruff`. Free, and nothing touches a warehouse.
- **The NL check is not scheduled.** It runs on demand, and when the semantic definition, `platforms/` or the questions change. On Snowflake it can target a pull request's semantic view (A3); the Genie space is bound to production, so on Databricks it runs after merge.
- **Deploying:** Community Cloud deploys from `main`. A merge that renames a metric can briefly break the app until the production dbt build finishes; with static data and rare changes, that's accepted rather than adding a deploy branch.
- **Secrets:** the hosted app's credentials live in Community Cloud's settings, never in GitHub. `.gitignore` already blocks `.streamlit/secrets.toml`.

## 6. Hosting identities: separate, or shared with local runs?

**Decided 2026-12-17: separate.** `SVC_APP`, a Snowflake service user with `READER` only and a key pair; `svc_app`, a Databricks service principal in `semantic_readers` only, with a secret scoped to `genie` and `sql:read:restricted-query`. The comparison below is kept for the record.

Not a security necessity, but it changes what a leak or a revocation touches. Both options have the same privileges.

| | Separate identities (a Snowflake user and a Databricks service principal for the app) | Reuse `SVC_MCP` and `svc_mcp` |
|---|---|---|
| A leaked Cloud secret | Rotate the app's credentials; your NL check and local app are unaffected | Rotate the credentials your NL check and local app use too |
| Telling hosted use from yours | Yes, by user in query history and audit logs | No |
| X11's "a person is present" | Still true for `SVC_MCP` and `svc_mcp`; only the app's identities are the exception | No longer true for them once hosted |
| Setup | One Snowflake user with a key pair, one Databricks service principal with a secret, both in the reader role and group | None |

**Unpublishing the app stops the app, not the credential.** Anyone holding a leaked secret could still use it directly, with the reader's reach and at your cost, until it's rotated.

## 7. To verify

| # | What | When | Fallback |
|---|---|---|---|
| V1–V2 | *Moved to [04a](04a-app-screen.md)* | | |
| V3 | Community Cloud can limit an app to invited viewers, or the app can require sign-in (`st.login`), and it installs from `pyproject.toml`/`uv.lock` | Turn 4 | A `requirements.txt` for the app; a simple access code |
| V4 | What a question costs: Cortex Analyst plus warehouse time on Snowflake (Cortex isn't capped by the resource monitor), Genie within Free Edition's quotas | Turn 2 (measure), turn 4 (limits) | Rate limits per session and per day |

## Appendix A: MCP, as a learning step

Optional, after the app. It shows how an AI client like Claude reaches the same analysis through each platform's managed MCP server. This is revision 1's design, checked against the accounts on 2026-12-13.

| | Snowflake | Databricks |
|---|---|---|
| Server | An `MCP SERVER` object. The bare `CORTEX_ANALYST_MESSAGE` tool returns SQL without running it, so a **Cortex Agent** (`CORTEX_AGENT_RUN`) with Cortex Analyst as its only tool is exposed instead; no SQL tool (02A control ③). *The trial supports both (checked 2026-12-13).* | **Genie One** (`system.ai.genie_one_mcp`), generally available, not a preview. *Checked 2026-12-13.* |
| Who Claude signs in as | A person-type demo reader with only `READER`, through an OAuth security integration (public client with PKCE), created by a reviewed `ACCOUNTADMIN` script | A person-type demo user in `semantic_readers` (inviting one is possible; checked 2026-12-13) |

A second option, inside the app: a "via MCP" switch that calls each platform's MCP server instead of its API. That would show that an MCP tool call wraps the same agent call in a standard protocol.
