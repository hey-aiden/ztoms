from harness.app.tools.nginx import write_nginx_config


class _Proc:
    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = stderr


def test_success_writes_and_reloads(tmp_path):
    conf_dir = tmp_path
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        return _Proc(returncode=0)

    res = write_nginx_config(
        "location /preview/ { }",
        conf_dir=conf_dir,
        container="nginx",
        test_cmd="nginx -t",
        reload_cmd="nginx -s reload",
        run=fake_run,
    )
    assert res.ok is True
    assert (conf_dir / "site-generated.conf").read_text() == "location /preview/ { }"
    assert calls == [
        ["docker", "exec", "nginx", "nginx", "-t"],
        ["docker", "exec", "nginx", "nginx", "-s", "reload"],
    ]


def test_rollback_on_validate_fail(tmp_path):
    conf_dir = tmp_path
    old = "location /preview/ { old }"
    (conf_dir / "site-generated.conf").write_text(old)

    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        return _Proc(returncode=1, stderr="nginx: [emerg] invalid config")

    res = write_nginx_config(
        "location /preview/ { bad }",
        conf_dir=conf_dir,
        container="nginx",
        test_cmd="nginx -t",
        reload_cmd="nginx -s reload",
        run=fake_run,
    )
    assert res.ok is False
    assert "invalid config" in res.summary
    assert (conf_dir / "site-generated.conf").read_text() == old
    assert calls == [["docker", "exec", "nginx", "nginx", "-t"]]
