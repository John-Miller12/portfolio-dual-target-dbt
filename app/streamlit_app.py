"""Same Question… Same Answer? Cortex Analyst and Genie, one question, side by side.

Design 04 (how it reaches each platform) and 04a (the screen). Start it from
the repo root with the reader identities' secrets typed in, as for the NL
check (security standard X11):

    read -s DBT_ENV_SECRET_SNOWFLAKE_MCP_KEY_PASSPHRASE && export DBT_ENV_SECRET_SNOWFLAKE_MCP_KEY_PASSPHRASE
    read -s DBT_ENV_SECRET_DATABRICKS_MCP_CLIENT_SECRET && export DBT_ENV_SECRET_DATABRICKS_MCP_CLIENT_SECRET
    uv run --env-file .env streamlit run app/streamlit_app.py

On Streamlit Community Cloud the same settings come from the app's secrets
(root-level keys become environment variables), with the Snowflake key as
text in SNOWFLAKE_MCP_PRIVATE_KEY (design 04, A8; security standard X11).
"""

from __future__ import annotations

import datetime as dt
import html
import os
import re
import threading
import time
from dataclasses import dataclass, field
import sys
from decimal import Decimal
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # platforms/ lives at the repo root (design 04, A3)

import platforms  # noqa: E402
from platforms.compare import CLAUSES, QueryShape, Verdict, verdict  # noqa: E402

SIDES = {
    "snowflake": {"platform": "Snowflake", "ai": "Cortex Analyst"},
    "databricks": {"platform": "Databricks", "ai": "Genie"},
}


def identity(side: str) -> str:
    """The reader identity this app signs in as, from the same settings the
    clients use: SVC_MCP and svc_mcp locally, SVC_APP and svc_app when hosted
    (design 04, A8). Databricks signs in by client ID, so its name is a label."""
    if side == "snowflake":
        return os.environ.get("SNOWFLAKE_READER_USER", "SVC_MCP").upper()
    return os.environ.get("DATABRICKS_READER_NAME", "svc_mcp")
LEFT, RIGHT = SIDES
STEPS = ["sign_in", "ask", "run"]

# The NL check's golden questions (checks/nl_questions.yml), then three that
# probe common differences: NULL groups, sort and limit, time grains (04a, A6).
SUGGESTIONS = [
    "What was net revenue by customer region?",
    "What is the return rate by product category?",
    "What is the total gross margin?",
    "How many units were returned by return category?",
    "What are the top 3 product categories by gross margin?",
    "What was net revenue by month in 2025?",
]

CSS = """
.pp-steps { margin: 0.25rem 0 0.5rem; }
.pp-step { display: flex; align-items: center; gap: 0.6rem; margin: 0.35rem 0; }
.pp-dot { width: 1rem; height: 1rem; border-radius: 50%; flex: none; box-sizing: border-box;
          display: flex; align-items: center; justify-content: center;
          font-size: 0.65rem; font-weight: 700; color: #fff; line-height: 1; }
.pp-waiting { opacity: 0.55; }
.pp-waiting .pp-dot { border: 2px solid rgba(128, 128, 128, 0.6); }
.pp-running .pp-dot { border: 2px solid rgba(128, 128, 128, 0.25); border-top-color: #3b82f6;
                      animation: pp-spin 0.8s linear infinite; }
.pp-done .pp-dot { background: #16a34a; }
.pp-failed .pp-dot { background: #dc2626; }
.pp-skipped { opacity: 0.55; }
.pp-skipped .pp-dot { border: 2px dashed rgba(128, 128, 128, 0.6); }
.pp-secs { margin-left: auto; opacity: 0.6; font-size: 0.85em; font-variant-numeric: tabular-nums; }
.pp-compare { max-width: 22rem; margin: 0.25rem auto 0; }
@keyframes pp-spin { to { transform: rotate(360deg); } }
.pp-understood { border-left: 3px solid rgba(128, 128, 128, 0.4); padding: 0.1rem 0 0.1rem 0.75rem;
                 margin: 0.25rem 0 0.75rem; font-style: italic; }
.pp-clauses { margin: 0.5rem 0; }
.pp-clause { display: flex; gap: 0.75rem; margin: 0.3rem 0; align-items: baseline; }
.pp-label { flex: none; width: 6.5rem; opacity: 0.65; font-size: 0.9em; }
.pp-items { display: flex; flex-wrap: wrap; gap: 0.35rem; align-items: baseline; }
.pp-item { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.85em;
           padding: 0.05rem 0.35rem; border-radius: 0.3rem; background: rgba(128, 128, 128, 0.15); }
.pp-diff { background: rgba(245, 158, 11, 0.35); outline: 1px solid rgba(245, 158, 11, 0.7); }
.pp-only { font-size: 0.75em; color: #d97706; }
.pp-none { opacity: 0.5; font-size: 0.9em; }
"""


