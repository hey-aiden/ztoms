# AI 建站应用 — 架构与数据链路文档

> 本文梳理系统的组件结构、两条核心数据链路（用户输入→message 入库、数据保存→构建→预览）以及系统间的依赖关系。设计文档见 `docs/superpowers/specs/`，实现计划见 `docs/superpowers/plans/`，部署见 `deploy/README.md`。

## 1. 总体架构

```
                          ┌─────────────────────────────────────────────┐
                          │              浏览器（Web 工作台）               │
                          │  ChatPanel / FileTree / Monaco / PreviewPane │
                          └───────────────┬─────────────────────────────┘
                                          │ HTTP + SSE（/ztoms/* 前缀）
                                          ▼
                     ┌──────────────────────────────────────────┐
                     │           Nginx（统一反代，两层）            │
                     │  宿主机 nginx（80/443）→ 容器 nginx（8081） │
                     └────┬─────────┬──────────┬───────────┬─────┘
             /ztoms/       │ /ztoms/api/│ /ztoms/preview/│ /ztoms/assets/
                          ▼           ▼            ▼             │
                    workbench      harness      dist 静态     素材静态
                     (Vite 5173)  (FastAPI 8002)  (共享卷)      (共享卷)
                                      │
                          ┌───────────┼────────────┐
                          ▼           ▼            ▼
                      DeepSeek      Docker       MySQL
                      (HTTPS API)  (docker.sock) (mysql CLI)
                                      │
                                      ▼
                                site-backend 容器（动态生成，3000）
                                      │
                                      ▼
                                     MySQL（站点库）
```

三个组件（源码仓库）：

| 目录 | 技术栈 | 职责 |
|---|---|---|
| `workbench/` | TS + React 18 + Vite + Monaco | 前端工作台：聊天 / 文件树+编辑器 / 素材上传 / iframe 预览 |
| `harness/` | Python 3.11 + FastAPI | Agent Harness：DeepSeek 函数调用 + SSE 流式 + 受限工具 |
| `deploy/` | Docker Compose + Nginx + 模板 | 编排、统一反代、生成站点模板、占位依赖（MySQL/Nginx） |

---

## 2. 核心链路 1：用户输入 → message 入库

这是「对话生成」的闭环，最终持久化点是**服务端的会话文件** `/workspace/.harness/session.json`。

### 2.1 分步追踪

1. **前端输入**（`workbench/src/components/ChatPanel.tsx`）
   - 用户输入 → `handleSubmit`：
     - 本地 state `messages` 先追加 `{role:"user", text}`；
     - 调 `sendChat(text, onEvent)`。

2. **API client**（`workbench/src/api.ts`）
   - `sendChat` → `fetch("/ztoms/api/chat", {method:"POST", body:{message}})`；
   - 用 `resp.body.getReader()` 逐块读 SSE，按 `\n\n` 分帧，`parseSseLine` 解析后回调 `onEvent`。

3. **Nginx 反代**（`deploy/nginx/base.conf.template`）
   - `location /ztoms/api/` → `proxy_pass http://harness:8002/api/`（剥离 `/ztoms/api` 前缀，`proxy_buffering off` 保证 SSE 流式）；
   - 上游用变量 + `resolver 127.0.0.11` **请求时解析**，避免启动时 DNS 抖动。

4. **Harness 路由**（`harness/app/main.py` 的 `POST /api/chat`）
   - `session = load_session("/workspace/.harness/session.json")` —— 载入历史；
   - 拼装 `agent_messages = [system 提示词] + session.messages + [用户消息]`；
   - 生成 `turn_id`，起线程执行 agent；
   - **入库**：`session.messages = 旧消息 + [用户消息, assistant 回复]`，`save_session(...)` 写回 `session.json`；
   - 返回 `StreamingResponse`（SSE）。

5. **Agent 循环**（`harness/app/agent.py` 的 `run_agent_turn`）
   - 循环调 `client.chat(messages, tools)`（DeepSeek）；
   - 流式 `text_delta` → `emit`；收到 `tool_calls` 则逐个执行受限工具，`emit tool_result / file_change / command_output`；
   - 工具结果以 `role=tool` 回喂模型，直到不再调工具。

