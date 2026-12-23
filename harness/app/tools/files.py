"""Filesystem tools: list/read/write within the workspace."""
from __future__ import annotations

from pathlib import Path

from harness.app.tools.base import ToolResult, safe_resolve


def _rel(workspace: Path, target: Path) -> str:
    return str(target.relative_to(workspace.resolve()))


def list_dir(workspace: Path, rel: str) -> ToolResult:
    target = safe_resolve(workspace, rel)
    if not target.is_dir():
        return ToolResult(ok=False, summary=f"not a directory: {rel}")
    entries = []
    for child in sorted(target.iterdir()):
        entries.append(
            {
                "name": child.name,
                "type": "dir" if child.is_dir() else "file",
                "path": _rel(workspace, child),
            }
        )
    return ToolResult(ok=True, summary=f"{len(entries)} entries", data={"entries": entries})


def read_file(workspace: Path, rel: str) -> ToolResult:
    target = safe_resolve(workspace, rel)
    if not target.is_file():
        return ToolResult(ok=False, summary=f"not a file: {rel}")
    return ToolResult(ok=True, summary=f"read {rel}", data={"content": target.read_text()})


def write_file(workspace: Path, rel: str, content: str) -> ToolResult:
    target = safe_resolve(workspace, rel)
    status = "modified" if target.exists() else "created"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    return ToolResult(ok=True, summary=f"{status} {rel}", data={"path": rel, "status": status})
