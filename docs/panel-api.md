# Panel API

基础路径：`/app/magpie/panel`（面板的 fnOS 网关前缀）。Web UI 的 `/app/magpie/` 由 `web.sock` 代理到 3430，不属于面板 API。服务端同时接受无前缀路径，便于本地 `PANEL_PORT` 调试。

面板与 magpie 运行在同一个 `appname=magpie` 应用包内，面板内部名称为 `magpie-panel`。

## 1. 鉴权

- `/api/health` 公开，无需登录头。
- 其余 `/api/*` 必须带非空 `X-Trim-Userid`（由 fnOS 统一网关在用户登录后注入）。
- 本地开发/测试可设置 `PANEL_ALLOW_NO_AUTH=1` 跳过校验；不要在生产 `cmd/main` 设置。
- 不返回 CORS 头，跨站请求不能读取响应。

## 2. 端点

### `GET /api/health`

无需鉴权。`cmd/main` 用它确认面板已就绪。

```json
{
  "ok": true,
  "name": "magpie-panel",
  "version": "1.0.8",
  "gateway_prefix": "/app/magpie/panel"
}
```

### `GET /api/status`

需要 `X-Trim-Userid`。返回面板、magpie 运行状态、依赖和最近一次更新缓存。

```json
{
  "ok": true,
  "status": {
    "panel": {
      "name": "magpie-panel",
      "version": "1.0.8",
      "gateway_prefix": "/app/magpie/panel"
    },
    "magpie": {
      "running": true,
      "health": "healthy",
      "pid": 12842,
      "version": "0.1.4405",
      "package_version": "1.0.8",
      "serves": "web",
      "models": 3,
      "started_at": "2026-12-24T06:12:00Z",
      "uptime_seconds": 307920.5,
      "cpu_percent": 2.4,
      "cpu_total_seconds": 123.45,
      "memory_rss_bytes": 191469158,
      "memory_vms_bytes": 524288000,
      "memory_hwm_bytes": 209715200,
      "memory_percent": 1.11,
      "threads": 8,
      "host_cores": 8,
      "host_memory_bytes": 17179869184,
      "arch": {
        "host": "x86_64",
        "binary": "x86_64",
        "platform": "x86",
        "elf_class": "ELF64",
        "static": true
      },
      "paths": {
        "app_dir": "/var/apps/magpie",
        "data_dir": "/vol1/@appdata/magpie",
        "log_file": "/vol1/@appdata/magpie/service.log",
        "log_name": "service.log",
        "binary": "/var/apps/magpie/target/magpie",
        "manifest": "/var/apps/magpie/manifest"
      },
      "web": {
        "host": "0.0.0.0",
        "port": 3430,
        "addr": "10.0.0.5:3430",
        "lan_host": "10.0.0.5",
        "lan_url": "http://10.0.0.5:3430/",
        "reachable": true
      },
      "gateway": {
        "url": "http://127.0.0.1:3425",
        "addr": "127.0.0.1:3425",
        "lan_addr": "10.0.0.5:3425",
        "lan_url": "http://10.0.0.5:3425/",
        "healthy": true
      }
    },
    "dependencies": {
      "declared": ["bunjs"],
      "bun": {
        "installed": true,
        "path": "/var/apps/bunjs/target/bin/bun",
        "version": "1.3.9"
      },
      "binary": {
        "static": true,
        "arch": "x86_64",
        "elf_class": "ELF64"
      }
    },
    "update": {
      "checked_at": "2026-12-27T21:50:00Z",
      "checked_at_epoch": 1798408200.0,
      "ok": true,
      "error": null,
      "upstream": {
        "current": "0.1.4405",
        "latest": "0.1.7875",
        "has_update": true,
        "release_url": "https://github.com/yetone/magpie-releases/releases/tag/v0.1.7875",
        "published_at": "2026-12-27T20:25:25Z"
      },
      "fnos": {
        "current": "1.0.8",
        "latest": "1.0.8",
        "repo": "FateLightX/magpie-fnos",
        "has_update": false,
        "release_url": "https://github.com/FateLightX/magpie-fnos/releases/tag/v1.0.8",
        "published_at": "2026-12-27T21:50:00Z",
        "asset_url": "https://github.com/FateLightX/magpie-fnos/releases/download/v1.0.8/magpie-1.0.8-fnos-x86.fpk"
      },
      "panel": {
        "current": "1.0.8",
        "latest": "1.0.8",
        "repo": "FateLightX/magpie-fnos",
        "has_update": false,
        "release_url": "https://github.com/FateLightX/magpie-fnos/releases/tag/v1.0.8",
        "asset_url": "https://github.com/FateLightX/magpie-fnos/releases/download/v1.0.8/magpie-1.0.8-fnos-x86.fpk"
      }
    }
  }
}
```

字段说明：