# --- Work: both platforms at once (04a, A10) ----------------------------------


@dataclass
class SideResult:
    answer: platforms.Answer | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    shape: QueryShape | None = None
    error: str | None = None
    seconds: float = 0.0


@dataclass
class Comparison:
    question: str
    sides: dict[str, SideResult]
    steps: dict[str, dict[str, tuple[str, float | None]]]
    compare_seconds: float
    verdict: Verdict


class Progress:
    """Each step's status, written by the workers and read by the page."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._steps = {side: {step: ("waiting", None) for step in STEPS} for side in SIDES}

    def set(self, side: str, step: str, status: str, seconds: float | None = None) -> None:
        with self._lock:
            self._steps[side][step] = (status, seconds)

    def snapshot(self) -> dict[str, dict[str, tuple[str, float | None]]]:
        with self._lock:
            return {side: dict(steps) for side, steps in self._steps.items()}


@st.cache_resource(show_spinner=False)
def client(side: str) -> tuple[platforms.Platform, threading.Lock]:
    """One signed-in client per platform, shared across reruns. The lock keeps
    two browser tabs from using one connection at the same moment."""
    return platforms.PLATFORMS[side](), threading.Lock()


def work(side: str, question: str, progress: Progress, results: dict[str, SideResult]) -> None:
    """Sign in, ask, run: one platform, in its own thread. Touches no Streamlit
    elements; the page draws from `progress`."""
    out = SideResult()
    started = time.perf_counter()
    step = "sign_in"
    try:
        t = time.perf_counter()
        progress.set(side, step, "running")
        platform, lock = client(side)
        progress.set(side, step, "done", time.perf_counter() - t)

        step = "ask"
        t = time.perf_counter()
        progress.set(side, step, "running")
        with lock:
            out.answer = platform.ask(question)
        progress.set(side, step, "done", time.perf_counter() - t)

        step = "run"
        if out.answer.sql is None:
            progress.set(side, step, "skipped")
        else:
            t = time.perf_counter()
            progress.set(side, step, "running")
            with lock:
                columns, rows = platform.query(out.answer.sql)
            out.columns, out.rows = [c.lower() for c in columns], rows
            out.shape = platform.shape(out.answer.sql)
            progress.set(side, step, "done", time.perf_counter() - t)
    except Exception as e:  # noqa: BLE001 - every failure is shown on its side
        if step == "sign_in" and isinstance(e, KeyError):
            out.error = f"{e.args[0]} isn't set. Type it in with read -s, then restart the app."
        else:
            out.error = f"{type(e).__name__}: {e}"
            client.clear(side)  # sign in again next time, in case the session expired
        progress.set(side, step, "failed")
        for later in STEPS[STEPS.index(step) + 1:]:
            progress.set(side, later, "skipped")
    out.seconds = time.perf_counter() - started
    results[side] = out


def run_comparison(question: str) -> Comparison:
    """Ask both platforms at once, drawing each step as it changes."""
    progress = Progress()
    results: dict[str, SideResult] = {}
    slots = {}
    for column, side in zip(st.columns(2, gap="large"), SIDES):
        with column:
            side_header(side)
            slots[side] = st.empty()
    compare_slot = st.empty()

    ctx = get_script_run_ctx()
    threads = [threading.Thread(target=work, args=(side, question, progress, results), daemon=True)
               for side in SIDES]
    for thread in threads:
        add_script_run_ctx(thread, ctx)
        thread.start()

    shown: dict[str, dict] = {}
    compare_slot.html(compare_html("waiting", None))
    while True:
        alive = any(thread.is_alive() for thread in threads)
        snapshot = progress.snapshot()
        for side in SIDES:
            if snapshot[side] != shown.get(side):  # redraw only on change, so the spinner keeps turning
                slots[side].html(steps_html(side, snapshot[side]))
                shown[side] = snapshot[side]
        if not alive:
            break
        time.sleep(0.1)

    compare_slot.html(compare_html("running", None))
    t = time.perf_counter()

    def answered(side: str) -> tuple[list[str], list[tuple]] | None:
        r = results[side]
        return None if r.error or r.answer is None or r.answer.sql is None else (r.columns, r.rows)

    result = Comparison(
        question=question,
        sides=results,
        steps=progress.snapshot(),
        compare_seconds=0.0,
        verdict=verdict(SIDES[LEFT]["ai"], answered(LEFT), SIDES[RIGHT]["ai"], answered(RIGHT)),
    )
    result.compare_seconds = time.perf_counter() - t
    compare_slot.html(compare_html("done", result.compare_seconds))
    return result


# --- Drawing -------------------------------------------------------------------


def side_header(side: str) -> None:
    meta = SIDES[side]
    st.markdown(f"#### {meta['platform']} · {meta['ai']}")


def step_html(status: str, label: str, seconds: float | None) -> str:
    mark = {"done": "✓", "failed": "✕"}.get(status, "")
    secs = f'<span class="pp-secs">{seconds:.1f} s</span>' if seconds is not None else ""
    return (f'<div class="pp-step pp-{status}"><span class="pp-dot">{mark}</span>'
            f"<span>{html.escape(label)}</span>{secs}</div>")


def steps_html(side: str, steps: dict[str, tuple[str, float | None]]) -> str:
    meta = SIDES[side]
    labels = {
        "sign_in": f"Sign in as {identity(side)} (reader)",
        "ask": f"Ask {meta['ai']}",
        "run": "Run its SQL",
    }
    rows = [step_html(steps[s][0], labels[s], steps[s][1]) for s in STEPS]
    return '<div class="pp-steps">' + "".join(rows) + "</div>"


def compare_html(status: str, seconds: float | None) -> str:
    return f'<div class="pp-steps pp-compare">{step_html(status, "Compare the answers", seconds)}</div>'


def understood(side: str, text: str) -> str:
    if side == "snowflake":
        text = re.sub(r"^\s*This is our interpretation of your question:\s*", "", text, flags=re.I)
    return text.strip()


def clauses_html(mine: QueryShape, theirs: QueryShape | None) -> str:
    rows = []
    for attr, label in CLAUSES:
        items, other = getattr(mine, attr), getattr(theirs, attr) if theirs else None
        if not items:
            cell = '<span class="pp-none">none</span>'
        else:
            different = [item for item in items if other is not None and item not in other]
            cell = "".join(
                f'<span class="pp-item{" pp-diff" if item in different else ""}">{html.escape(item)}</span>'
                for item in items
            ) + ('<span class="pp-only">only here</span>' if different else "")
        rows.append(f'<div class="pp-clause"><span class="pp-label">{label}</span>'
                    f'<span class="pp-items">{cell}</span></div>')
    return '<div class="pp-clauses">' + "".join(rows) + "</div>"


def _numeric(series: pd.Series) -> bool:
    values = [v for v in series if v is not None]
    return bool(values) and all(isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) for v in values)


def _temporal(series: pd.Series) -> bool:
    values = [v for v in series if v is not None]
    return bool(values) and all(isinstance(v, (dt.date, pd.Timestamp)) for v in values)


def _number(value) -> str:
    if value is None:
        return "–"
    f = float(value)
    return f"{f:,.4f}" if abs(f) < 1 else f"{f:,.2f}"


def chart(df: pd.DataFrame) -> None:
    """A chart chosen from the result's shape, the same rule on both sides (04a, A12)."""
    numbers = [c for c in df.columns if _numeric(df[c])]
    categories = [c for c in df.columns if c not in numbers]
    if df.empty or not numbers:
        return
    if not categories:
        if len(df) == 1:
            for column, name in zip(st.columns(min(len(numbers), 3)), numbers[:3]):
                column.metric(name, _number(df[name].iloc[0]))
        return
    if len(df) > 40 or len(categories) > 2 or (len(categories) == 2 and len(numbers) > 1):
        return
    data = df.copy()
    for c in numbers:
        data[c] = pd.to_numeric(data[c].map(lambda v: None if v is None else float(v)))
    x = categories[0]
    if _temporal(df[x]):
        data[x] = pd.to_datetime(data[x])
    else:
        data[x] = data[x].map(lambda v: "(empty)" if v is None else str(v))
    color = categories[1] if len(categories) == 2 else None
    if color is not None:
        if data[color].nunique() > 10:
            return
        data[color] = data[color].map(lambda v: "(empty)" if v is None else str(v))
    draw = st.line_chart if _temporal(df[x]) else st.bar_chart
    draw(data, x=x, y=numbers if color is None else numbers[0], color=color, height=260)


