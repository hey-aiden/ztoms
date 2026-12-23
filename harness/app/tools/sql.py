"""Idempotent SQL tool: statement whitelist + mysql CLI execution."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from harness.app.tools.base import ToolResult

_ALLOWED_PREFIXES = ("CREATE", "ALTER", "INSERT", "UPDATE", "SELECT")
_FORBIDDEN = re.compile(r"\b(DROP|DELETE|TRUNCATE)\b", re.IGNORECASE)


def is_allowed_sql(sql: str) -> bool:
    stripped = sql.lstrip()
    if not stripped:
        return False
    first_word = re.match(r"[A-Za-z]+", stripped)
    if not first_word or first_word.group().upper() not in _ALLOWED_PREFIXES:
        return False
    if _FORBIDDEN.search(sql):
        return False
    return True


def _parse_dsn(dsn: str) -> dict:
    parsed = urlparse(dsn)
    return {
        "host": parsed.hostname or "localhost",
        "port": str(parsed.port or 3306),
        "user": parsed.username or "",
        "password": parsed.password or "",
        "db": parsed.path.lstrip("/") or "",
    }


def run_sql(dsn: str, sql: str, run) -> ToolResult:
    if not is_allowed_sql(sql):
        return ToolResult(ok=False, summary="forbidden SQL statement")
    info = _parse_dsn(dsn)
    cmd = [
        "mysql",
        "--skip-ssl",
        f"--host={info['host']}",
        f"--port={info['port']}",
        f"--user={info['user']}",
        f"--password={info['password']}",
        info["db"],
        "--execute",
        sql,
    ]
    proc = run(cmd)
    if proc.returncode == 0:
        return ToolResult(ok=True, summary="SQL executed")
    return ToolResult(ok=False, summary=f"SQL failed: {proc.stderr}")
