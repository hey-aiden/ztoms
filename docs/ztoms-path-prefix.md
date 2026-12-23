# 支持 `/ztoms/` 路径前缀的完整改法

> 场景：宿主机已有其它服务占用 `location /`，本项目要挂到同一个域名下的 `/ztoms/` 前缀。
> 本文给出贯穿全链路的完整改动清单，默认前缀取 `/ztoms`（可按需替换）。

## 0. 核心结论

路径前缀**不能只在 nginx 层剥离**。因为工作台和生成站点前端用的都是**绝对路径**（`/api/…`、`/preview/…`、`/assets/…`），一旦 nginx 把 `/ztoms/` 剥掉再转发，浏览器后续请求仍会回到 `/api/…` 这种不带前缀的地址，直接命中已有服务的 `location /`。

所以正确做法是：**前缀在浏览器端全程保留**（`/ztoms/api/`、`/ztoms/preview/`…），由**容器 nginx** 负责在转发到内部服务前剥离。

链路：

```
浏览器
  └─ /ztoms/...  ──> 宿主机 nginx（透传，保留前缀）
        └─ /ztoms/... ──> 容器 nginx（按 /ztoms/* 路由，剥离前缀）
              ├─ /ztoms/            -> workbench:5173（Vite base=/ztoms/）
              ├─ /ztoms/api/        -> harness:8002/api/
              ├─ /ztoms/preview/    -> dist 静态
              ├─ /ztoms/preview/api/-> site-backend:3000/api/
              └─ /ztoms/assets/     -> /workspace/assets/
```

---

## 1. 宿主机 nginx（`host-nginx.conf`）

把 `/ztoms/` 原样透传给容器 nginx（**不要剥离**）：

```nginx
server {
    listen 80;
    server_name your-domain.com;

    location /ztoms/ {
        proxy_pass http://127.0.0.1:8080;   # 无 URI 部分 => 保留 /ztoms/ 前缀
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_buffering off;
        proxy_set_header X-Accel-Buffering no;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }
}
```

> HTTPS 版本同理，在 443 server 里用同一个 `location /ztoms/` 块。

---

## 2. 容器 nginx（`base.conf.template` + `site.conf`）

### base.conf.template

把原来的 `/`、`/api/`、`/assets/` 三处改成带 `/ztoms/` 前缀，并让 `/api/`、`/assets/` 在转发前剥离前缀：

```nginx
http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    sendfile on;

    resolver 127.0.0.11 valid=10s ipv6=off;

    server {
        listen 80;
        server_name _;

        # 工作台（Vite base=/ztoms/，保留前缀转发）
        location /ztoms/ {
            proxy_pass http://workbench:5173;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host $host;
        }

        # Harness API：剥离 /ztoms/api -> /api
        location /ztoms/api/ {
            proxy_pass http://harness:8002/api/;
            proxy_http_version 1.1;
            proxy_buffering off;
            proxy_set_header X-Accel-Buffering no;
            proxy_set_header Host $host;
            proxy_read_timeout 3600s;
        }

        # 素材：剥离 /ztoms/assets -> /workspace/assets
        location /ztoms/assets/ {
            alias /workspace/assets/;
        }

        # 站点相关路由由 harness 写入 site.conf
        include /etc/nginx/conf.d/site/*.conf;
    }
}
```

### site.conf（及 site.conf.example）

`/preview/` 改成 `/ztoms/preview/`：

```nginx
# 生成站点前端（SPA + 空状态）
location /ztoms/preview/ {
    alias /workspace/site/app/frontend/dist/;
    try_files $uri $uri/ /ztoms/preview/index.html;
}
location = /ztoms/preview/index.html {
    alias /workspace/site/app/frontend/dist/index.html;
    error_page 404 =200 @preview_empty;
}
location @preview_empty {
    root /usr/share/nginx/preview-empty;
    try_files /index.html =404;
}

# 生成站点后端（动态容器，剥离 /ztoms/preview/api -> /api）
location /ztoms/preview/api/ {
    set $backend http://site-backend:3000;
    rewrite ^/ztoms/preview/api/(.*)$ /api/$1 break;
    proxy_pass $backend;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
}
```

> nginx 按「最长前缀」匹配，`/ztoms/preview/api/` 会自动优先于 `/ztoms/preview/`，顺序不影响。

---

## 3. 工作台前端（Vite + API 路径）

### 3.1 `workbench/vite.config.ts` —— 加 base

```ts
export default defineConfig({
  base: "/ztoms/",          // 新增
  plugins: [react()],
  server: { watch: { usePolling: true } },
  test: { environment: "jsdom", setupFiles: "./src/setupTests.ts" },
});
```

### 3.2 `workbench/src/api.ts` —— 所有请求加前缀

用 Vite 的 `import.meta.env.BASE_URL`（值即 `/ztoms/`）做统一前缀：