def render_side(side: str, mine: SideResult, theirs: SideResult) -> None:
    meta = SIDES[side]
    side_header(side)
    st.caption(f"{mine.seconds:.1f} s · as {identity(side)} (reader)")
    if mine.error:
        st.error(mine.error)
        return
    answer = mine.answer
    if answer.interpretation:
        st.html(f'<div class="pp-understood">{html.escape(understood(side, answer.interpretation))}</div>')
    if answer.sql is None:
        st.info(answer.text or "No answer.")
        return
    df = pd.DataFrame(mine.rows, columns=mine.columns)
    chart(df)
    st.dataframe(df, hide_index=True)
    if mine.shape is not None:
        st.html(clauses_html(mine.shape, theirs.shape))
    else:
        st.caption("This query couldn't be broken into clauses; compare the SQL.")
    with st.expander("SQL"):
        st.code(answer.sql.strip(), language="sql")
    if answer.text:
        st.caption(answer.text)


def render_verdict(result: Comparison) -> None:
    v = result.verdict
    heading = {"match": ":green[✓ Match]", "mismatch": ":red[✗ Mismatch]", "none": ":gray[No answer]"}[v.state]
    st.markdown(f"## {heading}")
    st.markdown(v.summary)
    for column, side, other in zip(st.columns(2, gap="large"), (LEFT, RIGHT), (RIGHT, LEFT)):
        with column:
            render_side(side, result.sides[side], result.sides[other])
    if v.only_left or v.only_right:
        st.markdown("##### Rows that differ")
        for column, side, rows in zip(st.columns(2, gap="large"), (LEFT, RIGHT), (v.only_left, v.only_right)):
            with column:
                if rows:
                    st.dataframe(pd.DataFrame(rows, columns=result.sides[side].columns), hide_index=True)
                else:
                    st.caption("none")


