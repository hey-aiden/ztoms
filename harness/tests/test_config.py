from harness.app.config import load_config


def test_config_defaults(monkeypatch):
    for var in ("DEEPSEEK_MODEL", "BACKEND_PORT", "NGINX_TEST_CMD", "WORKSPACE_DIR"):
        monkeypatch.delenv(var, raising=False)
    cfg = load_config()
    assert cfg.deepseek_model == "deepseek-chat"
    assert cfg.backend_port == 3000
    assert cfg.nginx_test_cmd == "nginx -t"
    assert cfg.workspace_dir == "/workspace"


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-chat")
    monkeypatch.setenv("DB_DSN", "mysql+pymysql://site:site@mysql:3306/site")
    monkeypatch.setenv("BACKEND_PORT", "4000")
    cfg = load_config()
    assert cfg.deepseek_model == "deepseek-chat"
    assert cfg.db_dsn == "mysql+pymysql://site:site@mysql:3306/site"
    assert cfg.backend_port == 4000
