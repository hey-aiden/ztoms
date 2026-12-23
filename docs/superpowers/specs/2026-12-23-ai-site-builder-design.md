# AI 建站应用（单机 Demo）技术方案

- 日期：2026-12-23
- 状态：已确认（待实现）
- 范围：单机 Demo 级 AI 建站应用（独立前后端分离 + 数据库），打通「对话生成 → 落盘/建表/配 Nginx → 编辑保存 → 预览」闭环

---

## 1. 意图（Intent）

一个跑在单台 ECS 上的 Demo 级 AI 建站应用。用户通过浏览器里的 Web 工作台用自然语言让 AI 生成一个完整的站点（前端 + 独立后端 + 数据库初始化），AI 把代码落盘、建表、写 Nginx 反代配置并完成构建/重启；用户再在 Monaco 里改代码、上传素材、在 iframe 里预览。核心价值是**打通一整条「对话 → 落盘 → 可访问 → 可编辑 → 可预览」的闭环**，用于验证 Agent Harness 的可行性与工具链设计，而非上线生产。

## 2. 目标 / 非目标 / 反目标

### 目标
- 基于 DeepSeek API 的 Agent Harness：Tool Calling + SSE 流式事件（文本 / 工具调用 / 文件变更 / 命令输出）。
- 受限工具集：文件读写/列目录、幂等 SQL、写 Nginx 片段并校验重载（失败自动回滚）、前端构建、后端构建/重启、健康探针。
- Web 工作台：流式聊天 + 改动摘要 + 工具状态、文件树 + Monaco 覆盖保存、素材上传、iframe 预览。
- 生成站点遵循统一约定：产物落盘共享卷 `app/frontend`(dist) / `app/backend` / `app/db/init`，Nginx 统一反代 `/preview/` + `/preview/api/`。
- 公共依赖（Nginx、MySQL）用占位符接入，提供本地降级开关先跑通链路。

### 非目标（本期不做）
- 多用户隔离、账号鉴权、租户路由。
- 代码多版本 / 快照 / 回滚（Monaco 保存直接覆盖）。
- 生产级安全性、可用性、性能优化、监控告警。
- 前端拖拽式可视化建站（本期是「对话式 + 手写代码」，不是 no-code 编辑器）。

### 反目标（即使技术上跑通也算失败）
- 生成站点依赖硬编码的外部域名/端口（必须走统一反代前缀，避免 CORS 与端口耦合）。
- Harness 直接暴露任意 shell 给模型（工具必须受限、可审计）。
- 公共依赖在编排里写死最终镜像/凭证/独占端口（必须可被外部统一替换）。

## 3. 约束

- **单机**：所有组件部署在同一台 ECS，宿主机端口映射由人工配置。
- **共享卷**：Harness、Nginx、生成的站点共享一个工作区卷 `/workspace`。
- **占位契约**：Nginx、MySQL 以占位符接入，最终镜像、凭证、网络名、配置目录/重载命令均由环境变量注入。
- **无鉴权**：所有 HTTP 端点裸奔，仅限内网/本机 Demo 使用。
- **DeepSeek**：模型走 DeepSeek 的 OpenAI 兼容 API；工具调用使用 `deepseek-chat`（V3，支持 function calling），`deepseek-reasoner`（R1）不支持 function calling，不作为默认。

## 4. 方案选型（Approaches）

| 决策点 | 备选 | 取舍 | 结论 |
|---|---|---|---|
| Harness/工作台语言栈 | A. TypeScript 全栈；B. **Python harness + TS 工作台**；C. Go harness + TS 工作台 | B：Python 在 agent/SSE/OpenAI 兼容 SDK 生态最顺，工作台仍用 TS 复用 Monaco/React 生态；代价是前后端两套语言 | **B** |
| 部署编排 | A. **Docker Compose**；B. Harness 直调 Docker CLI；C. 宿主进程 + 外部容器 | A：最贴合「外部 Docker 网络占位 / 共享卷 / 占位容器」约定，一键起停、卷/网络声明清晰；B 灵活但 harness 需自管生命周期；C 偏离容器化约定 | **A** |
| 生成后端标准化 | A. **固定模板栈**；B. Agent 自由选型 | A：内置**单一 Node/Express 模板**，Agent 从模板起手再自定义，harness 的 build/restart 工具有确定契约；B 更灵活但工具难稳定。FastAPI 模板留作后续，压缩 Demo 范围 | **A** |

