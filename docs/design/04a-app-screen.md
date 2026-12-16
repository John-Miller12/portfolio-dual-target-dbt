# Design 04a: The side-by-side app (screen)

Status: **revision 3, proposed (2026-12-16).** Revision 2 renumbers this doc from 05a to 04a, following design 04 revision 4. Revision 3 records V1 as resolved, from the NL check run after turn 1, and a finding for the verdict (A5). A child of [design 04](04-side-by-side-app.md), which covers how the app reaches each platform (A1), the framework (A2), the shared `platforms/` code (A3), identities (A7) and hosting (A8). This doc covers what a person sees. A4–A6 and V1–V2 moved here from design 04 revision 2, with their IDs unchanged.

You can change the Streamlit code (`streamlit_app.py`) directly. When a change alters a decision here, revise this doc in its own commit, as with any design doc.

**Goal:** a person types a business question, and sees how Cortex Analyst (Snowflake) and Genie (Databricks) each understood it, the SQL each wrote, each answer, and whether the answers match.

## 1. The screen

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

## 2. Decisions

| # | Decision | Proposal | Why |
|---|---|---|---|
| A4 | **What each side shows** | The interpretation, the SQL (collapsed), the result as a table, a bar chart when the result is one category column plus one number, and the time taken. If there's no SQL, the clarification text instead. | That's "how each interprets and responds". Nothing shows raw JSON. |
| A5 | **The verdict** | **Same answer**, **Different answer**, or **Only one answered**, using the NL check's `normalize()`: values only, numbers rounded to four places, column names and order ignored. A difference shows both result sets. | It makes the equivalence the point of the screen instead of leaving it to the reader. |
| A6 | **The header** | A short summary from one query to the semantic layer when the app starts, cached: customers, orders, and the date range. Plus the NL check's golden questions as buttons. | The numbers can't go stale, and the buttons give a first-time visitor something to try. |

**A finding for the verdict (A5), from the same run.** Genie adds `WHERE <dimension> IS NOT NULL` and an `ORDER BY` on its own; Cortex Analyst doesn't. The order doesn't matter (the comparison sorts), and on these three questions no group is NULL, so the answers match. But a dimension with NULL groups, such as `return_category` on lines that weren't returned, would give **Different answer** although both are reasonable (design 03, P4). Turn 2 decides how the screen explains that: for example, "Different: Genie left out the empty group" when the only difference is a NULL group.

## 3. To verify

| # | What | Fallback |
|---|---|---|
| ~~V1~~ *(resolved 2026-12-16)* | Both replies include a usable interpretation. Cortex Analyst restates the question, prefixed "This is our interpretation of your question:", which the app strips ("What is the total gross margin over the entire available time period?"). Genie describes its query ("You want to see the total gross margin across all sales."). | Show the SQL alone as "how it understood" |
| V2 | Asking both at once from Streamlit works: both clients run in threads within Streamlit's session model | Ask one after the other |
