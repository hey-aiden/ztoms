# 部署与端到端冒烟

单机 Demo 级 AI 建站应用的部署目录：Docker Compose 编排、Nginx 统一反代、生成站点模板与公共依赖占位。

## 前置条件

- Docker（含 Compose plugin）且 daemon 运行中。
- 一个可用的 DeepSeek API Key（`DEEPSEEK_API_KEY`）。

## 启动

```bash
cd deploy
cp .env.example .env          # 填入 DEEPSEEK_API_KEY（其余占位可保持默认）
docker compose --profile local-deps up --build
```

浏览器打开 http://localhost:8080（端口由 `NGINX_HOST_PORT` 控制，默认 8080）。

- `--profile local-deps`：拉起本地占位的 nginx / mysql。设 `USE_EXTERNAL_NGINX/MYSQL=true` 时改用外部统一提供的实例（此时不需要该 profile）。
- 唯一对外暴露的是 nginx；harness / mysql / workbench / `site-backend` 都走 Compose 内部网络 `site-net`。

## 路由（同一 origin，无跨域）

| 前缀 | 后端 |
|---|---|
| `/` | 工作台（Vite dev server） |
| `/api/` | Harness API + SSE（`proxy_buffering off`） |
| `/preview/` | 生成站点前端 `dist/`（SPA `try_files` 回退到 `index.html`） |
| `/preview/api/` | 生成站点后端 `site-backend:3000/api/` |
| `/assets/` | 共享素材目录 `/workspace/assets/` |

## 端到端冒烟清单

按顺序执行，全部符合即为链路打通。假定 nginx 在 `localhost:8080`。

1. **Harness 健康**
   ```bash
   curl -s http://localhost:8080/api/health
   # 期望: {"ok":true}
   ```

2. **对话生成站点**（需真实 `DEEPSEEK_API_KEY`）
   在工作台聊天框输入一句提示词（如「生成一个带留言板的最小站点」），观察：
   - 回复以 SSE 流式出现；
   - 工具状态徽标出现 `write_file` / `run_sql` / `write_nginx_config` / `build_*` 并逐个变为「成功」；
   - 结束时出现「本轮改动」文件摘要。

   等价 curl（SSE 流）：
   ```bash
   curl -N -X POST http://localhost:8080/api/chat \
     -H 'Content-Type: application/json' \
     -d '{"message":"生成一个带留言板的最小站点"}'
   # 期望: 一串 data: {...} 事件，最后一个是 {"type":"done",...}
   ```

3. **文件落盘可见**
   ```bash
   curl -s 'http://localhost:8080/api/files?path=app/frontend' | python3 -m json.tool
   # 期望: {"entries":[...]}，含 src/ 等生成文件
   ```

4. **前端预览可访问**
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8080/preview/
   # 期望: 200
   ```

5. **后端反代可访问**
   ```bash
   curl -s http://localhost:8080/preview/api/hello
   # 期望: {"message":"hello from backend"}
   ```

6. **Monaco 保存触发构建**
   在工作台左侧文件树选中 `app/frontend/src/App.tsx`，改动后点「保存」，观察：
   - 出现「已保存，触发 build_frontend」；
   - 前端 `dist/` 重新构建，`/preview/` 刷新后可见改动。

7. **素材上传可访问**
   工作台「上传素材」选一张图，返回路径形如 `/assets/<name>`；浏览器打开 `http://localhost:8080/assets/<name>` 应可访问。

## 公共依赖占位约定

Nginx、MySQL 以占位符接入（最终镜像/凭证/端口不写死），统一由环境变量注入（见 `.env.example`）：

- `DB_DSN` — 站点库连接串（SQLAlchemy 风格，harness 用 mysql CLI 解析执行幂等 SQL）。
- `DOCKER_NETWORK` — 外部 Docker 网络名（harness 把动态起的 `site-backend` 挂到该网络，使 nginx 能按容器名反代）。
- `NGINX_CONTAINER` / `NGINX_CONF_DIR` / `NGINX_TEST_CMD` / `NGINX_RELOAD_CMD` — Nginx 配置目录与校验/重载命令占位。

未就绪时的降级：`USE_EXTERNAL_*` 为 false 时用 `--profile local-deps` 起本地占位容器；就绪后改为 true 并指向外部实例。

## 生成站点模板

`templates/` 下是 Agent 起手复制的脚手架，会落到 `/workspace/site/app/{frontend,backend,db/init}`：

- `frontend/` — Vite + React，`base:'/preview/'`，构建输出 `dist/`。
- `backend-node/` — Node/Express，监听 3000，`/health` + `/api/*`，读 `DB_DSN`。
- `db/init/001_init.sql.example` — 幂等建表/初始化 SQL（`CREATE TABLE IF NOT EXISTS` + `INSERT IGNORE`）。
