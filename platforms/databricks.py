"""Databricks: Genie over the metric view, as svc_mcp (semantic_readers).

svc_mcp's OAuth secret is typed in per session (02A section 5, security
standard X11). Each connection requests only the scope it needs: read-only SQL
for queries, and the Genie scope(s) in DATABRICKS_MCP_GENIE_SCOPES for
questions. The Genie space is made in the UI with the metric view as its only
source and shared with semantic_readers; its ID is DATABRICKS_GENIE_SPACE_ID.
If one secret can't hold both scopes, the Genie one goes in
DBT_ENV_SECRET_DATABRICKS_MCP_GENIE_CLIENT_SECRET.
"""

import os

from databricks import sql as databricks_sql
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config, oauth_service_principal
from databricks.sdk.service.dashboards import GenieMessage

from platforms.base import Answer, Platform


class Databricks(Platform):
    name = "Databricks · Genie"
    dialect = "databricks"
    # The reader's read-only SQL scope (02A revision 16). DATABRICKS_MCP_SQL_SCOPES
    # overrides it where a secret can only be given another, such as the hosted
    # app's sql:restricted-query; the grants still limit it to SELECT.
    SQL_SCOPES = ["sql:read:restricted-query"]

    def __init__(self, view: str | None = None) -> None:
        self.host = os.environ["DATABRICKS_HOST"]
        catalog = os.environ.get("DATABRICKS_CATALOG", "workspace")
        self.view = view or f"{catalog}.semantic.sales"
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
        sql_scopes = os.environ.get("DATABRICKS_MCP_SQL_SCOPES", "").split() or self.SQL_SCOPES
        sql_config = config(secret, sql_scopes)
        self.conn = databricks_sql.connect(
            server_hostname=self.host,
            http_path=os.environ["DATABRICKS_HTTP_PATH"],
            credentials_provider=lambda: oauth_service_principal(sql_config),
            catalog=catalog,
        )

    def ask(self, question: str) -> Answer:
        return parse_reply(self.genie.start_conversation_and_wait(self.space_id, question))

    def expected_sql(self, spec: dict) -> str:
        # Databricks field names are flat: drop the logical-table prefix (design 03, P1).
        dims = [d.split(".")[-1] for d in spec.get("dimensions", [])]
        measures = [f"measure({m.split('.')[-1]}) as {m.split('.')[-1]}" for m in spec["metrics"]]
        group_by = " group by all" if dims else ""
        return f"select {', '.join(dims + measures)} from {self.view}{group_by}"

    def query(self, sql: str) -> tuple[list[str], list[tuple]]:
        with self.conn.cursor() as cursor:
            cursor.execute(sql)
            return [d[0] for d in cursor.description], [tuple(row) for row in cursor.fetchall()]


def parse_reply(message: GenieMessage) -> Answer:
    """Genie's reply: a query attachment (its SQL, with a description of what
    the query does) and text attachments (a summary or a clarifying question)."""
    attachments = message.attachments or []
    query = next((a.query for a in attachments if a.query and a.query.query), None)
    text = " ".join(a.text.content for a in attachments if a.text and a.text.content) or None
    if query:
        return Answer(sql=query.query, interpretation=query.description, text=text)
    return Answer(sql=None, text=text or f"no SQL and no text in the reply (status {message.status})")
