"""Ask each platform's AI query layer the questions in nl_questions.yml and
check its answers against a direct semantic query (design 03, "NL check").

    uv run python checks/nl_check.py snowflake [--only ID] [--show-sql]

A stub, to be revisited in phase 4, where the questions become the golden
questions and the answers are compared with the golden answers seed, so the
two platforms are compared through one shared answer set.

Snowflake: Cortex Analyst, called as SVC_MCP (role READER) with its key pair,
the same identity the MCP server will use. Uses the snowflake_reader env vars.
Databricks: Genie, not implemented yet (design 03, turn 4 and V12).

Answers are compared as values only: the generated SQL may name or order
columns differently, so each row becomes a sorted tuple of its values, and
numbers are rounded to 4 decimal places. Exits non-zero on any mismatch.
"""

import argparse
import base64
import hashlib
import os
import sys
import time
from decimal import Decimal
from pathlib import Path

import jwt
import requests
import snowflake.connector
import yaml
from cryptography.hazmat.primitives import serialization

QUESTIONS = yaml.safe_load((Path(__file__).parent / "nl_questions.yml").read_text())["questions"]


class NoSqlAnswer(Exception):
    """The AI layer replied without SQL (for example, asked to clarify)."""


class Platform:
    """What each platform has to provide. One instance per run."""

    def ask(self, question: str) -> str:
        """Send an English question; return the SQL the AI layer generated."""
        raise NotImplementedError

    def expected_sql(self, spec: dict) -> str:
        """The direct semantic query for an `expected` spec."""
        raise NotImplementedError

    def run(self, sql: str) -> list[tuple]:
        raise NotImplementedError


class Snowflake(Platform):
    user = "SVC_MCP"

    def __init__(self) -> None:
        self.account = os.environ["SNOWFLAKE_ACCOUNT"].upper()
        database = os.environ.get("SNOWFLAKE_DATABASE", "RETAIL")
        self.view = f"{database}.SEMANTIC.SALES"
        key_path = os.environ["SNOWFLAKE_MCP_PRIVATE_KEY_PATH"]
        passphrase = os.environ["DBT_ENV_SECRET_SNOWFLAKE_MCP_KEY_PASSPHRASE"]
        self.key = serialization.load_pem_private_key(
            Path(key_path).read_bytes(), password=passphrase.encode()
        )
        self.conn = snowflake.connector.connect(
            account=self.account,
            user=self.user,
            private_key_file=key_path,
            private_key_file_pwd=passphrase,
            role="READER",
            warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "RETAIL_WH"),
            database=database,
            schema="SEMANTIC",
        )

    def _jwt(self) -> str:
        """A short-lived key-pair token for Snowflake's REST APIs."""
        public_der = self.key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(public_der).digest()).decode()
        qualified = f"{self.account}.{self.user}"
        now = int(time.time())
        claims = {"iss": f"{qualified}.{fingerprint}", "sub": qualified, "iat": now, "exp": now + 600}
        return jwt.encode(claims, self.key, algorithm="RS256")

    def ask(self, question: str) -> str:
        response = requests.post(
            f"https://{self.account.lower()}.snowflakecomputing.com/api/v2/cortex/analyst/message",
            headers={
                "Authorization": f"Bearer {self._jwt()}",
                "X-Snowflake-Authorization-Token-Type": "KEYPAIR_JWT",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={
                "messages": [{"role": "user", "content": [{"type": "text", "text": question}]}],
                "semantic_view": self.view,
            },
            timeout=120,
        )
        if not response.ok:
            raise RuntimeError(f"Cortex Analyst returned {response.status_code}: {response.text[:500]}")
        content = response.json()["message"]["content"]
        for block in content:
            if block["type"] == "sql":
                return block["statement"]
        text = " ".join(b.get("text", "") for b in content if b["type"] == "text")
        raise NoSqlAnswer(text or "no SQL and no text in the reply")

    def expected_sql(self, spec: dict) -> str:
        clauses = ["metrics " + ", ".join(spec["metrics"])]
        if spec.get("dimensions"):
            clauses.append("dimensions " + ", ".join(spec["dimensions"]))
        return f"select * from semantic_view({self.view} {' '.join(clauses)})"

    def run(self, sql: str) -> list[tuple]:
        with self.conn.cursor() as cursor:
            return cursor.execute(sql).fetchall()


class Databricks(Platform):
    """Genie, via its Conversation API (design 03, turn 4 and V12). To build:
    a Genie space over the sales metric view; ask() starts a conversation,
    polls the message until it completes, and returns its generated SQL;
    expected_sql() is `select <dims>, measure(<metric>) ... group by all`
    with the logical-table prefix dropped; run() uses the reader principal."""

    def __init__(self) -> None:
        raise NotImplementedError("Databricks (Genie) comes in design 03 turn 4; see V12")


PLATFORMS = {"snowflake": Snowflake, "databricks": Databricks}


def normalize(rows: list[tuple]) -> list[tuple]:
    def cell(value):
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            return str(round(Decimal(str(value)), 4).normalize())
        return str(value)

    return sorted(tuple(sorted(cell(v) for v in row)) for row in rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("platform", choices=PLATFORMS)
    parser.add_argument("--only", help="run one question, by id")
    parser.add_argument("--show-sql", action="store_true", help="print the generated SQL for every question")
    args = parser.parse_args()

    questions = [q for q in QUESTIONS if args.only in (None, q["id"])]
    if not questions:
        sys.exit(f"No question with id {args.only!r}")
    platform = PLATFORMS[args.platform]()

    failures = []
    for q in questions:
        try:
            generated = platform.ask(q["question"])
            actual = normalize(platform.run(generated))
        except NoSqlAnswer as reply:
            print(f"FAIL {q['id']}: no SQL generated. Reply: {reply}")
            failures.append(q["id"])
            continue
        expected = normalize(platform.run(platform.expected_sql(q["expected"])))
        ok = actual == expected
        print(f"{'PASS' if ok else 'FAIL'} {q['id']}: {q['question']}")
        if args.show_sql or not ok:
            print(f"  generated SQL:\n    " + generated.strip().replace("\n", "\n    "))
        if not ok:
            print(f"  expected rows: {expected[:5]}{' ...' if len(expected) > 5 else ''}")
            print(f"  actual rows:   {actual[:5]}{' ...' if len(actual) > 5 else ''}")
            failures.append(q["id"])

    if failures:
        sys.exit(f"{len(failures)} of {len(questions)} questions failed: {', '.join(failures)}")
    print(f"All {len(questions)} questions passed.")


if __name__ == "__main__":
    main()
