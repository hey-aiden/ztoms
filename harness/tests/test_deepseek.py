from types import SimpleNamespace

from harness.app.deepseek import accumulate_chunks


def test_accumulate_text_and_tool_calls():
    deltas = [
        SimpleNamespace(content="Hello ", tool_calls=None),
        SimpleNamespace(content="world", tool_calls=None),
        SimpleNamespace(
            content=None,
            tool_calls=[
                SimpleNamespace(
                    index=0,
                    id="call_1",
                    function=SimpleNamespace(name="write_file", arguments='{"path": "a"}'),
                )
            ],
        ),
    ]
    chunks = list(accumulate_chunks(deltas))
    assert chunks[0].content == "Hello "
    assert chunks[1].content == "world"
    assert chunks[2].tool_calls == [{"id": "call_1", "name": "write_file", "arguments": {"path": "a"}}]


def test_accumulate_incremental_arguments():
    deltas = [
        SimpleNamespace(
            content=None,
            tool_calls=[
                SimpleNamespace(
                    index=0,
                    id="call_1",
                    function=SimpleNamespace(name="write_file", arguments='{"pa'),
                )
            ],
        ),
        SimpleNamespace(
            content=None,
            tool_calls=[
                SimpleNamespace(
                    index=0,
                    id=None,
                    function=SimpleNamespace(name="", arguments='th": "a"}'),
                )
            ],
        ),
    ]
    chunks = list(accumulate_chunks(deltas))
    assert chunks[0].tool_calls[0]["arguments"] == {"path": "a"}