## 5. 总体架构

```
                        单台 ECS（宿主机端口由人工映射）
                                     │
                          [ 唯一对外入口：Nginx ]  ← 占位容器，可由外部统一替换
            ┌───────────┬───────────┼───────────────┬──────────────┐
            │ /         │ /api/*    │ /preview/     │ /preview/api │ /assets/
            ▼           ▼           ▼               ▼              ▼
        workbench    harness    前端 dist/      site-backend   共享素材目录
        (TS/React,  (Python/      (静态)       (生成后端容器,  (静态)
         SPA 静态)   FastAPI)                    Docker 动态起)
                         │
                         ├─ docker.sock ── 构建/起停 site-backend 容器
                         ├─ 写 Nginx 片段 + docker exec nginx -t / -s reload
                         ├─ 读写 /workspace/site、/workspace/assets
                         └─ 连 MySQL（占位 DSN）跑幂等 SQL
                                              │
                                          [ MySQL ] ← 占位容器
```

- **唯一外部暴露的是 Nginx**，所有路由在同一 origin 下，天然无跨域。
- Harness 通过挂载 `/var/run/docker.sock` 获得构建/起停生成后端容器、向 Nginx 下发 `-t`/`-s reload` 的能力。
- 工作台在 Demo 部署形态下构建为静态资源由 Nginx 托管（开发形态可跑 Vite dev server，通过 Vite proxy 转发 `/api` 与 `/preview` 到 Nginx）。

## 6. 目录与卷布局

### 6.1 共享卷 `/workspace`（Harness、Nginx、生成后端共享）

```
/workspace/
  site/                              # 单一站点工作区（挂载目录）
    app/
      frontend/                      # 前端源码 + 构建产物
        src/  index.html  package.json  vite.config.*
        dist/                        # 构建输出，由 Nginx /preview/ 静态托管
      backend/                       # 独立后端服务
        src/  package.json  Dockerfile
      db/
        init/                        # 幂等建表/初始化 SQL
          001_init.sql
  assets/                            # 共享素材目录（上传图片等）
```

- 约定 `SITE_DIR=/workspace/site`、`ASSETS_DIR=/workspace/assets`、`FRONTEND_DIR=/workspace/site/app/frontend`、`BACKEND_DIR=/workspace/site/app/backend`、`DB_INIT_DIR=/workspace/site/app/db/init`。

### 6.2 代码仓库布局（本仓库）

```
ztoms/
  docs/superpowers/specs/            # 本设计文档
  harness/                           # Python/FastAPI Agent Harness
    app/{main.py, agent.py, events.py, tools/*.py}
    requirements.txt  Dockerfile
  workbench/                         # TS/React/Vite/Monaco 工作台
    src/  package.json  vite.config.ts  Dockerfile
  deploy/
    docker-compose.yml
    nginx/
      base.conf.template             # 基础反代骨架（含 include site/*.conf）
      conf.d/site/site.conf.example  # 站点片段示例
    templates/                       # 生成站点脚手架模板（被 Agent 起手复制）
      frontend/                      # Vite + React（base=/preview/）
      backend-node/                  # Express 模板（唯一）
      db/init/001_init.sql.example
    .env.example
  scripts/                           # 本地开发辅助脚本
```

## 7. Agent Harness（Python / FastAPI）

### 7.1 职责

