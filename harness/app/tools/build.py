"""Build/restart/probe tools for the generated site."""
from __future__ import annotations

import urllib.request
from urllib.parse import urlparse

from harness.app.tools.base import ToolResult

_ALLOWED_PROBE_HOSTS = {"site-backend", "nginx", "localhost", "127.0.0.1"}


def _emit(proc, on_output):
    if on_output is None:
        return
    if getattr(proc, "stdout", None):
        on_output("stdout", proc.stdout)
    if getattr(proc, "stderr", None):
        on_output("stderr", proc.stderr)


def build_frontend(frontend_dir, run, on_output=None) -> ToolResult:
    for args in (["npm", "install"], ["npm", "run", "build"]):
        proc = run(args, cwd=str(frontend_dir))
        _emit(proc, on_output)
        if proc.returncode != 0:
            return ToolResult(ok=False, summary=f"{' '.join(args)} failed")
    return ToolResult(ok=True, summary="frontend built")


def build_backend(backend_dir, image, run, on_output=None) -> ToolResult:
    proc = run(["docker", "build", "-t", image, str(backend_dir)])
    _emit(proc, on_output)
    if proc.returncode != 0:
        return ToolResult(ok=False, summary="backend build failed")
    return ToolResult(ok=True, summary="backend image built")


def restart_backend(container, image, network, port, env, run, on_output=None) -> ToolResult:
    run(["docker", "rm", "-f", container])
    cmd = [
        "docker",
        "run",
        "-d",
        "--name",
        container,
        "--network",
        network,
        "-p",
        f"{port}:3000",
        "--restart",
        "unless-stopped",
    ]
    for k, v in env.items():
        cmd += ["--env", f"{k}={v}"]
    cmd.append(image)
    proc = run(cmd)
    _emit(proc, on_output)
    if proc.returncode != 0:
        return ToolResult(ok=False, summary="backend restart failed")
    return ToolResult(ok=True, summary="backend restarted")


def health_probe(base_url: str) -> ToolResult:
    host = urlparse(base_url).hostname or ""
    if host not in _ALLOWED_PROBE_HOSTS:
        return ToolResult(ok=False, summary=f"probe host not allowed: {host}")
    try:
        with urllib.request.urlopen(base_url, timeout=5) as resp:
            if resp.status == 200:
                return ToolResult(ok=True, summary="healthy")
            return ToolResult(ok=False, summary=f"unhealthy: HTTP {resp.status}")
    except Exception as exc:  # noqa: BLE001 — probe must never raise
        return ToolResult(ok=False, summary=f"probe failed: {exc}")
