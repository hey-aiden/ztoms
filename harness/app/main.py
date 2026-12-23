"""FastAPI app: chat SSE, files, assets, health."""
from __future__ import annotations

import queue
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Callable

from fastapi import FastAPI, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse

from harness.app.agent import TurnResult, build_system_prompt, run_agent_turn
from harness.app.config import Config, load_config
from harness.app.deepseek import DeepSeekAgentClient, make_client
from harness.app.events import Event, make_event, to_sse
from harness.app.export import zip_dir
from harness.app.session import load_session, save_session
from harness.app.tools.base import ToolResult, safe_resolve, save_trigger_for
from harness.app.tools.build import build_backend, build_frontend, health_probe, restart_backend
from harness.app.tools.files import list_dir, read_file, write_file
from harness.app.tools.nginx import write_nginx_config
from harness.app.tools.sql import run_sql

BACKEND_IMAGE = "site-backend:latest"


def _default_run(cmd, cwd=None):
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd, 127, stdout="", stderr=f"command not found: {cmd[0]}")


def _session_path(config: Config) -> Path:
    return Path(config.workspace_dir) / ".harness" / "session.json"


def _build_triggers(config: Config, run) -> dict[str, Callable[[], ToolResult]]:
    def do_build_frontend():
        return build_frontend(config.frontend_dir, run)

    def do_build_restart_backend():
        r = build_backend(config.backend_dir, BACKEND_IMAGE, run)
        if not r.ok:
            return r
        return restart_backend(
            config.backend_container,
            BACKEND_IMAGE,
            config.docker_network,
            config.backend_port,
            {"DB_DSN": config.db_dsn},
            run,
        )

    def do_run_init_sql():
        init_dir = Path(config.db_init_dir)
        if not init_dir.is_dir():
            return ToolResult(ok=True, summary="no init SQL")
        for f in sorted(init_dir.glob("*.sql")):
            r = run_sql(config.db_dsn, f.read_text(), run)
            if not r.ok:
                return r
        return ToolResult(ok=True, summary="init SQL applied")

    return {
        "build_frontend": do_build_frontend,
        "build_restart_backend": do_build_restart_backend,
        "run_init_sql": do_run_init_sql,
    }


def _build_tool_registry(config: Config, run, on_output) -> dict:
    def files_list(args):
        return list_dir(Path(config.site_dir), args.get("path", ""))

    def files_read(args):
        return read_file(Path(config.site_dir), args["path"])

    def files_write(args):
        return write_file(Path(config.site_dir), args["path"], args["content"])

    def sql(args):
        return run_sql(config.db_dsn, args["sql"], run)

    def nginx(args):
        return write_nginx_config(
            args["snippet"],
            conf_dir=Path(config.nginx_conf_dir),
            container=config.nginx_container,
            test_cmd=config.nginx_test_cmd,
            reload_cmd=config.nginx_reload_cmd,
            run=run,
        )

    def build_fe(args):
        return build_frontend(config.frontend_dir, run, on_output=on_output("build_frontend"))

    def build_be(args):
        return build_backend(config.backend_dir, BACKEND_IMAGE, run, on_output=on_output("build_backend"))

    def restart_be(args):
        return restart_backend(
            config.backend_container,
            BACKEND_IMAGE,
            config.docker_network,
            config.backend_port,
            {"DB_DSN": config.db_dsn},
            run,
            on_output=on_output("restart_backend"),
        )

    def probe(args):
        return health_probe(args["base_url"])

    return {
        "list_dir": files_list,
        "read_file": files_read,
        "write_file": files_write,
        "run_sql": sql,
        "write_nginx_config": nginx,
        "build_frontend": build_fe,
        "build_backend": build_be,
        "restart_backend": restart_be,
        "health_probe": probe,
    }


