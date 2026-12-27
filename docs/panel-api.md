# Panel API

基础路径：`/app/magpie-dashboard`（网关前缀）。服务端同时接受无前缀路径，便于本地 `PANEL_PORT` 调试。

## 1. 鉴权与通用约定

- 除 `/api/health` 外，所有 `/api/*` 必须携带 fnOS 网关注入的 `X-Trim-Userid`（非空）。
- 开发/测试可通过 `PANEL_ALLOW_NO_AUTH=1` 关闭校验；生产 `cmd/main` 不设置。
- 所有 API 响应为 UTF-8 JSON，`Cache-Control: no-store`，`X-Content-Type-Options: nosniff`。
- 请求体上限 16 KiB。
- 除 `/api/health` 外，错误统一为 `{"ok": false, "error": "<message>"}`。
- 前端与 API 同源，无 CORS 头。

## 2. 端点总览

| 方法 | 路径 | 鉴权 | 成功响应 |
|------|------|------|----------|
| GET/HEAD | `/api/health` | 无 | `{ok, name, version, gateway_prefix}` |
| GET/HEAD | `/api/status` | `X-Trim-Userid` | `{ok, status}` |
| POST | `/api/check-update` | `X-Trim-Userid` | `{ok, update}` |

静态路由：

- `GET /` → `index.html`
- `GET /app/magpie-dashboard` → `308 /app/magpie-dashboard/`
- `GET /app/magpie-dashboard/<asset>` → 对应静态文件

## 3. GET /api/health

用途：`cmd/main` 探活、本地/网关自检。无敏感信息。

```json
{
  "ok": true,
  "name": "magpie-dashboard",
  "version": "1.0.0",
  "gateway_prefix": "/app/magpie-dashboard"
}
```

## 4. GET /api/status

### 4.1 顶层结构

```json
{
  "ok": true,
  "status": {
    "panel": {},
    "magpie": {},
    "dependencies": {},
    "update": {}
  }
}
```

### 4.2 `status.panel`

| 字段 | 类型 | 说明 |
|------|------|------|
| `name` | string | `magpie-dashboard` |
| `version` | string | 面板版本（`PANEL_VERSION` / `TRIM_APPVER`） |
| `gateway_prefix` | string | `/app/magpie-dashboard` |

### 4.3 `status.magpie`

| 字段 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `running` | boolean | 否 | PID 存活或网关有响应 |
| `health` | `healthy` \| `degraded` \| `stopped` | 否 | 网关正常 / 进程在但网关异常 / 停止 |
| `pid` | integer | 是 | magpie 进程 PID |
| `version` | string | 是 | **实际运行内核版本**（网关 / gateway.json / 二进制） |
| `package_version` | string | 是 | fnOS 应用包版本（manifest `version`） |
| `serves` | string | 是 | magpie 角色（如 `web`） |
| `models` | integer | 是 | 网关报告的模型数 |
| `started_at` | ISO-8601 UTC | 是 | 进程启动时间 |
| `uptime_seconds` | number | 是 | 进程运行秒数 |
| `cpu_percent` | number | 是 | 单核百分比（0.12s 首采，之后与上次样本差值） |
| `cpu_total_seconds` | number | 是 | 进程累计 CPU 秒 |
| `memory_rss_bytes` | integer | 是 | VmRSS（字节） |
| `memory_vms_bytes` | integer | 是 | VmSize（字节） |
| `memory_hwm_bytes` | integer | 是 | VmHWM（字节） |
| `memory_percent` | number | 是 | RSS / 主机总内存 × 100 |
| `threads` | integer | 是 | 线程数 |
| `host_cores` | integer | 否 | 主机逻辑核数 |
| `host_memory_bytes` | integer | 是 | 主机 MemTotal（字节） |

`status.magpie.arch`：

| 字段 | 类型 | 可空 | 说明 |
|------|------|------|------|
| `host` | string | 否 | `x86_64` / `arm64` / 其他 |
| `binary` | string | 是 | magpie 二进制 ELF 架构 |
| `platform` | string | 是 | manifest `platform`（`x86` / `arm`）或由架构推导 |
| `elf_class` | string | 是 | `ELF64` / `ELF32` |
| `static` | boolean | 是 | 无 `PT_INTERP` 为 `true` |