```ts
const BASE = import.meta.env.BASE_URL;   // "/ztoms/"

// 例：
fetch(`${BASE}api/chat`, ...)
fetch(`${BASE}api/files?...`)
fetch(`${BASE}api/assets`)
fetch(`${BASE}api/session`)
fetch(`${BASE}api/export`)
```

> 若 `import.meta.env` 报类型错误，在 `workbench/src/vite-env.d.ts` 加一行：
> `/// <reference types="vite/client" />`

### 3.3 `PreviewPane.tsx` —— 预览 iframe 加前缀

```tsx
const BASE = import.meta.env.BASE_URL;
const src = route ? `${BASE}preview/${route.replace(/^\/+/, "")}` : `${BASE}preview/`;
```

### 3.4 `AssetUpload.tsx` —— 缩略图加前缀

上传返回的仍是 `/assets/<name>`，展示时拼上前缀：

```tsx
<img src={`${BASE}assets/${name}`} ... />
```

（更干净的做法是让 harness 直接返回带前缀的路径，见 §5。）

---

## 4. 生成站点模板（`deploy/templates/`）

### 4.1 `frontend/vite.config.ts` —— base 改前缀

```ts
export default defineConfig({
  plugins: [react()],
  base: "/ztoms/preview/",      // 原来是 "/preview/"
});
```

### 4.2 `frontend/src/App.tsx` —— 后端请求改前缀

```tsx
// 原来 fetch("/preview/api/hello")
fetch("/ztoms/preview/api/hello")
```

> 后端模板 `backend-node/` 不用改：它仍监听 `/api/*`，由 nginx 剥离前缀后转发。

---

## 5. Harness 后端

### 5.1 素材上传返回带前缀路径

`harness/app/main.py` 的 `upload_asset` 里：

```python
public_path = f"/assets/{name}"
# 改成
public_path = f"/ztoms/assets/{name}"
```

> 更推荐做成环境变量 `PUBLIC_PATH`（默认 `/`），避免硬编码。此处先按 `/ztoms` 说明。

### 5.2 （可选）保存触发的构建路径不受影响

`save_trigger_for` 判断的是 `app/frontend/`、`app/backend/` 这种**相对路径**，与 URL 前缀无关，无需改动。

---

## 6. 系统提示词 / 工具描述（让 AI 生成正确的前缀）

模型生成站点时，需要知道前缀约定，否则会生成不带前缀的 `base:'/preview/'` 和 nginx 片段。

- `harness/app/agent.py` 的 `build_system_prompt`：把「站点暴露在 `/preview/` 与 `/preview/api/`」改成「`/ztoms/preview/` 与 `/ztoms/preview/api/`」。
- `harness/app/main.py` 的 `_tool_schemas()` 里 `write_nginx_config` 描述：示例改成 `/ztoms/preview/`、`/ztoms/preview/api/` 的写法。

---

## 7. 改动清单

| 层 | 文件 | 改动 |
|---|---|---|
| 宿主 nginx | `deploy/nginx/host-nginx.conf` | `location /ztoms/` 透传（不剥离） |
| 容器 nginx | `deploy/nginx/base.conf.template` | `/ztoms/`、`/ztoms/api/`、`/ztoms/assets/` |
| 容器 nginx | `deploy/nginx/conf.d/site/site.conf(.example)` | `/ztoms/preview/`、`/ztoms/preview/api/` |
| 工作台 | `workbench/vite.config.ts` | `base: "/ztoms/"` |
| 工作台 | `workbench/src/api.ts` | 所有 fetch 加 `BASE` 前缀 |
| 工作台 | `PreviewPane.tsx` / `AssetUpload.tsx` | 预览/缩略图加前缀 |
| 模板 | `deploy/templates/frontend/vite.config.ts` | `base: "/ztoms/preview/"` |
| 模板 | `deploy/templates/frontend/src/App.tsx` | 后端请求加前缀 |
| harness | `harness/app/main.py` | 素材返回带前缀路径 |
| 提示词 | `agent.py` / `main.py(_tool_schemas)` | 前缀约定写进提示词 |

---

## 8. 注意点 / 坑

1. **前缀必须全程保留在浏览器端**，只在「容器 nginx → 内部服务」这一步剥离；宿主机 nginx 不要剥。
2. **Vite `base` 和 API 路径必须一致**，否则资源 404 或请求落到别的服务。
3. **生成站点的前缀由 AI 决定**，一定要同步改提示词，否则每次生成都会变回 `/preview/`。
4. **`/ztoms/api/` 剥离写法**：`proxy_pass http://harness:8002/api/;`（带 `/api/` 尾段），不是 `...:8002/`（那会把 `/api` 前缀也剥掉，回到之前的 404 bug）。
5. **素材返回路径**是 harness 硬编码的 `/assets/<name>`，忘了改会显示不出缩略图（可访问但路径不对）。
6. 想改成别的前缀（如 `/foo`），只需全局替换 `/ztoms` → `/foo`，并同步改 Vite `base`、模板、提示词。