| 字段 | 类型 | 说明 |
|------|------|------|
| `panel.name` | string | 固定 `magpie-panel`（应用 `appname` 仍是 `magpie`） |
| `panel.version` | string | 面板版本，跟随 fpk 版本 |
| `panel.gateway_prefix` | string | `/app/magpie/panel` |
| `magpie.health` | string | `healthy` / `degraded` / `stopped` |
| `magpie.version` | string \| null | 实际运行内核版本（网关 / `gateway.json` / 二进制） |
| `magpie.package_version` | string \| null | `/var/apps/magpie/manifest` 的 `version` |
| `magpie.cpu_percent` | number \| null | 单核百分比，首次采样等待约 0.12s |
| `magpie.memory_rss_bytes` | number \| null | RSS 字节数 |
| `magpie.memory_percent` | number \| null | RSS 占主机总内存百分比 |
| `magpie.uptime_seconds` | number \| null | 运行秒数 |
| `magpie.arch.*` | object | 主机架构、二进制 ELF 架构、fpk 平台、ELF class、静态链接 |
| `magpie.paths.*` | object | 应用目录、数据目录、日志、二进制、manifest |
| `magpie.web.*` | object | Web 监听地址、端口、局域网地址、回环可达性 |
| `magpie.gateway.*` | object | 本地网关地址、局域网网关地址、健康状态 |
| `magpie.web.lan_host` | string \| null | 服务端识别的局域网 IPv4（例如 `10.0.0.5`） |
| `magpie.web.lan_url` | string \| null | `http://<lan_host>:<port>/` |
| `magpie.gateway.lan_addr` | string \| null | `http://<lan_host>:<gateway_port>` 的主机部分，仅网关监听 `0.0.0.0/[::]` 时存在 |
| `magpie.gateway.lan_url` | string \| null | 局域网网关 URL；调用需要 Magpie 网关 Key |
| `dependencies.declared` | string[] | manifest `install_dep_apps` 解析结果 |
| `dependencies.bun` | object | Bun 是否安装、路径、版本 |
| `dependencies.binary` | object | magpie 二进制静态链接/架构信息 |
| `update` | object | 最近一次更新检查缓存 |

说明：

- `update.fnos` 只接受 `magpie-<ver>-fnos-{x86,arm64}.fpk` 主包资产；旧 `magpie-dashboard-*.fpk` Release 不参与判断。
- 面板已合并进 fpk，`update.panel` 为兼容旧调用方保留，其 `current` / `latest` / `release_url` / `asset_url` 与 `update.fnos` 一致；当前 UI 只显示“magpie 内核”和“fnOS 应用包”两张卡。
- `update` 在 `GET /api/status` 中可能为空或旧缓存；点击“检查更新”会调用 `POST /api/check-update` 强制刷新。

### `POST /api/check-update`

需要 `X-Trim-Userid`。请求体可为空或 `{}`，最大 16 KiB；服务端只访问 GitHub Releases 页面重定向和资产 HEAD，不调用 REST API。

```json
{
  "ok": true,
  "update": {
    "checked_at": "2026-12-27T21:50:00Z",
    "checked_at_epoch": 1798408200.0,
    "ok": true,
    "error": null,
    "upstream": {
      "current": "0.1.4405",
      "latest": "0.1.7875",
      "has_update": true,
      "release_url": "https://github.com/yetone/magpie-releases/releases/tag/v0.1.7875",
      "published_at": "2026-12-27T20:25:25Z"
    },
    "fnos": {
      "current": "1.0.8",
      "latest": "1.0.8",
      "repo": "FateLightX/magpie-fnos",
      "has_update": false,
      "release_url": "https://github.com/FateLightX/magpie-fnos/releases/tag/v1.0.8",
      "published_at": "2026-12-27T21:50:00Z",
      "asset_url": "https://github.com/FateLightX/magpie-fnos/releases/download/v1.0.8/magpie-1.0.8-fnos-x86.fpk"
    },
    "panel": {
      "current": "1.0.8",
      "latest": "1.0.8",
      "repo": "FateLightX/magpie-fnos",
      "has_update": false,
      "release_url": "https://github.com/FateLightX/magpie-fnos/releases/tag/v1.0.8",
      "asset_url": "https://github.com/FateLightX/magpie-fnos/releases/download/v1.0.8/magpie-1.0.8-fnos-x86.fpk"
    }
  }
}
```

字段说明：