`status.magpie.paths`：

| 字段 | 类型 | 说明 |
|------|------|------|
| `app_dir` | string | `/var/apps/magpie` |
| `data_dir` | string | 实际数据目录（如 `/vol1/@appdata/magpie`） |
| `log_file` | string | `<data_dir>/service.log` |
| `log_name` | string | `service.log` |
| `binary` | string | `/var/apps/magpie/target/magpie` |
| `manifest` | string | `/var/apps/magpie/manifest` |

`status.magpie.web`：

| 字段 | 类型 | 说明 |
|------|------|------|
| `host` | string | `0.0.0.0` |
| `port` | integer | 默认 3430 |
| `addr` | string | `0.0.0.0:3430` |
| `reachable` | boolean | `127.0.0.1:<port>` TCP 可连接 |

`status.magpie.gateway`：

| 字段 | 类型 | 说明 |
|------|------|------|
| `url` | string | 默认 `http://127.0.0.1:3425` |
| `addr` | string | 默认 `127.0.0.1:3425` |
| `healthy` | boolean | `GET /` 返回 magpie JSON |

### 4.4 `status.dependencies`

```json
{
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
}
```

- `declared`：manifest `install_dep_apps` 拆分后的声明依赖。
- `bun.installed=false` 时 `path`/`version` 为 `null`。
- `binary` 字段不可判定时为 `null`。

### 4.5 `status.update`

与 `POST /api/check-update` 返回的 `update` 结构相同，见下一节。

### 4.6 示例

```json
{
  "ok": true,
  "status": {
    "panel": {
      "name": "magpie-dashboard",
      "version": "1.0.0",
      "gateway_prefix": "/app/magpie-dashboard"
    },
    "magpie": {
      "running": true,
      "health": "healthy",
      "pid": 43210,
      "version": "0.1.4405",
      "package_version": "0.1.4409",
      "serves": "web",
      "models": 3,
      "started_at": "2026-12-24T06:12:00Z",
      "uptime_seconds": 345678.9,
      "cpu_percent": 2.4,
      "cpu_total_seconds": 18.7,
      "memory_rss_bytes": 186982400,
      "memory_vms_bytes": 512000000,
      "memory_hwm_bytes": 204800000,
      "memory_percent": 1.11,
      "threads": 8,
      "host_cores": 8,
      "host_memory_bytes": 16777216000,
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
        "addr": "0.0.0.0:3430",
        "reachable": true
      },
      "gateway": {
        "url": "http://127.0.0.1:3425",
        "addr": "127.0.0.1:3425",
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
      "checked_at": "2026-12-27T21:00:00Z",
      "checked_at_epoch": 1798400000.0,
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
        "current": "0.1.4409",
        "latest": "0.1.4409",
        "has_update": false,
        "release_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/tag/v0.1.4409",
        "published_at": "2026-11-25T06:36:19Z",
        "asset_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/download/v0.1.4409/magpie-0.1.4409-fnos-x86.fpk"
      },
      "panel": {
        "current": "1.0.0",
        "latest": "1.0.0",
        "has_update": false,
        "release_url": "https://github.com/FateLightX/magpie-fnos/releases/tag/v1.0.0",
        "asset_url": "https://github.com/FateLightX/magpie-fnos/releases/download/v1.0.0/magpie-dashboard-1.0.0-fnos-all.fpk"
      }
    }
  }
}
```

> `fnos` 只从含主包资产（`magpie-<ver>-fnos-{x86,arm64}.fpk`）的 Release 中取最高主包版本；发布仓库的纯面板 Release（如 `v1.0.0`）不会参与主包版本比较。`panel` 则从发布仓库的 `magpie-dashboard-*.fpk` 资产中取最高面板版本。

## 5. POST /api/check-update

触发一次强制只读检查（受 `PANEL_UPDATE_MIN_INTERVAL` 最小间隔保护），并写缓存。

请求体可为空或 `{}`。

响应：

