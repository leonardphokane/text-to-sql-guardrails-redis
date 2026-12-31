import os
from typing import Any, List

from langfuse import get_client
from langfuse.langchain import CallbackHandler


def get_langfuse_callbacks() -> List[Any]:
    """Return a list containing the Langfuse LangChain CallbackHandler when configured."""
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    if not public_key or not secret_key:
        return []

    get_client()
    return [CallbackHandler()]


def flush_langfuse() -> None:
    """Flush pending Langfuse traces/spans before exit."""
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    if public_key and secret_key:
        get_client().flush()