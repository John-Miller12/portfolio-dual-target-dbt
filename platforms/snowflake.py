"""Snowflake: Cortex Analyst over the semantic view, as SVC_MCP (role READER).

SVC_MCP signs in with its key pair; the passphrase is typed in per session
(02A section 6, security standard X11). Settings come from the
snowflake_reader env vars: SNOWFLAKE_ACCOUNT, SNOWFLAKE_MCP_PRIVATE_KEY_PATH,
DBT_ENV_SECRET_SNOWFLAKE_MCP_KEY_PASSPHRASE, and optionally
SNOWFLAKE_WAREHOUSE and SNOWFLAKE_DATABASE.

Where there's no key file (the hosted app, design 04 A8), the key's PEM text
can be given in SNOWFLAKE_MCP_PRIVATE_KEY instead; it wins over the path. The
passphrase is optional for an unencrypted key. SNOWFLAKE_READER_USER names a
different reader user (default SVC_MCP).
"""

import base64
import hashlib
import os
import time
from pathlib import Path

import jwt
import requests
import snowflake.connector
from cryptography.hazmat.primitives import serialization

from platforms.base import Answer, Platform


class Snowflake(Platform):
    name = "Snowflake · Cortex Analyst"
    dialect = "snowflake"
    def __init__(self, view: str | None = None) -> None:
        self.user = os.environ.get("SNOWFLAKE_READER_USER", "SVC_MCP").upper()
        self.account = os.environ["SNOWFLAKE_ACCOUNT"].upper()
        database = os.environ.get("SNOWFLAKE_DATABASE", "RETAIL")
        self.view = view or f"{database}.SEMANTIC.SALES"
        pem = os.environ.get("SNOWFLAKE_MCP_PRIVATE_KEY")
        if pem:
            pem_bytes = pem.encode()
        else:
            pem_bytes = Path(os.environ["SNOWFLAKE_MCP_PRIVATE_KEY_PATH"]).read_bytes()
        passphrase = os.environ.get("DBT_ENV_SECRET_SNOWFLAKE_MCP_KEY_PASSPHRASE")
        if passphrase is None and b"ENCRYPTED" in pem_bytes:
            # An encrypted key needs its passphrase: name the missing setting,
            # as any other missing one is named.
            raise KeyError("DBT_ENV_SECRET_SNOWFLAKE_MCP_KEY_PASSPHRASE")
        self.key = serialization.load_pem_private_key(
            pem_bytes, password=passphrase.encode() if passphrase else None
        )
        self.conn = snowflake.connector.connect(
            account=self.account,
            user=self.user,
            private_key=self.key.private_bytes(
                serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            ),
            role="READER",
            warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "RETAIL_WH"),
            database=database,
            schema="SEMANTIC",
            # Queries are synchronous, so always log out on close; explicit to
            # silence the connector's FutureWarning about the coming default.
            enable_server_session_keep_alive_auto_detection=False,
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

    def ask(self, question: str) -> Answer:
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
        return parse_reply(response.json()["message"]["content"])

    def expected_sql(self, spec: dict) -> str:
        clauses = ["metrics " + ", ".join(spec["metrics"])]
        if spec.get("dimensions"):
            clauses.append("dimensions " + ", ".join(spec["dimensions"]))
        return f"select * from semantic_view({self.view} {' '.join(clauses)})"

    def query(self, sql: str) -> tuple[list[str], list[tuple]]:
        with self.conn.cursor() as cursor:
            cursor.execute(sql)
            return [d[0] for d in cursor.description], cursor.fetchall()


def parse_reply(content: list[dict]) -> Answer:
    """Cortex Analyst's reply: `text` blocks (its restatement of the question,
    or a clarifying question), at most one `sql` block, and `suggestions`."""
    texts = [b.get("text", "") for b in content if b["type"] == "text" and b.get("text")]
    sql = next((b["statement"] for b in content if b["type"] == "sql"), None)
    suggestions = [s for b in content if b["type"] == "suggestions" for s in b.get("suggestions", [])]
    if sql:
        return Answer(sql=sql, interpretation=" ".join(texts) or None)
    lines = texts + [f"• {s}" for s in suggestions]
    return Answer(sql=None, text="\n".join(lines) or "no SQL and no text in the reply")
