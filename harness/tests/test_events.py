import json

from harness.app.events import make_event, to_sse


def test_text_delta_serializes():
    assert to_sse(make_event("t1", "text_delta", content="hi")) == (
        'data: {"type": "text_delta", "turn_id": "t1", "content": "hi"}\n\n'
    )


def test_done_serializes():
    line = to_sse(make_event("t1", "done", files_changed=["a", "b"], summary="ok"))
    assert line.startswith("data: ")
    payload = json.loads(line[len("data: "):].strip())
    assert payload["type"] == "done"
    assert payload["turn_id"] == "t1"
    assert payload["files_changed"] == ["a", "b"]
    assert payload["summary"] == "ok"
