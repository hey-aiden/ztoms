from harness.app.session import Session, load_session, save_session


def test_load_missing_returns_empty(tmp_path):
    s = load_session(tmp_path / "nope" / "session.json")
    assert s == Session([], [])


def test_roundtrip(tmp_path):
    path = tmp_path / "session.json"
    s = Session(messages=[{"role": "user", "content": "hi"}], assets=["/assets/a.png"])
    save_session(path, s)
    assert load_session(path) == s


def test_overwrite(tmp_path):
    path = tmp_path / "session.json"
    save_session(path, Session(messages=[{"role": "user", "content": "first"}], assets=[]))
    save_session(path, Session(messages=[{"role": "user", "content": "second"}], assets=["/assets/b.png"]))
    loaded = load_session(path)
    assert loaded.messages == [{"role": "user", "content": "second"}]
    assert loaded.assets == ["/assets/b.png"]