def render_steps(result: Comparison) -> None:
    """The finished progress block, redrawn as it ended (on later reruns)."""
    for column, side in zip(st.columns(2, gap="large"), SIDES):
        with column:
            side_header(side)
            st.html(steps_html(side, result.steps[side]))
    st.html(compare_html("done", result.compare_seconds))


# --- About the data (04a, A14) -------------------------------------------------

DEFINITION = ROOT / "dbt_scope" / "models" / "marts" / "_marts__models.yml"


def _text(value) -> str:
    return " ".join(str(value or "").split())


@st.cache_data(show_spinner=False)
def semantic_definition() -> tuple[str, pd.DataFrame, pd.DataFrame]:
    """The semantic layer as dbt defines it, the one source both platforms were
    built from: the business description, the dimensions, and the metrics."""
    models = yaml.safe_load(DEFINITION.read_text())["models"]
    summary, dimensions, metrics = "", [], []
    for model in models:
        semantic = model.get("semantic_model")
        if not semantic:
            continue
        if isinstance(semantic, dict):
            summary = summary or _text(semantic.get("config", {}).get("meta", {}).get("description"))
        for column in model.get("columns", []):
            if "dimension" in column:
                dimensions.append({"Column": column["name"], "Type": column["dimension"].get("type", ""),
                                   "Description": _text(column.get("description"))})
        for metric in model.get("metrics", []):
            metrics.append({"Metric": metric["name"], "Description": _text(metric.get("description"))})
    return summary, pd.DataFrame(dimensions), pd.DataFrame(metrics)


