from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from app.core.config import settings

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SQLITE_PATH = REPO_ROOT / "backend" / ".langgraph" / "claimwise_workflow_checkpoints.sqlite"


def build_thread_id(claim_id: str, run_id: str) -> str:
    return f"claim:{claim_id}:run:{run_id}"


def get_graph_config(thread_id: str) -> dict[str, dict[str, str]]:
    return {
        "configurable": {
            "thread_id": thread_id,
        }
    }


def get_checkpointer() -> Optional[Any]:
    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

    strategy = (settings.langgraph_checkpointer or "sqlite").strip().lower()
    if strategy == "memory":
        try:
            from langgraph.checkpoint.memory import MemorySaver
        except Exception:
            return None
        return MemorySaver()

    if strategy == "postgres":
        database_url = settings.database_url
        if database_url:
            try:
                from langgraph.checkpoint.postgres import PostgresSaver
            except Exception:
                return _get_sqlite_checkpointer()

            try:
                checkpointer = PostgresSaver.from_conn_string(database_url)
                checkpointer.setup()
                return checkpointer
            except Exception:
                return _get_sqlite_checkpointer()
        return _get_sqlite_checkpointer()

    return _get_sqlite_checkpointer()


def _get_sqlite_checkpointer() -> Optional[Any]:
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
    except Exception:
        try:
            from langgraph.checkpoint.memory import MemorySaver
        except Exception:
            return None
        return MemorySaver()

    sqlite_path = settings.langgraph_sqlite_path or str(DEFAULT_SQLITE_PATH)
    resolved_path = Path(sqlite_path)
    if not resolved_path.is_absolute():
        resolved_path = REPO_ROOT / "backend" / resolved_path
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        return SqliteSaver.from_conn_string(str(resolved_path))
    except Exception:
        try:
            from langgraph.checkpoint.memory import MemorySaver
        except Exception:
            return None
        return MemorySaver()
