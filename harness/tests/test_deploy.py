from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _location_block(conf: str, prefix: str) -> str:
    for block in conf.split("location ")[1:]:
        if block.startswith(prefix):
            return block
    raise AssertionError(f"location {prefix} not found")


def test_api_location_preserves_prefix():
    conf = (REPO_ROOT / "deploy" / "nginx" / "base.conf.template").read_text()
    block = _location_block(conf, "/api/ ")
    # No trailing slash: /api/chat must reach harness:8000/api/chat, not /chat.
    assert "proxy_pass http://harness:8000;" in block
    assert "proxy_pass http://harness:8000/;" not in block


def test_preview_api_location_strips_prefix():
    conf = (REPO_ROOT / "deploy" / "nginx" / "conf.d" / "site" / "site.conf").read_text()
    block = _location_block(conf, "/preview/api/ ")
    # Trailing slash: /preview/api/hello must reach backend :3000/api/hello.
    assert "proxy_pass http://site-backend:3000/api/;" in block
