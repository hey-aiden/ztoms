# AI 建站应用（单机 Demo）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 跑通一个单机 Demo 级 AI 建站闭环：对话生成站点（前端 + 独立 Node/Express 后端 + MySQL 初始化）→ 落盘/建表/配 Nginx → Monaco 编辑保存触发构建重启 → iframe 预览。

**Architecture:** 三块：Python/FastAPI 的 Agent Harness（DeepSeek function calling + SSE + 受限工具）、TS/React/Vite/Monaco 的 Web 工作台、Docker Compose 编排 + 占位 Nginx/MySQL + 生成站点模板。Harness 与工作台之间只有一条契约：HTTP/SSE（见下）。三者分阶段实现，每阶段产出可独立测试的软件。

**Tech Stack:** Python 3.11 + FastAPI + uvicorn + `openai` SDK（指向 DeepSeek）+ pytest；Node 20 + Vite 5 + React 18 + `@monaco-editor/react` + Vitest + @testing-library/react；Docker Compose + nginx + mysql。

**Spec:** `docs/superpowers/specs/2026-12-23-ai-site-builder-design.md`

## 全局约束（Global Constraints）

- Harness 依赖注入一个 `run(cmd: list[str]) -> CompletedProcess`（`subprocess` 的薄封装）作为**唯一**执行外部命令的通道；工具不得自行 `import subprocess` 直调。这让 Nginx/构建工具可被单测 mock。
- 所有文件/目录工具必须经 `safe_resolve`，越出 `/workspace` 即抛 `ValueError`（路径穿越是硬失败）。
- `run_sql` 只连 `DB_DSN` 指定的站点库，且语句先经 `is_allowed_sql` 白名单（禁 `DROP/DELETE/TRUNCATE`，要求 `CREATE/ALTER/INSERT/UPDATE/SELECT` 前缀）。
- 生成后端**只有** Node/Express 一个模板，固定监听 `3000`，提供 `/health` 与 `/api/*`。
- Nginx 路由骨架固定：`/`→工作台静态、`/api/`→harness:8000、`/preview/`→`frontend/dist`（`try_files ... /index.html`）、`/preview/api/`→`site-backend:3000/api/`、`/assets/`→`/workspace/assets`。
- 会话持久化到 `/workspace/.harness/session.json`，结构 `{messages: [...], assets: [...]}`；同一工作区再次生成直接覆盖。
- 无鉴权、无多租户、无版本快照；Monaco 保存直接覆盖。
- 环境变量占位契约按 spec §12 逐字取值（`DB_DSN`、`DOCKER_NETWORK`、`NGINX_CONTAINER`、`NGINX_CONF_DIR`、`NGINX_TEST_CMD=nginx -t`、`NGINX_RELOAD_CMD=nginx -s reload`、`USE_EXTERNAL_NGINX/MYSQL` 等）。
- SSE 事件统一信封 `data: <json>\n\n`，每个事件含 `type` 与 `turn_id`。

## 契约（Harness ↔ Workbench 的唯一接缝）

SSE 事件 `type`（JSON 字段随类型变化）：

| type | 额外字段 |
|---|---|
| `text_delta` | `content` |
| `tool_call` | `tool`, `args` |
| `tool_result` | `tool`, `ok`, `summary` |
| `file_change` | `path`, `status`（`created`\|`modified`） |
| `command_output` | `tool`, `stream`（`stdout`\|`stderr`）, `data` |
| `status` | `stage`（`thinking`\|`running_tools`\|`done`） |
| `error` | `message`, `tool?` |
| `done` | `files_changed: string[]`, `summary` |

REST：

- `POST /api/chat` body `{message}` → `text/event-stream`（一个请求一条流，串行）
- `GET /api/files?path=<rel>` → 目录 `{entries:[{name,type,path}]}` / 文件 `{content}` / 404
- `PUT /api/files` body `{path, content}` → `{ok, triggered, message}`
- `POST /api/assets`（multipart）→ `{path:"/assets/<name>"}`
- `GET /api/health` → `{ok:true}`

## Review Focus