| 字段 | 类型 | 说明 |
|------|------|------|
| `checked_at` | ISO-8601 UTC \| null | 本次检查时间 |
| `checked_at_epoch` | number \| null | 缓存 TTL 用时间戳 |
| `ok` | boolean \| null | 所有请求成功为 `true`；失败为 `false`；未检查为 `null` |
| `error` | string \| null | 失败原因，如 `发布仓库: 发布仓库 HTTP 404；上游仓库: 网络错误: ...` |
| `*.current` | string \| null | 当前运行版本 / 包版本 / 面板版本 |
| `*.latest` | string \| null | GitHub 最新版本（去 `v`）；无则 `null` |
| `*.repo` | string | 当前更新仓库；`fnos`/`panel` 固定为 `FateLightX/magpie-fnos` |
| `*.has_update` | boolean \| null | 无法比较（缺 current/latest）时为 `null` |
| `*.release_url` | string \| null | Release 页面 |
| `*.asset_url` | string \| null | 匹配当前架构的资产下载地址 |
| `*.published_at` | string \| null | Release 发布时间（`panel` 兼容字段不含此项） |

注意：

- 网络失败时 HTTP 仍为 `200`，但 `update.ok=false` 且 `update.error` 非空；服务端保留上一次缓存的 `latest`/`release_url`。
- 上游有新版本时 `upstream.has_update=true`，仅提示；真正的二进制下载由 `packaging/cmd/main start` 在启动时完成（校验 SHA-256），`/api/check-update` 不下载也不替换。
- `fnos` 只检查 `PANEL_FPK_REPO`（默认 `FateLightX/magpie-fnos`），只接受主包资产；不会回退到原 `YUNXI-fi` 旧包。
- 旧缓存中若 `fnos.release_url` 不属于当前发布仓库，服务端会丢弃该缓存并在下次状态读取时重新检查。
- 服务端不会调用 magpie 自更新或安装接口。

## 3. 静态资源

- `GET /app/magpie/panel/` → `panel/www/index.html`
- `GET /app/magpie/panel/<asset>` → `WWW_DIR` 下的静态文件
- `GET /app/magpie/panel` → `308` 重定向到 `/app/magpie/panel/`（保留 query）
- 含 `..`、`\`、NUL 的路径返回 `400`；静态越界返回 `403`；不存在返回 `404`

面板 API 不处理 Web UI 根路径：

- `GET /app/magpie/` → fnOS 网关 → `web.sock` → `web_proxy.py` → `127.0.0.1:3430`
- `GET /app/magpie/panel/...` → 面板 `app.sock`

## 4. 错误码

| HTTP | 场景 | 响应 |
|------|------|------|
| 400 | 路径含 `..` / `\` / NUL，或非法路径 | `{ok:false,error:"bad request"}` |
| 401 | `/api/*`（除 health）缺少 `X-Trim-Userid` | `{ok:false,error:"unauthorized"}` |
| 403 | 静态路径越界 | `{ok:false,error:"forbidden"}` |
| 404 | 静态文件不存在 | `{ok:false,error:"not found"}` |
| 405 | 不支持的方法 / 未知 API 子路径 | `{ok:false,error:"method not allowed"}` |
| 413 | 请求体超过 16 KiB | `{ok:false,error:"request body too large"}` |
| 500 | 采集或更新检查内部异常 | `{ok:false,error:"status collection failed"}` / `"update check failed"` |

## 5. curl 示例

### 直接通过 Unix socket（本机调试）

```bash
SOCK=/var/apps/magpie/target/app.sock
curl --unix-socket "$SOCK" http://localhost/api/health
curl --unix-socket "$SOCK" \
  -H 'X-Trim-Userid: 1000' \
  http://localhost/app/magpie/panel/api/status
curl --unix-socket "$SOCK" \
  -X POST -H 'X-Trim-Userid: 1000' -H 'Content-Type: application/json' \
  -d '{}' http://localhost/app/magpie/panel/api/check-update
```

### 本地 TCP 调试

```bash
PANEL_PORT=8788 PANEL_ALLOW_NO_AUTH=1 \
WWW_DIR="$PWD/panel/app/www" PANEL_DATA_DIR=/tmp/magpie-panel \
GATEWAY_PREFIX=/app/magpie/panel \
python3 panel/app/server.py

curl http://127.0.0.1:8788/api/health
curl http://127.0.0.1:8788/api/status
curl -X POST -d '{}' http://127.0.0.1:8788/api/check-update
```

### 通过 fnOS 网关

浏览器登录 fnOS 后访问 `/app/magpie/panel/`；`fetch('./api/...')` 由网关自动附带 `X-Trim-Userid`。不要用未登录的 curl 直接访问网关 API。Web UI 使用 `/app/magpie/`，由 `web.sock` 代理到 3430。

## 6. 兼容性与变更规则

- 新增字段保持向后兼容：只加字段、不改已有字段语义。
- `update.panel` 作为合并后的兼容字段保留，不能把它误当成独立 fpk。
- 删除/重命名字段必须同时更新：
  - `panel/app/server.py`
  - `panel/app/www/app.js`
  - `docs/panel-api.md`
  - `docs/AI_CONTEXT.md`
  - `panel/tests/test_server.py`
