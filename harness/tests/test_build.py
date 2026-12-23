from harness.app.tools.build import build_backend, build_frontend, health_probe, restart_backend


class _Proc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_build_frontend_command(tmp_path):
    calls = []

    def fake_run(cmd, cwd=None):
        calls.append((cmd, cwd))
        return _Proc(returncode=0)

    res = build_frontend(tmp_path, fake_run, on_output=lambda s, d: None)
    assert res.ok is True
    assert calls[0] == (["npm", "install"], str(tmp_path))
    assert calls[1] == (["npm", "run", "build"], str(tmp_path))


def test_build_failure():
    def fake_run(cmd, cwd=None):
        return _Proc(returncode=1, stderr="npm ERR! failed")

    outputs = []
    res = build_frontend("/tmp/frontend", fake_run, on_output=lambda s, d: outputs.append((s, d)))
    assert res.ok is False
    assert ("stderr", "npm ERR! failed") in outputs


def test_build_backend_command(tmp_path):
    calls = []

    def fake_run(cmd, cwd=None):
        calls.append(cmd)
        return _Proc(returncode=0)

    res = build_backend(tmp_path, "site-backend:latest", fake_run, on_output=lambda s, d: None)
    assert res.ok is True
    assert calls == [["docker", "build", "-t", "site-backend:latest", str(tmp_path)]]


def test_restart_backend_command():
    calls = []

    def fake_run(cmd, cwd=None):
        calls.append(cmd)
        return _Proc(returncode=0)

    res = restart_backend(
        "site-backend",
        "site-backend:latest",
        "site-net",
        3000,
        {"DB_DSN": "mysql://x", "PORT": "3000"},
        fake_run,
        on_output=lambda s, d: None,
    )
    assert res.ok is True
    assert calls[0] == ["docker", "rm", "-f", "site-backend"]
    run_cmd = calls[1]
    assert "--name" in run_cmd and "site-backend" in run_cmd
    assert "--network" in run_cmd and "site-net" in run_cmd
    assert "-p" in run_cmd and "3000:3000" in run_cmd
    assert "--restart" in run_cmd and "unless-stopped" in run_cmd
    assert "DB_DSN=mysql://x" in run_cmd
    assert "PORT=3000" in run_cmd
    assert "site-backend:latest" in run_cmd


def test_health_probe_ok(monkeypatch):
    class FakeResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=None: FakeResp())
    assert health_probe("http://localhost:3000/health").ok is True


def test_health_probe_unhealthy(monkeypatch):
    class FakeResp:
        status = 500

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout=None: FakeResp())
    assert health_probe("http://localhost:3000/health").ok is False


def test_health_probe_rejects_unallowed_host():
    res = health_probe("http://169.254.169.254/latest/meta-data/")
    assert res.ok is False
    assert "not allowed" in res.summary
