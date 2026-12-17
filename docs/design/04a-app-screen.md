# Design 04a: The side-by-side app (screen)

Status: **revision 8 (2026-12-16).** Revision 8 follows the app's move to `app/` (design 04 revision 7). Revision 7 sets the title you chose: *Same Question… Same Answer?*, with a technical subtitle (A6). Revision 6 adds A14, an *About this dataset* section. Revision 5 moves the suggestions above the box, in a labelled box of their own (A6), after your first look at the app. Revision 4 builds the screen to your shape: it states the purpose as parity, puts a chat-style box near the top, builds the page downward as the work progresses, shows live progress for both platforms at once, and shows nothing more until the verdict is ready. A4–A6 are revised and A10–A13 added. Revision 3 recorded V1 and a finding for the verdict; revision 2 renumbered this doc from 05a to 04a.

A child of [design 04](04-side-by-side-app.md), which covers how the app reaches each platform (A1), the framework (A2), the shared `platforms/` code (A3), identities (A7), hosting (A8) and the dbt exposure (A9). This doc covers what a person sees. You can change the Streamlit code (`app/streamlit_app.py`) directly; when a change alters a decision here, revise this doc in its own commit.

**Purpose, as the app states it:** compare Genie and Cortex Analyst for parity. The same question goes to both, over the same semantic layer built once in dbt, and the app shows whether they agree, and where they don't, why. The aim is the most parity possible; each mismatch points to something to tune (descriptions, synonyms, AI instructions).

## 1. How the page builds

The page grows downward as each step completes, in one Streamlit run.

```mermaid
sequenceDiagram
  autonumber
  actor P as Person
  participant UI as Page
  participant S as Snowflake worker
  participant D as Databricks worker
  P->>UI: type a question, or click a suggestion (it fills the box)
  UI->>UI: show two mirrored step lists, all waiting
  par both platforms at once
    UI->>S: sign in · ask Cortex Analyst · run its SQL
  and
    UI->>D: sign in · ask Genie · run its SQL
  end
  S-->>UI: each step's status, as it changes
  D-->>UI: each step's status, as it changes
  UI->>UI: compare: rows by value, queries clause by clause
  UI->>P: Match / Mismatch, then the two answers side by side
```

```
┌───────────────────────────────────────────────────────────────────┐
│ Same Question… Same Answer?                                       │
│ Ask one question; both platforms answer from the same semantic    │
│ layer, and the app checks whether they agree.                     │
│ ┌ Suggested questions · optional ───────────────────────────┐     │
│ │ [💡 Net revenue by region] [💡 Return rate by category] … │     │
│ └───────────────────────────────────────────────────────────┘     │
│ ┌───────────────────────────────────────────────────────────┐     │
│ │ What was net revenue by customer region?               ↑  │     │
│ └───────────────────────────────────────────────────────────┘     │
├─────────────────────────────────┬─────────────────────────────────┤
│ Snowflake · Cortex Analyst      │ Databricks · Genie              │
│ ● Sign in as SVC_MCP      0.9 s │ ● Sign in as svc_mcp      1.1 s │
│ ● Ask Cortex Analyst      3.8 s │ ◌ Ask Genie (spinning)          │
│ ◌ Run its SQL (spinning)        │ ○ Run its SQL                   │
│                 ○ Compare the answers                             │
├───────────────────────────────────────────────────────────────────┤
│ ✗ Mismatch                                                        │
│ Only difference: Cortex includes the empty (NULL) group, which    │
│ Genie leaves out.                                                 │
├─────────────────────────────────┬─────────────────────────────────┤
│ "Units returned by return       │ "You want units returned for    │
│  category, all time"            │  each return category"          │
│ [bar chart]                     │ [bar chart]                     │
│ [table]                         │ [table]                         │
│ Grouped by  return_category     │ Grouped by  return_category     │
│ Measures    units_returned      │ Measures    units_returned      │
│ Filters     none                │ Filters  ▓return_category IS    │
│                                 │           NOT NULL▓  only here  │
│ ▸ SQL                           │ ▸ SQL                           │
└─────────────────────────────────┴─────────────────────────────────┘
```

## 2. Decisions