1. **路径穿越**：`read_file("../../etc/passwd")` 必须被拒，不得读 `/workspace` 之外 → Task 4 的 `test_safe_resolve_rejects_escape`。
2. **破坏性 SQL**：`run_sql("DROP TABLE users")` 在执行前被 `is_allowed_sql` 拦截 → Task 5 的 `test_is_allowed_sql_forbidden`。
3. **Nginx 校验失败回滚**：`nginx -t` 失败时恢复旧 `site.conf`、reload、返回 `ok=False` → Task 6 的 `test_rollback_on_validate_fail`。
4. **SPA 深链刷新**：`/preview/foo` 直接访问回退到 `index.html` → Task 15 验证 `try_files $uri $uri/ /index.html`。
5. **SSE 不被缓冲**：`/api/` 反代需 `proxy_buffering off` 且响应带 `X-Accel-Buffering: no`，否则聊天不流式 → Task 15 验证。

---

## Phase 1 — Agent Harness（Python/FastAPI）

### Task 1: Harness 脚手架 + 配置加载

**Files:**
- Create: `harness/requirements.txt`, `harness/Dockerfile`, `harness/app/__init__.py`, `harness/app/config.py`
- Test: `harness/tests/test_config.py`

**Interfaces:**
- Produces: `Config`（frozen dataclass，字段名与 spec §12 一致）+ `load_config() -> Config`（读 `os.environ`，缺省值取自 spec）。

- [ ] **Step 1: 写失败测试** — `test_config_defaults`：空环境时 `load_config()` 的 `deepseek_model=="deepseek-chat"`、`backend_port==3000`、`nginx_test_cmd=="nginx -t"`、`workspace_dir=="/workspace"`；`test_config_from_env`：设 `DEEPSEEK_MODEL=deepseek-chat`、`DB_DSN=...`、`BACKEND_PORT=4000` 后字段相应变化。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_config.py -v` → FAIL（`load_config` 未定义）。
- [ ] **Step 3: 实现 `load_config()` 与 `Config`** — 用 `os.environ.get(name, default)`，数值字段（`backend_port`）`int()` 转换；字段命名用蛇形（`backend_port`）映射大写环境变量。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_config.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add config loading from env`。

### Task 2: SSE 事件模型

**Files:**
- Create: `harness/app/events.py`
- Test: `harness/tests/test_events.py`

**Interfaces:**
- Produces: `@dataclass Event{type: str, data: dict}`、`make_event(turn_id, type, **data) -> Event`、`to_sse(event) -> str`。

- [ ] **Step 1: 写失败测试** — `test_text_delta_serializes`：`to_sse(make_event("t1","text_delta",content="hi"))` == `'data: {"type": "text_delta", "turn_id": "t1", "content": "hi"}\n\n'`；`test_done_serializes` 验证 `files_changed` 数组与 `summary` 都在 JSON 里且字段名正确。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_events.py -v` → FAIL。
- [ ] **Step 3: 实现** — `to_sse` 输出 `"data: " + json.dumps({"type": e.type, **e.data}, ensure_ascii=False) + "\n\n"`；`make_event` 把 `turn_id` 并入 `data`。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_events.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add SSE event serialization`。

### Task 3: 会话持久化

**Files:**
- Create: `harness/app/session.py`
- Test: `harness/tests/test_session.py`

**Interfaces:**
- Produces: `@dataclass Session{messages: list[dict], assets: list[str]}`、`load_session(path: Path) -> Session`、`save_session(path: Path, s: Session) -> None`。

- [ ] **Step 1: 写失败测试** — `test_load_missing_returns_empty`：不存在文件 → `Session([], [])`；`test_roundtrip`：`save_session` 后 `load_session` 得到相等对象；`test_overwrite`：保存两次，第二次内容覆盖第一次（读回的是最新）。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_session.py -v` → FAIL。
- [ ] **Step 3: 实现** — JSON 读写 `session.json`，`save` 先 `mkdir(parents=True)` 再原子写；`load` 对缺失文件返回空 `Session`。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_session.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add session persistence`。

### Task 4: 路径安全 + 文件工具 + 保存触发映射

**Files:**
- Create: `harness/app/tools/__init__.py`, `harness/app/tools/base.py`, `harness/app/tools/files.py`
- Test: `harness/tests/test_files.py`

**Interfaces:**
- Produces:
  - `@dataclass ToolResult{ok: bool, summary: str, data: Any = None}`（`base.py`）
  - `safe_resolve(workspace: Path, rel: str) -> Path`（越界抛 `ValueError`）
  - `save_trigger_for(rel: str) -> str | None`：前缀 `app/frontend/`→`"build_frontend"`、`app/backend/`→`"build_restart_backend"`、`app/db/init/`→`"run_init_sql"`、其余→`None`
  - `list_dir(workspace, rel) -> ToolResult`、`read_file(workspace, rel) -> ToolResult`、`write_file(workspace, rel, content) -> ToolResult`

