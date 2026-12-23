from pathlib import Path
import io
import zipfile

from fastapi.testclient import TestClient

from harness.app.agent import TurnResult
from harness.app.config import Config
from harness.app.events import make_event
from harness.app.main import _build_tool_registry, _default_run, create_app
from harness.app.session import Session, load_session, save_session
from harness.app.tools.base import ToolResult


def make_config(tmp_path) -> Config:
    ws = tmp_path / "workspace"
    site = ws / "site"
    return Config(
        deepseek_api_key="",
        deepseek_base_url="https://api.deepseek.com",
        deepseek_model="deepseek-chat",
        workspace_dir=str(ws),
        site_dir=str(site),
        assets_dir=str(ws / "assets"),
        frontend_dir=str(site / "app" / "frontend"),
        backend_dir=str(site / "app" / "backend"),
        db_init_dir=str(site / "app" / "db" / "init"),
        db_dsn="mysql+pymysql://site:site@mysql:3306/site",
        docker_network="site-net",
        backend_container="site-backend",
        backend_port=3000,
        nginx_container="nginx",
        nginx_conf_dir="/etc/nginx/conf.d/site",
        nginx_test_cmd="nginx -t",
        nginx_reload_cmd="nginx -s reload",
        use_external_nginx=False,
        use_external_mysql=False,
        max_user_messages=2,
    )


def test_health(tmp_path):
    client = TestClient(create_app(make_config(tmp_path)))
    assert client.get("/api/health").json() == {"ok": True}


def test_default_run_missing_command_returns_failure():
    # A missing binary must surface as a non-zero returncode, not raise,
    # so the tools report a ToolResult failure instead of killing the turn.
    proc = _default_run(["definitely-not-a-real-command-xyz"])
    assert proc.returncode != 0


def test_tool_registry_file_tools_accept_str_config(tmp_path):
    # config.site_dir is a str; the file tools must still work (they resolve it as Path).
    config = make_config(tmp_path)
    registry = _build_tool_registry(config, _default_run, on_output=lambda tool: lambda s, d: None)
    res = registry["list_dir"]({"path": "app"})
    assert res.ok is False  # path does not exist, but must not raise


def test_export_site(tmp_path):
    config = make_config(tmp_path)
    app_dir = Path(config.site_dir) / "app"
    (app_dir / "frontend" / "src").mkdir(parents=True)
    (app_dir / "frontend" / "src" / "App.tsx").write_text("x")

    client = TestClient(create_app(config))
    resp = client.get("/api/export")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/zip")
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    assert "frontend/src/App.tsx" in zf.namelist()


def test_export_no_site_returns_404(tmp_path):
    client = TestClient(create_app(make_config(tmp_path)))
    assert client.get("/api/export").status_code == 404


def test_get_session_returns_history(tmp_path):
    config = make_config(tmp_path)
    session_path = Path(config.workspace_dir) / ".harness" / "session.json"
    save_session(
        session_path,
        Session(messages=[{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}], assets=[]),
    )

    client = TestClient(create_app(config))
    resp = client.get("/api/session")
    assert resp.status_code == 200
    assert resp.json()["messages"] == [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]


def test_get_session_empty(tmp_path):
    client = TestClient(create_app(make_config(tmp_path)))
    resp = client.get("/api/session")
    assert resp.status_code == 200
    assert resp.json()["messages"] == []
    assert resp.json()["max_user_messages"] == 2


def test_chat_limit_reached(tmp_path):
    config = make_config(tmp_path)
    session_path = Path(config.workspace_dir) / ".harness" / "session.json"
    save_session(
        session_path,
        Session(
            messages=[
                {"role": "user", "content": "a"},
                {"role": "assistant", "content": "b"},
                {"role": "user", "content": "c"},
                {"role": "assistant", "content": "d"},
            ],
            assets=[],
        ),
    )
    client = TestClient(create_app(config))
    resp = client.post("/api/chat", json={"message": "hi"})
    assert resp.status_code == 429


def test_files_get_list_and_read(tmp_path):
    config = make_config(tmp_path)
    src = Path(config.frontend_dir) / "src"
    src.mkdir(parents=True)
    (src / "App.tsx").write_text("hello")

    client = TestClient(create_app(config))
    resp = client.get("/api/files", params={"path": "app/frontend/src"})
    assert resp.status_code == 200
    assert [e["name"] for e in resp.json()["entries"]] == ["App.tsx"]

    resp = client.get("/api/files", params={"path": "app/frontend/src/App.tsx"})
    assert resp.json() == {"content": "hello"}


def test_files_put_triggers_build(tmp_path):
    calls = []

    def fake_build():
        calls.append("build_frontend")
        return ToolResult(ok=True, summary="built")

    triggers = {
        "build_frontend": fake_build,
        "build_restart_backend": lambda: ToolResult(ok=True, summary="x"),
        "run_init_sql": lambda: ToolResult(ok=True, summary="x"),
    }
    client = TestClient(create_app(make_config(tmp_path), triggers=triggers))
    resp = client.put("/api/files", json={"path": "app/frontend/src/App.tsx", "content": "x"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["triggered"] == "build_frontend"
    assert calls == ["build_frontend"]


def test_assets_upload(tmp_path):
    config = make_config(tmp_path)
    client = TestClient(create_app(config))
    resp = client.post("/api/assets", files={"file": ("logo.png", b"PNGDATA", "image/png")})
    assert resp.status_code == 200
    assert resp.json()["path"] == "/ztoms/assets/logo.png"
    assert (Path(config.assets_dir) / "logo.png").read_bytes() == b"PNGDATA"
    session = load_session(Path(config.workspace_dir) / ".harness" / "session.json")
    assert session.assets == ["/ztoms/assets/logo.png"]


def test_chat_streams_sse(tmp_path):
    config = make_config(tmp_path)

    def fake_agent(turn_id, messages, emit):
        emit(make_event(turn_id, "text_delta", content="Hi"))
        emit(make_event(turn_id, "status", stage="done"))
        emit(make_event(turn_id, "done", files_changed=[], summary="Hi"))
        return TurnResult(files_changed=[], summary="Hi")

    client = TestClient(create_app(config, agent=fake_agent))
    with client.stream("POST", "/api/chat", json={"message": "hello"}) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
    assert body.startswith("data: ")
    assert '"type": "done"' in body
    session = load_session(Path(config.workspace_dir) / ".harness" / "session.json")
    assert session.messages[-1] == {"role": "assistant", "content": "Hi"}