def _tool_schemas() -> list[dict]:
    def fn(name, description, properties, required):
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {"type": "object", "properties": properties, "required": required},
            },
        }

    return [
        fn("list_dir", "List a directory under the site workspace.", {"path": {"type": "string"}}, ["path"]),
        fn("read_file", "Read a file under the site workspace.", {"path": {"type": "string"}}, ["path"]),
        fn("write_file", "Write/overwrite a file under the site workspace.", {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
        fn("run_sql", "Run idempotent SQL against the site database.", {"sql": {"type": "string"}}, ["sql"]),
        fn("write_nginx_config", "Write additional custom nginx location blocks (included in the base server block) and reload; rolls back on validation failure. The standard /ztoms/preview/ static route and /ztoms/preview/api/ backend proxy are already configured — only write extra locations if the site needs them (e.g. custom proxying or redirects).", {"snippet": {"type": "string"}}, ["snippet"]),
        fn("build_frontend", "Build the frontend (npm install && npm run build).", {}, []),
        fn("build_backend", "Build the backend Docker image.", {}, []),
        fn("restart_backend", "Restart the backend container.", {}, []),
        fn("health_probe", "Probe the generated site health.", {"base_url": {"type": "string"}}, ["base_url"]),
    ]


def _make_agent(config: Config, run):
    schemas = _tool_schemas()
    client = None

    def _client():
        nonlocal client
        if client is None:
            client = DeepSeekAgentClient(make_client(config), config.deepseek_model)
        return client

    def agent(turn_id: str, messages: list[dict], emit: Callable[[Event], None]) -> TurnResult:
        def on_output(tool_name):
            def cb(stream, data):
                emit(make_event(turn_id, "command_output", tool=tool_name, stream=stream, data=data))

            return cb

        registry = _build_tool_registry(config, run, on_output)
        return run_agent_turn(turn_id, _client(), messages, schemas, emit, registry)

    return agent


def create_app(config: Config, *, agent=None, triggers=None) -> FastAPI:
    run = _default_run
    if agent is None:
        agent = _make_agent(config, run)
    if triggers is None:
        triggers = _build_triggers(config, run)

    app = FastAPI()

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/export")
    def export_site():
        app_dir = Path(config.site_dir) / "app"
        if not app_dir.is_dir():
            return JSONResponse({"error": "no site generated"}, status_code=404)
        return Response(
            content=zip_dir(app_dir),
            media_type="application/zip",
            headers={"Content-Disposition": 'attachment; filename="site.zip"'},
        )

    @app.get("/api/session")
    def get_session():
        session = load_session(_session_path(config))
        return {
            "messages": session.messages,
            "assets": session.assets,
            "max_user_messages": config.max_user_messages,
        }

    @app.get("/api/files")
    def get_file(path: str = ""):
        site = Path(config.site_dir)
        try:
            target = safe_resolve(site, path)
        except ValueError:
            return JSONResponse({"error": "path escapes workspace"}, status_code=400)
        if target.is_dir():
            res = list_dir(site, path)
        elif target.is_file():
            res = read_file(site, path)
        else:
            return JSONResponse({"error": "not found"}, status_code=404)
        if not res.ok:
            return JSONResponse({"error": res.summary}, status_code=400)
        return res.data

    @app.put("/api/files")
    def put_file(payload: dict):
        path = payload.get("path", "")
        content = payload.get("content", "")
        try:
            res = write_file(Path(config.site_dir), path, content)
        except ValueError:
            return JSONResponse({"error": "path escapes workspace"}, status_code=400)
        if not res.ok:
            return {"ok": False, "triggered": None, "message": res.summary}
        trigger = save_trigger_for(path)
        if not trigger:
            return {"ok": True, "triggered": None, "message": res.summary}
        fn = triggers.get(trigger)
        if fn is None:
            return {"ok": True, "triggered": trigger, "message": res.summary}
        tr = fn()
        return {"ok": tr.ok, "triggered": trigger, "message": tr.summary}

    @app.post("/api/assets")
    async def upload_asset(file: UploadFile):
        assets_dir = Path(config.assets_dir)
        assets_dir.mkdir(parents=True, exist_ok=True)
        name = Path(file.filename).name
        dest = assets_dir / name
        dest.write_bytes(await file.read())
        public_path = f"/ztoms/assets/{name}"
        session_path = _session_path(config)
        session = load_session(session_path)
        if public_path not in session.assets:
            session.assets = session.assets + [public_path]
            save_session(session_path, session)
        return {"path": public_path}

    @app.post("/api/chat")
    def chat(payload: dict):
        message = payload.get("message", "")
        session_path = _session_path(config)
        session = load_session(session_path)
        user_count = sum(1 for m in session.messages if m.get("role") == "user")
        if user_count >= config.max_user_messages:
            return JSONResponse(
                {"error": f"demo input limit reached ({config.max_user_messages})"},
                status_code=429,
            )
        agent_messages = (
            [{"role": "system", "content": build_system_prompt(session.assets)}]
            + list(session.messages)
            + [{"role": "user", "content": message}]
        )
        turn_id = uuid.uuid4().hex
        q: queue.Queue = queue.Queue()

        def run_turn():
            try:
                result = agent(turn_id, agent_messages, lambda e: q.put(to_sse(e)))
                session.messages = list(session.messages) + [
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": result.summary},
                ]
                save_session(session_path, session)
            except Exception as exc:  # noqa: BLE001 — surface to client
                q.put(to_sse(make_event(turn_id, "error", message=str(exc))))
            finally:
                q.put(None)

        threading.Thread(target=run_turn, daemon=True).start()

        def gen():
            while True:
                item = q.get()
                if item is None:
                    break
                yield item

        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


app = create_app(load_config())
