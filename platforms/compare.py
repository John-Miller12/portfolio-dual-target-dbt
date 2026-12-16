"""Compare two platforms' answers: rows by value, queries clause by clause.

Used by the NL check (design 03) and the side-by-side app (design 04a, A5 and
A11).
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

import sqlglot
from sqlglot import exp


def _cell(value) -> str:
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return str(round(Decimal(str(value)), 4).normalize())
    return str(value)


def _row_key(row: tuple) -> tuple:
    return tuple(sorted(_cell(v) for v in row))


def normalize(rows: list[tuple]) -> list[tuple]:
    """Make two result sets comparable whatever their column names and order.

    The SQL each platform generates may name or order columns differently, so
    each row becomes a sorted tuple of its values, and numbers are rounded to
    4 decimal places. The rows are then sorted.
    """
    return sorted(_row_key(row) for row in rows)


# --- The verdict (design 04a, A5) -------------------------------------------


@dataclass
class Verdict:
    state: str
    """"match", "mismatch", or "none" (neither side answered)."""
    summary: str
    """One line saying why."""
    only_left: list[tuple] = field(default_factory=list)
    only_right: list[tuple] = field(default_factory=list)
    """The original rows found on one side only, for showing under the answers."""


def _unmatched(rows: list[tuple], other: list[tuple]) -> list[tuple]:
    """Rows with no equal-by-value partner on the other side (duplicates count)."""
    available = Counter(_row_key(row) for row in other)
    out = []
    for row in rows:
        key = _row_key(row)
        if available[key]:
            available[key] -= 1
        else:
            out.append(row)
    return out


def _all_have_null(rows: list[tuple]) -> bool:
    return bool(rows) and all(any(v is None for v in row) for row in rows)


def verdict(left_name: str, left: tuple[list[str], list[tuple]] | None,
            right_name: str, right: tuple[list[str], list[tuple]] | None) -> Verdict:
    """Compare two (columns, rows) results; None means that side didn't answer."""
    if left is None and right is None:
        return Verdict("none", "Neither platform answered.")
    if left is None or right is None:
        answered, missing = (right_name, left_name) if left is None else (left_name, right_name)
        return Verdict("mismatch", f"Only {answered} answered; {missing} didn't.")

    (left_cols, left_rows), (right_cols, right_rows) = left, right
    only_left = _unmatched(left_rows, right_rows)
    only_right = _unmatched(right_rows, left_rows)
    if not only_left and not only_right:
        if len(left_rows) == 1 and len(left_cols) == 1:
            return Verdict("match", "Both returned the same value.")
        n = len(left_rows)
        return Verdict("match", f"Both returned the same {n} row{'' if n == 1 else 's'}.")

    if len(left_cols) != len(right_cols):
        summary = (f"Different columns: {left_name} returned {len(left_cols)}, "
                   f"{right_name} {len(right_cols)}.")
    elif not only_right and _all_have_null(only_left):
        summary = (f"Only difference: {left_name} includes the empty (NULL) group, "
                   f"which {right_name} leaves out.")
    elif not only_left and _all_have_null(only_right):
        summary = (f"Only difference: {right_name} includes the empty (NULL) group, "
                   f"which {left_name} leaves out.")
    elif len(left_rows) == len(right_rows):
        summary = f"{len(only_left)} of {len(left_rows)} rows differ."
    else:
        summary = (f"{left_name} returned {len(left_rows)} rows and {right_name} "
                   f"{len(right_rows)}; {max(len(only_left), len(only_right))} differ.")
    return Verdict("mismatch", summary, only_left, only_right)


# --- Clauses (design 04a, A11) -----------------------------------------------


@dataclass
class QueryShape:
    """A query reduced to clauses that mean the same on both platforms."""

    grouped_by: list[str] = field(default_factory=list)
    measures: list[str] = field(default_factory=list)
    filters: list[str] = field(default_factory=list)
    sort: list[str] = field(default_factory=list)
    limit: list[str] = field(default_factory=list)


CLAUSES = [("grouped_by", "Grouped by"), ("measures", "Measures"), ("filters", "Filters"),
           ("sort", "Sorted by"), ("limit", "Limit")]


def _neutral(node: exp.Expression) -> str:
    """Render an expression the same way whichever platform wrote it:
    unqualified, unquoted, lower-case identifiers, no comments."""
    node = node.copy()
    for column in node.find_all(exp.Column):
        for part in ("table", "db", "catalog"):
            column.set(part, None)
    for ident in node.find_all(exp.Identifier):
        ident.set("quoted", False)
        ident.set("this", ident.name.lower())
    text = node.sql(comments=False)
    negated_null = re.fullmatch(r"NOT (.+) IS NULL", text)
    return f"{negated_null.group(1)} IS NOT NULL" if negated_null else text


def _conjuncts(condition: exp.Expression) -> list[str]:
    parts = condition.flatten() if isinstance(condition, exp.And) else [condition]
    return [_neutral(part.unnest()) for part in parts]


def _is_measure(node: exp.Expression) -> bool:
    return isinstance(node, exp.Anonymous) and str(node.this).upper() == "MEASURE"


def _without_measure(node: exp.Expression) -> exp.Expression:
    """MEASURE(x) -> x, so Genie's measures read like Snowflake's metric names."""
    return node.copy().transform(lambda n: n.expressions[0].copy() if _is_measure(n) else n)


def query_shape(sql: str, dialect: str) -> QueryShape | None:
    """Clauses of a Cortex Analyst (`SEMANTIC_VIEW(...)`) or Genie (`MEASURE()`)
    query; None if the SQL can't be read this way."""
    try:
        tree = sqlglot.parse_one(sql.strip().rstrip(";"), read=dialect)
    except sqlglot.errors.SqlglotError:
        return None
    if not isinstance(tree, exp.Select):
        return None

    shape = QueryShape()
    semantic_view = tree.find(exp.SemanticView)
    if semantic_view is not None:
        shape.grouped_by = [_neutral(d) for d in semantic_view.args.get("dimensions") or []]
        shape.measures = [_neutral(m) for m in semantic_view.args.get("metrics") or []]
        if semantic_view.args.get("where") is not None:
            shape.filters += _conjuncts(semantic_view.args["where"])
    else:
        for item in tree.expressions:
            inner = item.this if isinstance(item, exp.Alias) else item
            if inner.find(exp.Anonymous) and any(_is_measure(n) for n in inner.find_all(exp.Anonymous)):
                shape.measures.append(_neutral(_without_measure(inner)))
            elif not isinstance(inner, exp.Star):
                shape.grouped_by.append(_neutral(inner))

    where = tree.args.get("where")
    if where is not None:
        shape.filters += _conjuncts(where.this)
    order = tree.args.get("order")
    if order is not None:
        shape.sort = [_neutral(o.this) + (" DESC" if o.args.get("desc") else "") for o in order.expressions]
    limit = tree.args.get("limit")
    if limit is not None and limit.expression is not None:
        shape.limit = [_neutral(limit.expression)]
    return shape
