"""Nginx site config tool: write snippet, validate, reload, rollback."""
from __future__ import annotations

import shlex
from pathlib import Path

from harness.app.tools.base import ToolResult

_SITE_CONF = "site-generated.conf"


def _docker_exec(container: str, command: str) -> list[str]:
    return ["docker", "exec", container, *shlex.split(command)]


def write_nginx_config(snippet: str, *, conf_dir: Path, container: str, test_cmd: str, reload_cmd: str, run) -> ToolResult:
    conf = conf_dir / _SITE_CONF
    old = conf.read_text() if conf.exists() else None

    conf.parent.mkdir(parents=True, exist_ok=True)
    conf.write_text(snippet)

    test_proc = run(_docker_exec(container, test_cmd))
    if test_proc.returncode != 0:
        if old is None:
            conf.unlink(missing_ok=True)
        else:
            conf.write_text(old)
        return ToolResult(ok=False, summary=f"nginx config invalid: {test_proc.stderr}")

    run(_docker_exec(container, reload_cmd))
    return ToolResult(ok=True, summary="nginx reloaded")