| # | Decision | Proposal | Why |
|---|---|---|---|
| A4 | **What each side shows** *(revised in revision 4)* | Mirrored on both sides: how it understood the question (Cortex's "This is our interpretation…" prefix stripped), a chart when the result's shape allows (A12), the result table, the query broken into clauses with differences highlighted (A11), the SQL (collapsed), and the time taken. If there's no SQL, the clarification text instead; if a step failed, the error. Column names are shown in lower case on both sides. | That's "how each interprets and responds", in the same order on both sides so the eye can move across. Nothing shows raw JSON. |
| A5 | **The verdict** *(revised in revision 4)* | Shown **only after both answers are in and compared**. A bold **Match** or **Mismatch**, then one line saying why: the same rows; *only difference: one side includes the empty (NULL) group*; *k of n rows differ*; *different columns*; or *only one answered*. **No answer** when neither answered. Rows are compared by value with `normalize()` (names and order ignored, numbers to four places); differing rows are listed under the two answers. | It makes parity the point of the screen. The NULL-group line explains the commonest benign mismatch (Genie filters out NULL groups on its own; revision 3's finding). |
| A6 | **The header** *(revised in revisions 4, 5 and 7)* | The title **Same Question… Same Answer?** (the ellipsis holds the statement open, so it lands as a question) with the subtitle *Put two AI analysts to the test on one shared set of business definitions, assessing natural-language parity across Snowflake and Databricks built on the same semantic layer.*, then a two-line purpose statement (parity), and one line on the data. **No query at start-up:** signing in happens on the first question and shows as a step. A chat-style box, inline near the top; whatever was asked last stays in it, whether typed or picked from a suggestion, so it can be edited and sent again. **Suggestions as buttons, above the box** (revision 5), in a bordered box labelled *Suggested questions · optional*, so they read as optional and the input stays where chat apps put it, last before the answer: the three golden questions, plus three that probe common differences: NULL groups (units returned by return category), sorting and limits (top 3 categories by gross margin), and time grains (net revenue by month in 2025). | A start-up query would sign in before anyone asks anything, for a few numbers of decoration. Keeping the question in the box makes re-running it one key away, which also shows how stable each AI's answer is. |
| A10 | **Progress** | As soon as a question is sent, two mirrored step lists appear, one per platform: *sign in* (naming the identity), *ask* (Cortex Analyst or Genie), *run its SQL*, then a shared *compare the answers*. Each step's dot is grey while waiting, spins while running, turns green with a tick and its time when done, red with a cross if it fails, and dashed if skipped. **Both platforms work at the same time** (one thread each); the page updates as each step changes. | The slow part is the AI layers (Genie often takes 10–20 s). Watching both progress at once shows they're asked the same question at the same moment, and which one is slower. |
| A11 | **Clause comparison** | Each SQL is parsed with `sqlglot` in its own dialect (it reads Snowflake's `SEMANTIC_VIEW(…)` and Genie's `MEASURE()` queries) and reduced to the same clauses: grouped by, measures, filters, sort, limit. Identifiers are unqualified and lower-cased so the two compare. An item present on only one side is highlighted on that side. If a query can't be parsed, the SQL is shown alone. | It turns "the SQL looks different" into what actually differs, like Genie's added `IS NOT NULL`, and the clause names mean the same on both platforms even though the syntax doesn't. |
| A12 | **Charts** | Chosen from the result's shape, the same rule on both sides: one number → a big number; one category and numbers → a bar chart; one date and numbers → a line chart; two categories and one number → a bar chart coloured by the second; otherwise no chart. Over 40 categories → no chart. Streamlit's built-in charts. | Feasible with no extra dependency, and two charts side by side show parity, or the lack of it, faster than two tables. |
| A13 | **One comparison at a time** | A new question replaces the previous comparison; the page doesn't keep a history. | Simplest to read, and each comparison has the whole width. A history could be added later if comparing several questions at once matters. |
| A14 | **About this dataset** | A collapsed *About this dataset* expander under the purpose statement: the fact's business description and a line on the source, with two nested expanders, *Columns you can ask about* (each semantic dimension, its type and description) and *Metrics* (each metric and its description). All read when the app starts from `dbt_scope/models/marts/_marts__models.yml`, the semantic definition both platforms were built from. | A visitor can see what's askable without leaving the page, and the list can't drift from what was built, because it's read from the same definition (metadata standard M5, M6). |

## 3. To verify

| # | What | Fallback |
|---|---|---|
| ~~V1~~ *(resolved 2026-12-16)* | Both replies include a usable interpretation. Cortex Analyst restates the question, prefixed "This is our interpretation of your question:", which the app strips ("What is the total gross margin over the entire available time period?"). Genie describes its query ("You want to see the total gross margin across all sales."). | Show the SQL alone as "how it understood" |
| V2 | Asking both at once from Streamlit works: both clients run in threads within Streamlit's session model. Checked offline with Streamlit's `AppTest` and fake clients; confirmed live in your first run. | Ask one after the other |