6. **DeepSeek 适配**（`harness/app/deepseek.py`）
   - `DeepSeekAgentClient` 用 OpenAI SDK 指向 `https://api.deepseek.com`，模型 `deepseek-chat`；
   - `accumulate_chunks` 把流式 tool_calls 的增量 JSON 累积成完整调用。

### 2.2 「message 入库」的落点

| 数据 | 落点 | 何时写 |
|---|---|---|
| 会话消息（user/assistant） | `/workspace/.harness/session.json` | 每轮 chat 结束时 `save_session` |
| 前端 UI 消息 | React 内存 state | 刷新后通过 `GET /api/session` 重载 |

> 注意：工具调用中间产物（`role=tool` 消息）**不入库**，只在本轮循环内使用；会话里只存最终的 user/assistant 文本。

### 2.3 序列图

```
用户 ──输入──▶ ChatPanel ──POST /ztoms/api/chat──▶ Nginx ──▶ Harness
Harness: load_session → run_agent_turn ──▶ DeepSeek(chat+stream)
  DeepSeek ──text_delta / tool_calls──▶ Harness
  Harness: 执行工具(write_file/build/sql...) → 回喂 role=tool
  ...循环直到模型停止调工具...
Harness: save_session(session.json)   ← 入库
Harness ──SSE(text_delta...done)──▶ 浏览器（流式渲染）
```

---

## 3. 核心链路 2：数据保存 → 构建 → 预览

这是「编辑保存」的闭环。数据落盘在**共享卷** `/workspace`，构建产物回馈给 Nginx 静态服务。

### 3.1 分步追踪

1. **前端保存**（`workbench/src/components/EditorPane.tsx`）
   - Monaco 改文件 → 点「保存」→ `saveFile(path, content)` → `PUT /ztoms/api/files`。

2. **Harness 路由**（`main.py` 的 `PUT /api/files`）
   - `write_file(Path(config.site_dir), path, content)` —— 写进共享卷 `/workspace/site/app/...`（路径经 `safe_resolve` 防穿越）；
   - `save_trigger_for(path)` 决定触发动作。

3. **保存触发映射**（`harness/app/tools/base.py`）

   | 保存路径 | 触发动作 | 实际执行 |
   |---|---|---|
   | `app/frontend/**` | `build_frontend` | `npm install && npm run build` → 产出 `dist/` |
   | `app/backend/**` | `build_restart_backend` | `docker build` + `docker run` 重启 `site-backend` |
   | `app/db/init/**` | `run_init_sql` | mysql CLI 执行幂等 SQL |
   | 其它 | 无 | 仅落盘 |

4. **构建产物回馈**
   - 前端 `dist/` 由 Nginx `/ztoms/preview/` 静态托管（`alias /workspace/site/app/frontend/dist/`）；
   - 后端 `site-backend` 容器挂到 `site-net`，由 Nginx `/ztoms/preview/api/` 反代。

5. **预览刷新**
   - 前端 `PreviewPane` 的 iframe src 是 `/ztoms/preview/`，手动刷新或保存后刷新即看到新产物。

### 3.2 数据落点

| 数据 | 落点 | 载体 |
|---|---|---|
| 生成站点源码 | `/workspace/site/app/{frontend,backend,db/init}` | 共享卷 |
| 前端构建产物 | `/workspace/site/app/frontend/dist/` | 共享卷 |
| 上传素材 | `/workspace/assets/` | 共享卷 |
| 站点数据库表 | MySQL `site` 库 | `site-backend`/harness 的 `DB_DSN` |
| Nginx 站点片段 | `/etc/nginx/conf.d/site/site-generated.conf` | harness `write_nginx_config` 写入 |

---

## 4. 系统间依赖关系

### 4.1 调用方向与依赖表