- [ ] **Step 1: 写失败测试** — `test_safe_resolve_rejects_escape`：`safe_resolve(ws, "../etc/passwd")` 抛 `ValueError`；`test_save_trigger_mapping`：三组路径映射正确、未知路径返回 `None`；`test_write_read_roundtrip`：写入再读出相等；`test_list_dir` 返回条目含 `name/type/path`。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_files.py -v` → FAIL。
- [ ] **Step 3: 实现** — `safe_resolve` 用 `(workspace / rel).resolve()` 后校验 `is_relative_to(workspace)`；`write_file` 自动建父目录并返回 `file_change` 语义所需的 `path` 与 `status`（`status` 依据文件是否已存在）。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_files.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add path-safe file tools and save-trigger mapping`。

### Task 5: 幂等 SQL 工具

**Files:**
- Create: `harness/app/tools/sql.py`
- Test: `harness/tests/test_sql.py`

**Interfaces:**
- Produces: `is_allowed_sql(sql: str) -> bool`、`run_sql(dsn: str, sql: str, run) -> ToolResult`。

- [ ] **Step 1: 写失败测试** — `test_is_allowed_sql_allowed`：`CREATE TABLE IF NOT EXISTS t(id INT)` 为 True；`test_is_allowed_sql_forbidden`：含 `DROP`/`DELETE`/`TRUNCATE` 的语句为 False；`test_run_sql_passes_dsn_and_sql`：用 fake `run` 断言命令参数含 `--execute` 后的 SQL 与 DSN 片段，返回 `ok=True`。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_sql.py -v` → FAIL。
- [ ] **Step 3: 实现** — 用 `mysql` CLI（`run(["mysql", "--host=...", "--user=...", "--password=...", "--execute", sql])`，连接参数由 `dsn` 解析）；先 `is_allowed_sql`，拒绝则返回 `ok=False` 且不调用 `run`。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_sql.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add idempotent SQL tool with statement whitelist`。

### Task 6: Nginx 配置工具（写片段 + 校验 + 重载 + 回滚）

**Files:**
- Create: `harness/app/tools/nginx.py`
- Test: `harness/tests/test_nginx.py`

**Interfaces:**
- Produces: `write_nginx_config(snippet: str, *, conf_dir: Path, container: str, test_cmd: str, reload_cmd: str, run) -> ToolResult`。

- [ ] **Step 1: 写失败测试** — `test_success_writes_and_reloads`：fake `run` 让 `test_cmd` 返回 0，断言写入了 `conf_dir/site.conf` 且按序调用了 `docker exec <container> <test_cmd>`、`docker exec <container> <reload_cmd>`，返回 `ok=True`；`test_rollback_on_validate_fail`：先预置旧内容，`test_cmd` 返回非 0，断言文件被还原为旧内容、未调用 reload、返回 `ok=False` 且 `summary` 含错误。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_nginx.py -v` → FAIL。
- [ ] **Step 3: 实现** — 读旧 `site.conf`（可能不存在）→ 写新片段 → `run(["docker","exec",container,*test_cmd.split()])`；失败则写回旧内容并 `run(test_cmd)` 后返回错误；成功则 `run(reload_cmd)`。命令解析用 `shlex.split`。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_nginx.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add nginx snippet write/validate/reload with rollback`。

### Task 7: 构建与探针工具

**Files:**
- Create: `harness/app/tools/build.py`
- Test: `harness/tests/test_build.py`

**Interfaces:**
- Produces: `build_frontend(frontend_dir, run, on_output) -> ToolResult`、`build_backend(backend_dir, image, run, on_output) -> ToolResult`、`restart_backend(container, image, network, port, env, run, on_output) -> ToolResult`、`health_probe(base_url) -> ToolResult`。`on_output(stream: str, data: str)` 用于边跑边发 `command_output`。

- [ ] **Step 1: 写失败测试** — `test_build_frontend_command`：fake `run` 断言在 `frontend_dir` 下执行 `npm install` 与 `npm run build`；`test_build_failure`：`run` 返回非 0 → `ok=False` 且 `on_output` 收到 stderr；`test_restart_backend_command`：断言 `docker run` 参数含 `--network <network>`、`-p`、`--env` 与镜像名、容器名；`test_health_probe_ok`：fake http 返回 200 → `ok=True`。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_build.py -v` → FAIL。
- [ ] **Step 3: 实现** — `restart_backend` 先 `docker rm -f <container>`（忽略失败）再 `docker run --name <container> --network <network> -p <port>:3000 --restart unless-stopped` + `--env` 逐项，后端镜像已由 `build_backend` 产出；`health_probe` 用标准库 `urllib.request` GET `base_url`，非 200 返回 `ok=False`。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_build.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add build/restart/probe tools`。

