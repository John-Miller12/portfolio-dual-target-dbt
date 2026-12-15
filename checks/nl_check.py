"""Ask each platform's AI query layer the questions in nl_questions.yml and
check its answers against a direct semantic query (design 03, "NL check").

    uv run --env-file .env python checks/nl_check.py snowflake|databricks [--only ID] [--show-sql]

A stub, to be revisited in phase 5, where the questions become the golden
questions and the answers are compared with the golden answers seed, so the
two platforms are compared through one shared answer set.

Snowflake: Cortex Analyst, called as SVC_MCP (role READER) with its key pair,
the same identity the side-by-side app uses. Uses the snowflake_reader env vars.
Databricks: Genie, through its Conversation API, as svc_mcp (semantic_readers)
with an OAuth secret typed in per session (02A section 5, security standard
X11). Each connection requests only the scope it needs: read-only SQL for
queries, and the Genie scope from DATABRICKS_MCP_GENIE_SCOPES for questions.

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
from databricks import sql as databricks_sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config, oauth_service_principal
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
    """Genie over the sales metric view (design 03, step 4e and V12).

    The Genie space is made in the UI with workspace.semantic.sales as its
    only source and shared with svc_mcp; its ID is DATABRICKS_GENIE_SPACE_ID.
    If one secret can't hold both scopes, the Genie one goes in
    DBT_ENV_SECRET_DATABRICKS_MCP_GENIE_CLIENT_SECRET.
    """

    SQL_SCOPES = ["sql:read:restricted-query"]  # the reader's read-only scope (02A revision 16)

    def __init__(self) -> None:
        self.host = os.environ["DATABRICKS_HOST"]
        catalog = os.environ.get("DATABRICKS_CATALOG", "workspace")
        self.view = f"{catalog}.semantic.sales"
        self.space_id = os.environ["DATABRICKS_GENIE_SPACE_ID"]
        client_id = os.environ["DATABRICKS_MCP_CLIENT_ID"]
        secret = os.environ["DBT_ENV_SECRET_DATABRICKS_MCP_CLIENT_SECRET"]
        genie_secret = os.environ.get("DBT_ENV_SECRET_DATABRICKS_MCP_GENIE_CLIENT_SECRET", secret)

        def config(client_secret: str, scopes: list[str]) -> Config:
            return Config(host=f"https://{self.host}", client_id=client_id,
                          client_secret=client_secret, scopes=scopes)

        self.genie = WorkspaceClient(
            config=config(genie_secret, os.environ["DATABRICKS_MCP_GENIE_SCOPES"].split())
        ).genie
        sql_config = config(secret, self.SQL_SCOPES)
        self.conn = databricks_sql.connect(
            server_hostname=self.host,
            http_path=os.environ["DATABRICKS_HTTP_PATH"],
            credentials_provider=lambda: oauth_service_principal(sql_config),
            catalog=catalog,
        )

    def ask(self, question: str) -> str:
        message = self.genie.start_conversation_and_wait(self.space_id, question)
        attachments = message.attachments or []
        for attachment in attachments:
            if attachment.query and attachment.query.query:
                return attachment.query.query
        text = " ".join(a.text.content for a in attachments if a.text and a.text.content)
        raise NoSqlAnswer(text or f"no SQL and no text in the reply (status {message.status})")

    def expected_sql(self, spec: dict) -> str:
        # Databricks field names are flat: drop the logical-table prefix (design 03, P1).
        dims = [d.split(".")[-1] for d in spec.get("dimensions", [])]
        measures = [f"measure({m.split('.')[-1]}) as {m.split('.')[-1]}" for m in spec["metrics"]]
        group_by = " group by all" if dims else ""
        return f"select {', '.join(dims + measures)} from {self.view}{group_by}"

    def run(self, sql: str) -> list[tuple]:
        with self.conn.cursor() as cursor:
            cursor.execute(sql)
            return [tuple(row) for row in cursor.fetchall()]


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