- 面向工作台暴露 REST + SSE 接口（聊天、文件、素材上传、健康）。
- 面向 DeepSeek 执行 Agent 循环（function calling + 流式输出）。
- 面向宿主机执行受限工具（文件、SQL、Nginx、构建、探针），并把这些动作序列化为 SSE 事件。
- 维护会话上下文（含已上传素材路径），落盘持久化（`/workspace/.harness/session.json`），注入后续 Agent 上下文；同一工作区多次生成时直接覆盖。

### 7.2 Agent 循环（DeepSeek Tool Calling）

1. 组装消息：system prompt（站点约定、目录布局、占位契约、已上传素材清单）+ 会话历史。
2. 调 DeepSeek（`openai` SDK，`base_url=https://api.deepseek.com`，`model=deepseek-chat`，`tools=[...]`，`stream=True`）。
3. 流式累积文本增量 → 发 `text_delta` 事件。
4. 收到 `tool_calls` → 逐个执行工具；工具若产生命令输出（构建/探针/Nginx 校验）则边跑边发 `command_output` 事件；执行后发 `tool_result`，写文件时再发 `file_change`。
5. 把工具结果以 `role=tool` 追加进消息，回到第 2 步，直到模型返回不含 tool_calls 的最终回复。
6. 发 `done`，携带本轮改动文件清单与摘要。

> 模型**没有任意 shell 工具**。构建/校验/探针等命令由 harness 内部执行，stdout/stderr 仅以 `command_output` 事件回流，工具面保持受限、可审计。

### 7.3 受限工具集（暴露给模型）

| 工具 | 说明 | 产物/事件 |
|---|---|---|
| `list_dir(path)` | 列目录（限制在 `/workspace` 内） | 目录条目 |
| `read_file(path)` | 读文件（限制在 `/workspace` 内） | 文件内容 |
| `write_file(path, content)` | 写/覆盖文件（限制在 `/workspace` 内） | `file_change` |
| `run_sql(sql)` | 对站点库执行幂等 SQL（`CREATE TABLE IF NOT EXISTS` 等） | 影响行数/错误 |
| `write_nginx_config(snippet)` | 写站点 Nginx 片段 → `nginx -t` 校验 → `nginx -s reload`；失败自动回滚旧片段并回传错误 | `command_output` / `error` |
| `build_frontend()` | `npm install && npm run build`，产出 `frontend/dist/` | `command_output` |
| `build_backend()` | 按模板 Dockerfile 构建后端镜像 | `command_output` |
| `restart_backend()` | 重建/重启 `site-backend` 容器（挂到外部网络） | 状态 |
| `health_probe()` | 探针：前端 `/preview/` 可访问 + 后端 `/health` 返回 200 | 探针结果 |

- 所有文件/目录路径经 `resolve()` 校验，必须落在 `/workspace` 内，越界即拒绝。
- `run_sql` 只连站点库（`DB_DSN` 指定），禁止 `DROP/DELETE/TRUNCATE` 等破坏性语句（白名单校验），鼓励幂等写法。

### 7.4 SSE 事件协议（工作台订阅）

事件为 `data: <json>\n\n`，统一信封：

```json
{"type":"text_delta","turn_id":"...","content":"..."}
{"type":"tool_call","tool":"write_file","args":{...}}
{"type":"tool_result","tool":"write_file","ok":true,"summary":"..."}
{"type":"file_change","path":"app/frontend/src/App.tsx","status":"modified"}
{"type":"command_output","tool":"build_frontend","stream":"stdout","data":"..."}
{"type":"status","stage":"thinking|running_tools|done"}
{"type":"error","tool":"write_nginx_config","message":"..."}
{"type":"done","files_changed":["..."],"summary":"..."}
```

### 7.5 REST 接口（工作台 → Harness）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/chat` | 发起一轮对话，`Accept: text/event-stream`，响应体即 SSE 流 |
| GET | `/api/files?path=` | 读文件 / 列目录 |
| PUT | `/api/files` | 保存文件（Monaco 覆盖保存），按路径触发对应构建/重启/建表/重载 |
| POST | `/api/assets` | multipart 上传素材 → 存 `/workspace/assets` → 返回 `/assets/<name>` 并记入会话上下文 |
| GET | `/api/health` | Harness 健康 |

