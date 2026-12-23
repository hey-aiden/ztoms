"""Shared tool primitives: results, path safety, save-trigger mapping."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class ToolResult:
    ok: bool
    summary: str
    data: Any = None


def safe_resolve(workspace: Path, rel: str) -> Path:
    workspace = workspace.resolve()
    # 模型常用 "/" 表示工作区根、"/app" 表示子目录；把前导 / 当作相对工作区，
    # 而不是绝对文件系统路径。真正的穿越（../）仍会被下面的校验拦住。
    rel = rel.lstrip("/")
    candidate = (workspace / rel).resolve()
    if candidate != workspace and not candidate.is_relative_to(workspace):
        raise ValueError(f"path escapes workspace: {rel!r}")
    return candidate


def save_trigger_for(rel: str) -> str | None:
    rel = rel.lstrip("/")
    if rel.startswith("app/frontend/"):
        return "build_frontend"
    if rel.startswith("app/backend/"):
        return "build_restart_backend"
    if rel.startswith("app/db/init/"):
        return "run_init_sql"
    return None