### Task 8: DeepSeek Agent 循环

**Files:**
- Create: `harness/app/agent.py`
- Test: `harness/tests/test_agent.py`

**Interfaces:**
- Consumes: `Event`/`make_event`（Task 2）、`ToolResult`（Task 4）。
- Produces:
  - `build_system_prompt(assets: list[str]) -> str`
  - `run_agent_turn(client, messages: list[dict], tools: list[dict], emit: Callable[[Event], None]) -> TurnResult`，`TurnResult = {files_changed: list[str], summary: str}`
  - `client` 为协议：`chat(messages, tools) -> Iterator[Chunk]`，`Chunk` 携带 `content` 增量或 `tool_calls`（增量累积后的完整列表）。

- [ ] **Step 1: 写失败测试** — `test_build_system_prompt_mentions_assets`：prompt 含 `/preview/`、`/preview/api/` 约定与给定素材路径；`test_turn_streams_text`：fake client 先出一段文本再结束 → `emit` 依次收到 `text_delta`、`status(done)`、`done`；`test_turn_executes_tool_then_loops`：fake client 第一段返回一个 `tool_call`、第二段返回文本结束 → 断言工具被执行、`tool_result`/`file_change` 已 emit、最终 `done.files_changed` 包含写过的文件。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_agent.py -v` → FAIL。
- [ ] **Step 3: 实现** — 维护本地工具注册表 `TOOLS: dict[str, callable]`（Task 4/5/6/7 的工具函数适配为按 `args` 调用的签名）；循环：`client.chat` → 逐 `Chunk` 发 `text_delta` / 累积 `tool_calls` → 有 tool_call 则执行并 emit 结果 → 把结果以 `role=tool` 追加 → 继续，直到无 tool_call。DeepSeek 用增量累积方式收全 tool_calls 再执行。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_agent.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add DeepSeek agent loop with tool calling`。

### Task 9: FastAPI 路由（chat SSE / files / assets / health）

**Files:**
- Create: `harness/app/main.py`
- Test: `harness/tests/test_api.py`（用 FastAPI `TestClient` + 依赖注入 fake 工具）

**Interfaces:**
- Consumes: `Config`（Task 1）、`Event`/`to_sse`（Task 2）、`Session`（Task 3）、工具（Task 4–7）、`run_agent_turn`（Task 8）。
- Produces: `create_app(config, *, agent=None, tools=None) -> FastAPI`，路由见「契约」；`run`（命令执行）从 `config` 构造并注入工具。

- [ ] **Step 1: 写失败测试** — `test_health`：`GET /api/health` 返回 `{ok:true}`；`test_files_get_list` 与 `test_files_get_read`：按 `path` 分派；`test_files_put_triggers_build`：`PUT /api/files` path 为 `app/frontend/...` → 返回 `triggered=="build_frontend"` 且调用了注入的 build 工具；`test_assets_upload`：multipart 上传后文件落 `assets_dir`、返回 `/assets/<name>` 且会话 `assets` 已追加；`test_chat_streams_sse`：`POST /api/chat` 用 fake agent，响应体以 `data: ` 开头且含 `done` 事件，会话已保存。
- [ ] **Step 2: 运行确认失败** — `pytest harness/tests/test_api.py -v` → FAIL。
- [ ] **Step 3: 实现** — `StreamingResponse(media_type="text/event-stream")`；`POST /api/chat` 载入 `session.json`、把用户消息 append、跑 `run_agent_turn`（`emit` 写 SSE）、结束保存会话；`PUT /api/files` 用 `save_trigger_for` 决定触发动作并同步执行。
- [ ] **Step 4: 运行确认通过** — `pytest harness/tests/test_api.py -v` → PASS。
- [ ] **Step 5: 提交** — `feat(harness): add FastAPI routes for chat/files/assets/health`。

---

## Phase 2 — Web 工作台（TS/React/Vite/Monaco）

### Task 10: 工作台脚手架 + 类型 + REST/SSE 客户端

**Files:**
- Create: `workbench/package.json`, `workbench/vite.config.ts`, `workbench/tsconfig.json`, `workbench/src/types.ts`, `workbench/src/api.ts`, `workbench/src/api.test.ts`

