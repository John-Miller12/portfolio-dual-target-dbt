"""Each platform's AI query layer and semantic layer, as the reader (design 04, A3).

Shared by the side-by-side app and the NL check, so both take the same path:
ask a question, get the generated SQL, run it as the reader, compare by value.
"""

from platforms.base import Answer, Platform
from platforms.compare import normalize
from platforms.databricks import Databricks
from platforms.snowflake import Snowflake

PLATFORMS: dict[str, type[Platform]] = {"snowflake": Snowflake, "databricks": Databricks}

__all__ = ["Answer", "Platform", "PLATFORMS", "Snowflake", "Databricks", "normalize"]