```json
{
  "ok": true,
  "update": {
    "checked_at": "2026-12-27T21:00:00Z",
    "checked_at_epoch": 1798400000.0,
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
      "current": "0.1.4409",
      "latest": "0.1.4409",
      "has_update": false,
      "release_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/tag/v0.1.4409",
      "published_at": "2026-11-25T06:36:19Z",
      "asset_url": "https://github.com/YUNXI-fi/magpie-fnos/releases/download/v0.1.4409/magpie-0.1.4409-fnos-x86.fpk"
    },
    "panel": {
      "current": "1.0.0",
      "latest": "1.0.0",
      "has_update": false,
      "release_url": "https://github.com/FateLightX/magpie-fnos/releases/tag/v1.0.0",
      "asset_url": "https://github.com/FateLightX/magpie-fnos/releases/download/v1.0.0/magpie-dashboard-1.0.0-fnos-all.fpk"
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
| `error` | string \| null | 失败原因，如 `fnOS 仓库: GitHub HTTP 403；上游仓库: 网络错误: ...` |
| `*.current` | string \| null | 当前运行版本 / 包版本 / 面板版本 |
| `*.latest` | string \| null | GitHub 最新版本（去 `v`）；无则 `null` |
| `*.has_update` | boolean \| null | 无法比较（缺 current/latest）时为 `null` |
| `*.release_url` | string \| null | Release 页面 |
| `*.asset_url` | string \| null | 匹配当前架构的资产下载地址（面板/主包） |
| `*.published_at` | string \| null | Release 发布时间 |

注意：

- 网络失败时 HTTP 仍为 `200`，但 `update.ok=false` 且 `update.error` 非空；服务端保留上一次缓存的 `latest`/`release_url`。
- 上游有新版本时 `upstream.has_update=true`，仅提示“需重新打包 fpk”，不会下载或替换二进制。
- `fnos` 同时检查 `PANEL_FPK_REPO`（默认 `FateLightX/magpie-fnos`）与 `PANEL_ORIGINAL_FPK_REPO`（默认 `YUNXI-fi/magpie-fnos`），只接受包含主包资产的 Release。

## 6. 错误码

| HTTP | 场景 | 响应 |
|------|------|------|
| 400 | 路径含 `..` / `\` / NUL，或非法路径 | `{ok:false,error:"bad request"}` |
| 401 | `/api/*`（除 health）缺少 `X-Trim-Userid` | `{ok:false,error:"unauthorized"}` |
| 403 | 静态路径越界 | `{ok:false,error:"forbidden"}` |
| 404 | 静态文件不存在 | `{ok:false,error:"not found"}` |
| 405 | 不支持的方法 / 未知 API 子路径 | `{ok:false,error:"method not allowed"}` |
| 413 | 请求体超过 16 KiB | `{ok:false,error:"request body too large"}` |
| 500 | 采集或更新检查内部异常 | `{ok:false,error:"status collection failed"}` / `"update check failed"` |

## 7. curl 示例

### 直接通过 Unix socket（本机调试）

```bash
SOCK=/var/apps/magpie-dashboard/target/app.sock
curl --unix-socket "$SOCK" http://localhost/api/health
curl --unix-socket "$SOCK" \
  -H 'X-Trim-Userid: 1000' \
  http://localhost/app/magpie-dashboard/api/status
curl --unix-socket "$SOCK" \
  -X POST -H 'X-Trim-Userid: 1000' -H 'Content-Type: application/json' \
  -d '{}' http://localhost/app/magpie-dashboard/api/check-update
```

### 本地 TCP 调试

```bash
PANEL_PORT=8788 PANEL_ALLOW_NO_AUTH=1 \
WWW_DIR="$PWD/panel/app/www" PANEL_DATA_DIR=/tmp/magpie-dashboard \
python3 panel/app/server.py
curl http://127.0.0.1:8788/api/status
curl -X POST -d '{}' http://127.0.0.1:8788/api/check-update
```

### 通过 fnOS 网关

浏览器登录 fnOS 后访问 `/app/magpie-dashboard/`；`fetch('./api/...')` 由网关自动附带 `X-Trim-Userid`。不要用未登录的 curl 直接访问网关 API。

## 8. 兼容性与变更规则

- 新增字段保持向后兼容：只加字段、不改已有字段语义。
- 删除/重命名字段必须同时更新：
  - `panel/app/server.py`
  - `panel/app/www/app.js`
  - `docs/panel-api.md`
  - `docs/AI_CONTEXT.md`
  - `panel/tests/test_server.py`
