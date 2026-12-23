import pytest

from harness.app.tools.base import safe_resolve, save_trigger_for
from harness.app.tools.files import list_dir, read_file, write_file


def test_safe_resolve_rejects_escape(tmp_path):
    with pytest.raises(ValueError):
        safe_resolve(tmp_path, "../etc/passwd")


def test_safe_resolve_treats_absolute_as_workspace_relative(tmp_path):
    # 模型会用 "/" 表示工作区根、"/app" 表示子目录
    assert safe_resolve(tmp_path, "/") == tmp_path.resolve()
    assert safe_resolve(tmp_path, "/app") == (tmp_path / "app").resolve()


def test_save_trigger_mapping():
    assert save_trigger_for("app/frontend/src/App.tsx") == "build_frontend"
    assert save_trigger_for("app/backend/src/index.js") == "build_restart_backend"
    assert save_trigger_for("app/db/init/001.sql") == "run_init_sql"
    assert save_trigger_for("app/other/x.txt") is None


def test_write_read_roundtrip(tmp_path):
    write_file(tmp_path, "app/frontend/src/App.tsx", "hello")
    res = read_file(tmp_path, "app/frontend/src/App.tsx")
    assert res.ok is True
    assert res.data["content"] == "hello"


def test_write_status_created_then_modified(tmp_path):
    r1 = write_file(tmp_path, "app/a.txt", "1")
    assert r1.data["status"] == "created"
    r2 = write_file(tmp_path, "app/a.txt", "2")
    assert r2.data["status"] == "modified"


def test_list_dir(tmp_path):
    write_file(tmp_path, "app/frontend/src/App.tsx", "x")
    write_file(tmp_path, "app/frontend/src/util.ts", "y")
    res = list_dir(tmp_path, "app/frontend/src")
    assert res.ok is True
    names = {e["name"] for e in res.data["entries"]}
    assert names == {"App.tsx", "util.ts"}
    for e in res.data["entries"]:
        assert e["type"] == "file"
        assert e["path"].endswith(e["name"])
