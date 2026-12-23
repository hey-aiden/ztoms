from harness.app.tools.sql import is_allowed_sql, run_sql


class _Proc:
    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = stderr


def test_is_allowed_sql_allowed():
    assert is_allowed_sql("CREATE TABLE IF NOT EXISTS t(id INT)") is True


def test_is_allowed_sql_forbidden():
    assert is_allowed_sql("DROP TABLE t") is False
    assert is_allowed_sql("DELETE FROM t") is False
    assert is_allowed_sql("TRUNCATE t") is False


def test_run_sql_passes_dsn_and_sql():
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        return _Proc(returncode=0)

    dsn = "mysql+pymysql://site:site@mysql:3306/site"
    res = run_sql(dsn, "CREATE TABLE IF NOT EXISTS t(id INT)", fake_run)
    assert res.ok is True
    (cmd,) = calls
    assert "--execute" in cmd
    assert cmd[cmd.index("--execute") + 1] == "CREATE TABLE IF NOT EXISTS t(id INT)"
    assert "--host=mysql" in cmd
    assert "--user=site" in cmd
    assert "--password=site" in cmd
    assert "--skip-ssl" in cmd


def test_run_sql_rejects_forbidden_without_running():
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        return _Proc()

    res = run_sql("mysql+pymysql://site:site@mysql:3306/site", "DROP TABLE t", fake_run)
    assert res.ok is False
    assert calls == []