**Interfaces:**
- Produces: `SseEvent` 联合类型、`FileEntry`、`SaveResult`；`parseSseLine(line: string) -> SseEvent | null`、`sendChat(message, onEvent, signal?) -> Promise<void>`、`listFiles(path) -> Promise<FileEntry[]>`、`readFile(path) -> Promise<string>`、`saveFile(path, content) -> Promise<SaveResult>`、`uploadAsset(file) -> Promise<{path: string}>`。

- [ ] **Step 1: 写失败测试** — `test_parse_sse_line`：`data: {"type":"text_delta",...}` → 正确对象、空行/非 `data:` 行 → `null`；`test_save_file_post`：mock `fetch` 断言 `PUT /api/files` body 为 `{path, content}`；`test_upload_asset` 断言 `POST /api/assets` 用 `FormData`。用 Vitest 的 `vi.stubGlobal("fetch", ...)`。
- [ ] **Step 2: 运行确认失败** — `npx vitest run src/api.test.ts` → FAIL。
- [ ] **Step 3: 实现** — `sendChat` 用 `fetch` 读 `response.body.getReader()` 逐行解析 SSE（`TextDecoder`），每行 `parseSseLine` 后回调 `onEvent`。
- [ ] **Step 4: 运行确认通过** — `npx vitest run src/api.test.ts` → PASS。
- [ ] **Step 5: 提交** — `feat(workbench): add types and REST/SSE client`。

### Task 11: 聊天区 + 工具状态

**Files:**
- Create: `workbench/src/components/ChatPanel.tsx`, `workbench/src/components/ToolStatus.tsx`, `workbench/src/App.tsx`
- Test: `workbench/src/components/ChatPanel.test.tsx`

**Interfaces:**
- Consumes: `sendChat`、`SseEvent`（Task 10）。
- Produces: `<ChatPanel/>`（含消息列表 + 输入框，提交调 `sendChat` 并流式追加）；`<ToolStatus/>`（把 `tool_call/tool_result/command_output/error` 渲染为状态徽标）。

- [ ] **Step 1: 写失败测试** — `test_stream_appends_messages`：mock `sendChat` 依次回调 `text_delta("你好")`、`done(...)`，断言输入文本与回复都出现在 DOM；`test_tool_status_shows_running_then_ok`：回调 `tool_call` 再 `tool_result(ok)`，断言徽标从「执行中」变「成功」。
- [ ] **Step 2: 运行确认失败** — `npx vitest run src/components/ChatPanel.test.tsx` → FAIL。
- [ ] **Step 3: 实现** — 用 React 状态累积 `SseEvent[]`；`done` 时把 `files_changed`/`summary` 作为「本轮改动摘要」渲染在回复下方。
- [ ] **Step 4: 运行确认通过** — `npx vitest run src/components/ChatPanel.test.tsx` → PASS。
- [ ] **Step 5: 提交** — `feat(workbench): add streaming chat panel and tool status`。

### Task 12: 文件树 + Monaco 编辑器 + 保存

**Files:**
- Create: `workbench/src/components/FileTree.tsx`, `workbench/src/components/EditorPane.tsx`
- Test: `workbench/src/components/EditorPane.test.tsx`

**Interfaces:**
- Consumes: `listFiles`、`readFile`、`saveFile`（Task 10）。
- Produces: `<FileTree/>`（根 `/workspace/site/app`，点目录展开、点文件选中）；`<EditorPane path content onChange/>`（Monaco，保存按钮调 `saveFile` 并回显 `triggered`）。

- [ ] **Step 1: 写失败测试** — `test_save_calls_savefile_and_shows_trigger`：mock `saveFile` 返回 `{ok:true, triggered:"build_frontend"}`，点击保存后断言 `saveFile` 被调用且触发提示出现。
- [ ] **Step 2: 运行确认失败** — `npx vitest run src/components/EditorPane.test.tsx` → FAIL。
- [ ] **Step 3: 实现** — Monaco 用 `@monaco-editor/react` 的 `<Editor>`，`defaultValue`/受控 value；文件树用 `react-arborist` 或手写递归 `<ul>`。
- [ ] **Step 4: 运行确认通过** — `npx vitest run src/components/EditorPane.test.tsx` → PASS。
- [ ] **Step 5: 提交** — `feat(workbench): add file tree, Monaco editor, save-overwrite`。

### Task 13: 素材上传 + iframe 预览

