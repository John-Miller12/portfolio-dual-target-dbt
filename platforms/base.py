"""What every platform client provides (design 04, A3)."""

from dataclasses import dataclass


@dataclass
class Answer:
    """What an AI query layer said about one question."""

    sql: str | None
    """The SQL it generated, or None if it answered with text only."""
    interpretation: str | None = None
    """How it understood the question, in its own words."""
    text: str | None = None
    """Anything else it said: a clarifying question, suggestions, a summary."""


class Platform:
    """One platform's AI query layer and semantic layer, as the reader.

    `view` is the semantic view or metric view to ask about. It defaults to
    production; CI can point it at a pull request's schema. `dialect` is the
    sqlglot dialect its generated SQL is written in.
    """

    name: str
    view: str
    dialect: str

    def ask(self, question: str) -> Answer:
        """Send an English question to the AI query layer."""
        raise NotImplementedError

    def expected_sql(self, spec: dict) -> str:
        """The direct semantic query for an `expected` spec in nl_questions.yml."""
        raise NotImplementedError

    def query(self, sql: str) -> tuple[list[str], list[tuple]]:
        """Run SQL as the reader; return the column names and the rows."""
        raise NotImplementedError

    def run(self, sql: str) -> list[tuple]:
        """Run SQL as the reader and return the rows."""
        return self.query(sql)[1]

    def shape(self, sql: str):
        """The query's clauses, for comparing across platforms (design 04a, A11)."""
        from platforms.compare import query_shape

        return query_shape(sql, self.dialect)