def about_the_data() -> None:
    summary, dimensions, metrics = semantic_definition()
    with st.expander("About this dataset"):
        st.markdown(
            f"{summary} A public retail dataset (Kaggle, hyerdrac/retail-data), modelled once in dbt and "
            "published as a semantic view on Snowflake and a metric view on Databricks. Customer IDs are "
            "pseudonymised; net figures are after discounts and before returns."
        )
        with st.expander(f"Columns you can ask about ({len(dimensions)})"):
            st.dataframe(dimensions, hide_index=True)
        with st.expander(f"Metrics ({len(metrics)})"):
            st.dataframe(metrics, hide_index=True)


# --- The page --------------------------------------------------------------------


def ask(question: str | None) -> None:
    """Queue a question and keep it in the box, whether typed or suggested (04a, A6)."""
    question = (question or "").strip()
    if not question:
        return
    st.session_state.question = question
    st.session_state.pending = True
    st.session_state.chat = question


def submitted() -> None:
    value = st.session_state.get("chat")
    ask(getattr(value, "text", value))


st.set_page_config(page_title="Same Question… Same Answer?", page_icon="⚖️", layout="wide")
st.html(f"<style>{CSS}</style>")

st.title("Same Question… Same Answer?")
st.subheader(
    "Put two AI analysts to the test on one shared set of business definitions, assessing "
    "natural-language parity across Snowflake and Databricks built on the same semantic layer.",
    anchor=False,
)
st.markdown(
    "Ask a question about the retail data in plain English. **Cortex Analyst** (Snowflake) and "
    "**Genie** (Databricks) both answer it from the same semantic layer, built once in dbt, and the "
    "app checks whether they agree. The aim is parity: the same question should get the same answer "
    "on both platforms, and where it doesn't, the comparison shows why."
)
about_the_data()

with st.container(border=True):  # optional suggestions, boxed and above the input (04a, A6)
    st.markdown("**Suggested questions** · optional: pick one, or type your own below")
    with st.container(horizontal=True):
        for suggestion in SUGGESTIONS:
            st.button(suggestion, on_click=ask, args=(suggestion,), icon=":material/lightbulb:")
with st.container():  # inside a container, the chat box stays here instead of pinning to the bottom
    st.chat_input("Ask about revenue, margin, discounts or returns…", key="chat",
                  on_submit=submitted, submit_mode="disable")

if st.session_state.get("pending"):
    st.session_state.pending = False
    st.session_state.result = run_comparison(st.session_state.question)
    render_verdict(st.session_state.result)
elif st.session_state.get("result"):
    render_steps(st.session_state.result)
    render_verdict(st.session_state.result)