## 8. Web 工作台（TS / React / Vite / Monaco）

技术选型：React 18 + Vite + `@monaco-editor/react` + `react-arborist`（文件树）+ 原生 `fetch` 流式读取 SSE。

四个区域：

1. **AI 聊天区**：流式渲染回复；每条消息下方展示本轮改动文件摘要（`done` 的 `files_changed`）；工具调用以状态徽标（`tool_call` → 执行中 → `tool_result` ok/失败）呈现。
2. **文件预览区**：文件树（根为 `/workspace/site/app`）+ Monaco 编辑器；「保存」按钮 → `PUT /api/files`，成功后按返回的触发结果刷新预览并给出构建/重启状态提示。
3. **素材上传区**：拖拽/选择图片 → `POST /api/assets` → 返回 `/assets/<name>`，展示可访问路径，并作为素材清单注入后续 Agent 上下文。
4. **预览区**：`<iframe src="/preview/">`；「刷新」按钮重载 iframe；「路由」输入框切换 `src="/preview/<route>"`。

## 9. 生成站点架构约定

- 前端：Vite + React，`vite.config` 设置 `base:'/preview/'`，构建产物在 `frontend/dist/`。
- 后端：独立服务，固定 Node/Express 模板（`Dockerfile` + `/health` + `/api/*` 路由，DB 连接走环境变量 DSN）。内部监听固定端口 `3000`，Nginx 以容器名 + 内部端口反代，不硬编码宿主端口。
- 数据库：`db/init/*.sql` 幂等初始化，由 `run_sql` 工具按文件名顺序执行；后端通过 `DB_DSN` 访问同一站点库。
- 前端调用后端统一走 `/preview/api/...`（同 origin），后端路由约定为 `/api/...`，Nginx 负责剥离 `/preview/api` 前缀，全程无跨域。

## 10. Nginx 反代与配置管理

### 10.1 路由骨架（base.conf，占位模板）

```
location /             → workbench 静态（Demo） 或 Vite dev proxy（开发）
location /api/         → proxy_pass http://harness:8000/  （SSE 关闭 buffering）
location /preview/     → alias /workspace/site/app/frontend/dist/   （try_files → index.html，支持 SPA 路由）
location /preview/api/ → proxy_pass http://site-backend:3000/api/   （剥离前缀）
location /assets/      → alias /workspace/assets/
```

> Nginx 容器挂载共享卷（读 `dist/`、`assets/`）与配置片段目录（`/etc/nginx/conf.d/site/`）。基础 `server`/`upstream` 骨架由外部统一提供（占位），Harness 只写站点相关片段。

### 10.2 站点片段写入与校验重载

- Harness 写 `/etc/nginx/conf.d/site/site.conf`（与 Nginx 容器共享的挂载卷）。
- 通过 `docker exec <NGINX_CONTAINER> nginx -t` 校验；失败则回滚旧片段、再次 reload、向模型回传错误（可重试）；成功则 `nginx -s reload`。
- 重载命令、测试命令、容器名、配置目录全部来自环境变量占位（见 §12）。

## 11. 保存 → 构建/重启 映射

Monaco 保存（`PUT /api/files`）按路径触发：

| 保存路径 | 触发动作 |
|---|---|
| `app/frontend/**` | `build_frontend()` → 刷新预览 |
| `app/backend/**` | `build_backend()` + `restart_backend()` |
| `app/db/init/**` | `run_sql()`（重新执行幂等初始化） |
| Nginx 片段 | `write_nginx_config()`（校验 + 重载 + 回滚） |
| 素材 | 仅落盘，不触发构建 |

## 12. 环境变量契约（占位）

