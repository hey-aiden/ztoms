"""Configuration loaded from environment variables (spec §12)."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _as_bool(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Config:
    deepseek_api_key: str
    deepseek_base_url: str
    deepseek_model: str
    workspace_dir: str
    site_dir: str
    assets_dir: str
    frontend_dir: str
    backend_dir: str
    db_init_dir: str
    db_dsn: str
    docker_network: str
    backend_container: str
    backend_port: int
    nginx_container: str
    nginx_conf_dir: str
    nginx_test_cmd: str
    nginx_reload_cmd: str
    use_external_nginx: bool
    use_external_mysql: bool
    max_user_messages: int


def load_config() -> Config:
    env = os.environ
    site_dir = env.get("SITE_DIR", "/workspace/site")
    return Config(
        deepseek_api_key=env.get("DEEPSEEK_API_KEY", ""),
        deepseek_base_url=env.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        deepseek_model=env.get("DEEPSEEK_MODEL", "deepseek-chat"),
        workspace_dir=env.get("WORKSPACE_DIR", "/workspace"),
        site_dir=site_dir,
        assets_dir=env.get("ASSETS_DIR", "/workspace/assets"),
        frontend_dir=env.get("FRONTEND_DIR", f"{site_dir}/app/frontend"),
        backend_dir=env.get("BACKEND_DIR", f"{site_dir}/app/backend"),
        db_init_dir=env.get("DB_INIT_DIR", f"{site_dir}/app/db/init"),
        db_dsn=env.get("DB_DSN", "mysql+pymysql://site:site@mysql:3306/site"),
        docker_network=env.get("DOCKER_NETWORK", "site-net"),
        backend_container=env.get("BACKEND_CONTAINER", "site-backend"),
        backend_port=int(env.get("BACKEND_PORT", "3000")),
        nginx_container=env.get("NGINX_CONTAINER", "nginx"),
        nginx_conf_dir=env.get("NGINX_CONF_DIR", "/etc/nginx/conf.d/site"),
        nginx_test_cmd=env.get("NGINX_TEST_CMD", "nginx -t"),
        nginx_reload_cmd=env.get("NGINX_RELOAD_CMD", "nginx -s reload"),
        use_external_nginx=_as_bool(env.get("USE_EXTERNAL_NGINX", "false")),
        use_external_mysql=_as_bool(env.get("USE_EXTERNAL_MYSQL", "false")),
        max_user_messages=int(env.get("MAX_USER_MESSAGES", "2")),
    )