| 调用方 | 被调方 | 通道 | 依赖强度 | 说明 |
|---|---|---|---|---|
| workbench | harness | HTTP + SSE（`/ztoms/api/*`） | 强依赖 | 聊天、文件、素材、会话、导出 |
| workbench | nginx | HTTP（`/ztoms/*`） | 强依赖 | 前端资源与预览都由 nginx 反代 |
| harness | DeepSeek | HTTPS（OpenAI SDK） | 强依赖（chat 时） | `DEEPSEEK_API_KEY` 缺失则 chat 报错 |
| harness | Docker | `/var/run/docker.sock` | 强依赖（生成站点时） | `docker build/run/rm/exec` |
| harness | nginx 容器 | `docker exec nginx -t/-s reload` | 强依赖（写 nginx 时） | 写站点片段后校验重载 |
| harness | MySQL | mysql CLI（TCP 3306） | 强依赖（建表时） | `DB_DSN` 解析出连接参数，`--skip-ssl` |
| harness | 共享卷 `/workspace` | bind/volume 挂载 | 强依赖 | 读写站点源码、素材、会话 |
| nginx | workbench:5173 | 反代 | 强依赖 | `/ztoms/` → Vite |
| nginx | harness:8002 | 反代 | 强依赖 | `/ztoms/api/` → FastAPI |
| nginx | site-backend:3000 | 反代 | 弱依赖（生成后） | `/ztoms/preview/api/`，动态容器 |
| nginx | 共享卷（只读） | volume 挂载 | 强依赖 | `/ztoms/preview/`、`/ztoms/assets/` 静态 |
| site-backend | MySQL | TCP | 弱依赖（生成后） | 读 `DB_DSN` 连接站点库 |

### 4.2 依赖拓扑（关键点）

- **唯一对外入口是 Nginx**（宿主机 80/443 → 容器 8081），其余服务全走内部网络 `site-net`，无跨域。
- **harness 是「枢纽」**：它同时依赖 DeepSeek、Docker、Nginx、MySQL、共享卷五个外部系统，是系统里耦合最重的组件。
- **工作台与后端之间只有 HTTP/SSE 一条契约**，前端不感知任何内部端口/容器。
- **`site-backend` 是运行时动态出现的依赖**：由 harness 通过 docker 起停，Nginx 用「变量 + resolver」在请求时解析，避免启动时因它不存在而失败。

---

## 5. 关键接口契约

### 5.1 HTTP 端点（harness 暴露，经 nginx `/ztoms/api/` 前缀）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/chat` | 发起一轮对话，响应为 SSE 流 |
| GET | `/api/session` | 读取会话历史（刷新时前端恢复） |
| GET | `/api/files?path=` | 列目录 / 读文件 |
| PUT | `/api/files` | 保存文件 + 按路径触发构建 |
| POST | `/api/assets` | 上传素材，返回 `/ztoms/assets/<name>` |
| GET | `/api/export` | 导出站点源码为 zip |
| GET | `/api/health` | 健康检查 |

### 5.2 SSE 事件（`data: {json}\n\n`，每事件含 `type` 和 `turn_id`）

`text_delta` / `tool_call` / `tool_result` / `file_change` / `command_output` / `status` / `error` / `done`。

### 5.3 占位环境变量（外部系统契约，`deploy/.env.example`）

`DB_DSN`、`DOCKER_NETWORK`、`NGINX_CONTAINER`、`NGINX_CONF_DIR`、`NGINX_TEST_CMD`、`NGINX_RELOAD_CMD`、`BACKEND_CONTAINER`、`BACKEND_PORT`、`NGINX_HOST_PORT`、`USE_EXTERNAL_*` 等 —— 公共依赖以占位符接入，最终值由外部统一注入。

---

## 6. 关键设计约束（含踩过的坑）

1. **路径前缀贯穿**：应用挂在 `/ztoms/` 下，前缀必须在浏览器端全程保留，只在「nginx → 内部服务」这一步剥离（见 `docs/ztoms-path-prefix.md`）。
2. **动态上游请求时解析**：`workbench`/`harness`/`site-backend` 都用 `resolver` + 变量，避免 nginx 启动时 `host not found`。
3. **受限工具**：模型没有任意 shell，所有命令经注入的 `run()` 走，工具可单测 mock。
4. **路径安全**：文件工具经 `safe_resolve` 限制在 `/workspace` 内。
5. **幂等 SQL**：`is_allowed_sql` 白名单禁 `DROP/DELETE/TRUNCATE`。
6. **默认 nginx 与生成片段分离**：提交的 `site.conf` 保留空状态/预览路由，模型写的片段进 `site-generated.conf`，互不覆盖。
