# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

单机 Demo 级 AI 建站应用：对话生成站点（前端 + Node/Express 后端 + MySQL 初始化）→ 落盘/建表/配 Nginx → Monaco 编辑保存触发构建 → iframe 预览。三块组成：

- `harness/` — Python 3.11 + FastAPI。DeepSeek（OpenAI 兼容）function-calling + SSE 流式 + 受限工具集。
- `workbench/` — TS + React 18 + Vite + Monaco。聊天 / 文件树+编辑器 / 素材上传 / iframe 预览。
- `deploy/` — docker-compose + Nginx 统一反代 + 生成站点模板 + 占位依赖。

设计见 `docs/superpowers/specs/2026-12-23-ai-site-builder-design.md`，分步实现见 `docs/superpowers/plans/2026-12-23-ai-site-builder.md`，部署与冒烟见 `deploy/README.md`。

## 常用命令

### Harness（Python）
```bash
python3 -m venv harness/.venv && harness/.venv/bin/pip install -r harness/requirements.txt  # 首次
harness/.venv/bin/pytest harness/tests -q                              # 全部测试
harness/.venv/bin/pytest harness/tests/test_config.py -v               # 单个文件
harness/.venv/bin/uvicorn harness.app.main:app --reload                # 本地起服务（默认 8000）
```

### Workbench（Node）
```bash
cd workbench && npm install                                           # 首次
cd workbench && npx vitest run                                        # 全部测试
cd workbench && npx vitest run src/api.test.ts                        # 单个文件
cd workbench && npx tsc --noEmit                                      # 类型检查
cd workbench && npm run dev                                           # Vite dev server
```

### Deploy
```bash
cd deploy && docker compose config                                    # 校验 compose
cd deploy && docker compose --profile local-deps up --build           # 起本地占位全栈（需 Docker daemon）
```

## 架构要点

**Harness ↔ Workbench 的唯一契约是 HTTP/SSE**：工作台调 `POST /api/chat`（SSE 流，事件统一 `data: {"type":..., "turn_id":...}\n\n`）、`GET/PUT /api/files`、`POST /api/assets`、`GET /api/health`。事件类型定义在 `workbench/src/types.ts`（`SseEvent` 每个变体都带 `turn_id`）。

**受限工具与依赖注入**：模型没有任意 shell。所有外部命令经 `run(cmd, cwd=None)` 注入（`harness/app/main.py:_default_run`），工具（`harness/app/tools/`）把 `run` / `on_output` 当参数，便于单测 mock。工具面：文件读写/列目录（路径经 `safe_resolve` 限制在 workspace 内）、幂等 SQL（`is_allowed_sql` 白名单禁 `DROP/DELETE/TRUNCATE`）、写 Nginx 片段+校验重载（失败回滚）、前端构建 / 后端构建重启 / 健康探针（host 白名单）。

**Agent 循环**（`harness/app/agent.py`）：`run_agent_turn(turn_id, client, messages, tools, emit, tool_registry)` 循环调用 DeepSeek，把工具结果以 `role=tool` 回喂（`json.dumps(result.data)`）。DeepSeek 流式 tool_calls 的增量累积在 `harness/app/deepseek.py:accumulate_chunks`。

**保存→触发映射**（`harness/app/tools/base.py:save_trigger_for`）：`app/frontend/**`→`build_frontend`、`app/backend/**`→`build_restart_backend`、`app/db/init/**`→`run_init_sql`；`PUT /api/files` 据此同步触发。

**生成站点约定**：产物落盘共享卷 `/workspace/site/app/{frontend,backend,db/init}`；前端 Vite `base:'/preview/'` 输出 `dist/`，后端 Node/Express 监听 3000（`/health` + `/api/*`），db init 为幂等 SQL。Nginx 统一反代：`/`→workbench、`/api/`→harness（`proxy_buffering off`）、`/preview/`→dist（`try_files` SPA 回退）、`/preview/api/`→`site-backend:3000/api/`（尾斜杠剥离前缀）、`/assets/`→素材。

**占位 / 降级**：Nginx/MySQL 以占位 service 挂 `profiles: ["local-deps"]`；`USE_EXTERNAL_*` 决定用本地占位还是外部实例（`.env.example`）。外部连接/网络/重载命令全走环境变量（`DB_DSN` / `DOCKER_NETWORK` / `NGINX_*`）。

## 测试约定

- Harness 用 pytest，`pytest.ini` 在仓库根（`pythonpath = .`），测试通过注入 `run` / `agent` / `triggers` 的 fake 来隔离，不打真实网络/子进程。
- Workbench 用 Vitest（jsdom），`src/setupTests.ts` 注册 jest-dom matchers 和 `afterEach(cleanup)`；Monaco 组件测试用 `vi.mock("@monaco-editor/react")` 替换为 textarea。

## 注意

- `DEEPSEEK_API_KEY` 为空时聊天会返回 SSE `error` 事件，`/api/health` 不受影响。
- 端到端（真实 DeepSeek 调用 + 动态起 `site-backend` + Nginx 校验重载）需要 Docker daemon 运行。
- `harness/app/main.py` 底部 `app = create_app(load_config())` 供 uvicorn 使用；DeepSeek client 惰性构造（首次 chat 才建），故 import 无副作用。
