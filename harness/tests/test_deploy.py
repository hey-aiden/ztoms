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
    # No trailing slash: /api/chat must reach harness:8002/api/chat, not /chat.
    assert "proxy_pass http://harness:8002;" in block
    assert "proxy_pass http://harness:8002/;" not in block


def test_resolver_configured_for_dynamic_upstreams():
    conf = (REPO_ROOT / "deploy" / "nginx" / "base.conf.template").read_text()
    # Docker embedded DNS so dynamic upstreams (site-backend) resolve at request time.
    assert "resolver 127.0.0.11" in conf


def test_preview_api_resolves_backend_at_request_time():
    conf = (REPO_ROOT / "deploy" / "nginx" / "conf.d" / "site" / "site.conf").read_text()
    block = _location_block(conf, "/preview/api/ ")
    # site-backend is dynamically spawned; resolve it lazily via a variable,
    # not a static proxy_pass (which nginx resolves at startup and fails on).
    assert "set $backend http://site-backend:3000;" in block
    assert "proxy_pass $backend;" in block
    assert "proxy_pass http://site-backend:3000" not in block