```
# DeepSeek
DEEPSEEK_API_KEY=…
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat

# 工作区
WORKSPACE_DIR=/workspace
SITE_DIR=/workspace/site
ASSETS_DIR=/workspace/assets

# 数据库（占位，外部统一提供）
DB_DSN=mysql+pymysql://site:site@mysql:3306/site

# Docker 外部网络（占位）
DOCKER_NETWORK=site-net

# 生成后端容器约定
BACKEND_CONTAINER=site-backend
BACKEND_PORT=3000

# Nginx 占位契约
NGINX_CONTAINER=nginx
NGINX_CONF_DIR=/etc/nginx/conf.d/site
NGINX_TEST_CMD=nginx -t
NGINX_RELOAD_CMD=nginx -s reload

# 本地占位/降级开关
USE_EXTERNAL_NGINX=false   # true 时跳起本地 nginx 占位容器
USE_EXTERNAL_MYSQL=false   # true 时跳起本地 mysql 占位容器
```

## 13. 公共依赖容器占位与降级

- `docker-compose.yml` 中 Nginx、MySQL 以占位 service 定义，挂在一个 Compose **profile** 下：`USE_EXTERNAL_*` 为 false 时用 `docker compose --profile local-deps up` 起本地占位容器（凭证用占位值 `site/site`、`root/root`），先跑通链路；外部就绪后把 env 指向外部并跳过本地。
- 最终镜像、凭证、独占端口映射一律**不写死**在编排里，仅由环境变量注入。
- 外部 Docker 网络名 `DOCKER_NETWORK` 由 Compose `networks` 以 `external: true` 声明（`name: ${DOCKER_NETWORK}`），Harness 动态起停的 `site-backend` 也挂到该网络，使 Nginx 能按容器名反代。

## 14. 部署与端口映射

- 宿主机仅映射 Nginx 一个端口（如 `80`/`8080`，人工配置）。Harness、MySQL、workbench（dev）、`site-backend` 均不外露，走 Compose 内部网络 + 统一反代前缀。
- `harness` 容器额外挂载 `/var/run/docker.sock`（构建/起停后端、向 Nginx 下发 reload）与共享卷 `/workspace`、Nginx 配置片段目录。

## 15. 安全与风险

- **Docker socket 权限过大**：Harness 可任意起容器/exec。仅限单机 Demo、无鉴权、无多租户的前提下接受；生产需换用受限编排层（如 Podman/K8s API + RBAC）。
- **无鉴权**：所有端点裸奔，仅限内网/本机。
- **SQL 注入**：`run_sql` 限站点库 + 破坏性语句白名单拦截。
- **路径穿越**：文件/目录工具统一 `resolve()` 校验，限制在 `/workspace` 内。
- **Nginx 配置错误**：校验失败自动回滚，避免站点被配坏。

## 16. 实现路线图（What's left to the builder）

1. 仓库脚手架：`harness/`、`workbench/`、`deploy/`、`templates/`。
2. Harness 骨架：FastAPI + DeepSeek 流式 + 事件序列化。
3. 受限工具实现（文件 / SQL / Nginx 校验重载回滚 / 前端构建 / 后端构建重启 / 探针）。
4. 工作台四区（聊天 + 文件树/Monaco + 素材上传 + iframe 预览）。
5. Compose 编排 + 占位 Nginx/MySQL + 降级开关。
6. 生成站点模板（frontend / backend-node / db init）。
7. 端到端联调：一句提示词生成站点 → 落盘建表配 Nginx → 预览可访问 → Monaco 改代码保存 → 预览更新。

## 17. 已敲定的遗留决策

- **生成后端**：仅 Node/Express 一个模板（FastAPI 留作后续），压缩 Demo 范围。
- **会话上下文**：落盘持久化（`/workspace/.harness/session.json`），同一工作区多次生成直接覆盖。
- **SPA 前端路由回退**：`/preview/` 走 `try_files $uri $uri/ /index.html`，处理前端路由刷新 404。
- **DeepSeek 流式 tool_calls**：以增量累积方式兼容（先收全 tool_calls 再执行）。