**Files:**
- Create: `workbench/src/components/AssetUpload.tsx`, `workbench/src/components/PreviewPane.tsx`
- Test: `workbench/src/components/PreviewPane.test.tsx`

**Interfaces:**
- Consumes: `uploadAsset`（Task 10）。
- Produces: `<AssetUpload/>`（选文件 → `uploadAsset` → 显示返回路径 `/assets/<name>`）；`<PreviewPane/>`（`<iframe src="/preview/">`，刷新按钮重载 iframe，路由输入框切换 `src` 为 `/preview/<route>`）。

- [ ] **Step 1: 写失败测试** — `test_refresh_reloads_iframe`：点击刷新后 iframe `src` 保持 `/preview/` 且触发重载（用 `key` 自增或重新赋值断言）；`test_route_input_switches_src`：输入 `about` → iframe `src` 变为 `/preview/about`。
- [ ] **Step 2: 运行确认失败** — `npx vitest run src/components/PreviewPane.test.tsx` → FAIL。
- [ ] **Step 3: 实现** — iframe `key` 用递增整数驱动刷新；路由输入 onChange 更新 `src`。
- [ ] **Step 4: 运行确认通过** — `npx vitest run src/components/PreviewPane.test.tsx` → PASS。
- [ ] **Step 5: 提交** — `feat(workbench): add asset upload and iframe preview`。

---

## Phase 3 — 部署 + 生成站点模板

### Task 14: 生成站点模板（frontend / backend-node / db init）

**Files:**
- Create: `deploy/templates/frontend/**`（`package.json`、`vite.config.ts` 含 `base:'/preview/'`、`index.html`、`src/main.tsx`、`src/App.tsx`）、`deploy/templates/backend-node/**`（`package.json`、`Dockerfile`、`src/index.js` 含 `/health` 与 `/api/*` 示例路由、读 `DB_DSN` 环境变量）、`deploy/templates/db/init/001_init.sql.example`（`CREATE TABLE IF NOT EXISTS ...`）

**Interfaces:**
- Produces: 三个模板目录，供 Agent 起手复制到 `/workspace/site/app/{frontend,backend,db/init}`；后端镜像固定标签 `site-backend:latest`，监听 `3000`，`/health` 返回 200。

- [ ] **Step 1: 验证前端模板可构建** — 在 `deploy/templates/frontend` 下 `npm install && npm run build`，产出 `dist/index.html` 且资源路径含 `/preview/`。
- [ ] **Step 2: 验证后端模板可起并探活** — `docker build -t site-backend:latest deploy/templates/backend-node`，`docker run --rm -p 3000:3000` 后 `curl -s localhost:3000/health` 返回 200。
- [ ] **Step 3: 验证 SQL 幂等** — 对 MySQL 连续执行 `001_init.sql` 两次，第二次不报错（`IF NOT EXISTS`）。
- [ ] **Step 4: 提交** — `feat(deploy): add generated-site templates (frontend/backend/db)`。

### Task 15: Docker Compose + Nginx 基础配置 + 占位依赖

**Files:**
- Create: `deploy/docker-compose.yml`、`deploy/nginx/base.conf.template`、`deploy/nginx/conf.d/site/site.conf.example`、`deploy/.env.example`

**Interfaces:**
- Produces: Compose 服务 `nginx`（占位，挂共享卷 + conf.d + 暴露唯一宿主机端口）、`harness`（挂 `/var/run/docker.sock` + `/workspace` + conf.d，`DOCKER_NETWORK` 用 `external: true`）、`mysql`（占位）、`workbench`（dev 或静态）；nginx/mysql 走 Compose profile 实现 `USE_EXTERNAL_*` 降级。

- [ ] **Step 1: 验证 Compose 配置合法** — `docker compose config` 无错误。
- [ ] **Step 2: 验证 Nginx 基础配置** — `nginx -t -c base.conf` 通过；确认含 `try_files $uri $uri/ /index.html`（`/preview/`）与 `/api/` 的 `proxy_buffering off`、`proxy_set_header X-Accel-Buffering no`。
- [ ] **Step 3: 验证降级开关** — `USE_EXTERNAL_NGINX=false USE_EXTERNAL_MYSQL=false` 时 `docker compose --profile local-deps up` 拉起本地占位 nginx/mysql；设为 `true` 时不拉本地占位。
- [ ] **Step 4: 提交** — `feat(deploy): add compose, nginx base config, placeholder deps with fallback`。
