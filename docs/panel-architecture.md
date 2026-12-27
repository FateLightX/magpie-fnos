# Panel Architecture

本文说明 `magpie-dashboard` 的组件边界、运行路径、数据采集、更新检查和扩展方式。AI 开发前应先读根目录 `AGENTS.md` 与 `docs/AI_CONTEXT.md`。

## 1. 设计目标与边界

- 保持原 `magpie` fpk 完全不变：`appname=magpie`、`/var/apps/magpie`、`/vol1/@appdata/magpie`、端口 `3430`/`3425`、桌面入口 `magpie.main`。
- 以独立伴生 fpk 形式增加面板，`appname=magpie-dashboard`，拥有独立目录与生命周期。
- 面板是**只读监控与检查工具**：不修改 magpie 文件、不触发自更新、不自动安装 fpk。
- 使用 fnOS 统一网关（Unix socket）提供入口，不额外暴露 TCP 端口。

## 2. 组件关系

```text
fnOS 应用中心 / 桌面
  │  安装 / 启停：/var/apps/magpie-dashboard/cmd/main
  │  桌面图标：/app/magpie-dashboard/
  ▼
fnOS 统一网关
  │  校验登录态，注入 X-Trim-Userid / X-Trim-Username / X-Trim-Isadmin
  │  Unix socket → /var/apps/magpie-dashboard/target/app.sock
  ▼
panel/app/server.py（Python 3 stdlib）
  ├─ 静态资源：panel/app/www/index.html + app.css + app.js + assets/
  ├─ GET  /api/health          公开，探活
  ├─ GET  /api/status          需要 X-Trim-Userid，实时采集
  └─ POST /api/check-update    需要 X-Trim-Userid，GitHub 只读检查
  │
  ├─ 读 magpie 网关：http://127.0.0.1:3425/
  ├─ 读 manifest：/var/apps/magpie/manifest
  ├─ 读可选 gateway.json：<magpie-data>/home/.config/magpie/gateway.json
  ├─ 读 /proc/<pid>/stat、/status、/uptime、/meminfo
  ├─ 读 magpie ELF：/var/apps/magpie/target/magpie
  ├─ 探测 Bun：/var/apps/bunjs/target/bin/bun 或 /var/apps/*/target/bin/bun
  └─ GitHub API：发布仓库 + yetone/magpie-releases
```

## 3. 打包与安装目录

### 3.1 仓库目录

| 路径 | 说明 |
|------|------|
| `panel/manifest` | fnOS 应用元数据 |
| `panel/VERSION` | 面板版本 |
| `panel/app/ui/config` | 桌面入口配置（单个 iframe 微应用） |
| `panel/app/ui/images/` | 原 magpie 图标（64/256） |
| `panel/app/server.py` | 后端入口 |
| `panel/app/www/` | 前端静态资源 |
| `panel/cmd/main` | 生命周期脚本 |
| `panel/cmd/*_init` / `*_callback` | fnOS 生命周期空钩子 |
| `panel/config/privilege` | `run-as: package` |
| `panel/config/resource` | `{}` |
| `panel/build.sh` | Linux/CI 构建脚本 |
| `panel/tests/` | 自动化测试，不进入 fpk |
| `preview/` | 静态设计预览，不进入 fpk |

### 3.2 安装后目录

```text
/var/apps/magpie-dashboard/
├── manifest
├── cmd/
│   ├── main
│   └── ...
├── config/
│   ├── privilege
│   └── resource
├── ICON.PNG
├── ICON_256.PNG
└── target -> @appcenter/...（fnOS 软链）
    ├── app.sock                 # 统一网关 socket
    ├── server.py
    ├── ui/
    │   ├── config
    │   └── images/icon_{64,256}.png
    ├── www/
    │   ├── index.html
    │   ├── app.css
    │   ├── app.js
    │   └── assets/
    └── config/{privilege,resource}

/vol1/@appdata/magpie-dashboard/
├── panel.log
├── panel.pid
└── update-cache.json            # 更新检查缓存（0600）
```

注意：`TRIM_APPDEST` 指向 `/var/apps/magpie-dashboard/target`，不是 `/var/apps/magpie-dashboard`；`TRIM_PKGVAR` 通常落在 `/vol1/@appdata/magpie-dashboard`。

## 4. 生命周期（`panel/cmd/main`）

| 命令 | 行为 | 退出码 |
|------|------|--------|
| `start` | 清理陈旧 PID/socket，启动 `server.py`，轮询 `/api/health` 最多 12 秒 | 0 成功 / 1 失败 |
| `stop` | 只结束 cmdline 包含本应用 `server.py` 的 PID，TERM→10s→KILL，清理 PID/socket | 0 |
| `restart` | `stop` 后 `start` | 跟随 `start` |
| `status` | PID 存活 + 进程身份匹配 + `/api/health` 200 | 0 运行 / 3 未运行 |

关键函数：`find_python`、`read_pid`、`is_app_process`、`health_check`、`status_app`、`start_app`、`stop_app`。

环境变量：

| 变量 | 用途 | 回退 |
|------|------|------|
| `TRIM_APPNAME` | 应用名 | `magpie-dashboard` |
| `TRIM_APPDEST` | app 内容目录 | `/var/apps/magpie-dashboard/target` |
| `TRIM_PKGVAR` | 数据目录 | `/var/apps/magpie-dashboard/var` |
| `TRIM_APPDEST_SOCK` | 网关 socket | `${TRIM_APPDEST}/app.sock` |
| `TRIM_APPVER` | 面板版本 | 读取 `../manifest` 的 `version`，再回退 `1.0.1` |

`cmd/main` 会传递 `GATEWAY_PREFIX=/app/magpie-dashboard`、`WWW_DIR`、`SOCKET_PATH`、`PANEL_DATA_DIR`、`PANEL_VERSION`、`TRIM_APPDEST`、`TRIM_PKGVAR`、`TRIM_APPNAME` 给 Python 进程。

## 5. HTTP 路由与网关适配

### 5.1 前缀处理

`PanelHandler._normalize_path()` 处理：

- `/app/magpie-dashboard` → `308` 重定向到 `/app/magpie-dashboard/`（保留 query）。
- `/app/magpie-dashboard/...` → 剥掉前缀后路由。
- `/...` → 直接路由（便于本地测试）。
- 含 `..`、`\`、NUL 的路径直接 `400`。

### 5.2 静态资源

- `/` → `www/index.html`
- 其余路径映射到 `WWW_DIR` 下文件；`.resolve()` 后必须仍位于 `WWW_DIR` 内。
- 禁止目录穿越；不存在返回 JSON 404。
- `index.html` 使用 `Cache-Control: no-cache`，其他资源 `public, max-age=3600`。
- 安全响应头：`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、CSP：
  `default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'`

### 5.3 API 与鉴权

| 路径 | 方法 | 鉴权 | 说明 |
|------|------|------|------|
| `/api/health` | GET/HEAD | 无 | `cmd/main` 探活与网关自检 |
| `/api/status` | GET/HEAD | `X-Trim-Userid` | 返回 `{ok, status}` |
| `/api/check-update` | POST | `X-Trim-Userid` | 只读检查 GitHub，返回 `{ok, update}` |

鉴权规则：

- 除 `/api/health` 外，`/api/*` 必须带非空 `X-Trim-Userid`。
- `PANEL_ALLOW_NO_AUTH=1` 只允许本地开发/测试，生产 `cmd/main` 不设置。
- 不返回 CORS 头；跨站请求无法读取响应。
- `POST` 体上限 16 KiB，当前忽略请求体。

## 6. 数据采集流程

### 6.1 magpie 路径发现

`resolve_magpie_paths()`：

1. `PANEL_MAGPIE_APP_DIR`（测试覆盖）或 `/var/apps/magpie`。
2. 若 `app_root/target/magpie` 存在，`target=app_root/target`；否则回退 `app_root`。
3. 二进制：`PANEL_MAGPIE_BIN` 或 `target/magpie`。
4. manifest：`app_root/manifest`，回退 `target/manifest`。
5. 数据目录：`PANEL_MAGPIE_DATA_DIR` → `app_root/var`（解析软链）→ `/vol*/@appdata/magpie` 第一个 → `/vol1/@appdata/magpie`。

### 6.2 运行状态、PID、版本

`collect_status()` 顺序：

1. `GET http://127.0.0.1:3425/`（`PANEL_MAGPIE_GATEWAY_URL` 可覆盖，回环请求绕过代理）。
   - 返回 `name="magpie"` 时视为 `healthy`。
   - 读取 `version`、`pid`、`serves`、`models`。
2. 读取 `<data>/home/.config/magpie/gateway.json`（可能因跨用户权限不可读），用于回退 PID、版本、`started`、`serves`。
3. 读取 `<data>/app.pid`。
4. 扫描 `/proc/<pid>/cmdline`，匹配 magpie 二进制路径或独立的 `magpie` 进程；排除 `magpie-dashboard`。
5. 健康状态：
   - `healthy`：网关 `/` 返回 magpie
   - `degraded`：PID 存活但网关无响应
   - `stopped`：无有效进程

版本优先级：

1. 网关 `/` 的 `version`
2. 匹配当前 PID 的 `gateway.json.version`
3. 执行 `magpie --version`（最小环境、2 秒超时，按 mtime/size 缓存）

包版本来自 manifest，绝不与运行版本混用。

### 6.3 CPU、内存、运行时间

- `/proc/<pid>/stat` 字段解析：
  - `utime`、`stime`、`num_threads`、`starttime`、`vsize`、`rss`
- CPU 采样：
  - 首次请求无样本时等待 `PANEL_CPU_SAMPLE_WAIT`（默认 0.12s）采两次。
  - 后续请求与上次样本比较；`elapsed > 10s` 或 `starttime` 变化则重新采样。
  - 结果按单核百分比返回，保留两位小数。
- 内存：
  - `/proc/<pid>/status` 的 `VmRSS` / `VmSize` / `VmHWM` / `Threads`
  - 主机总内存来自 `/proc/meminfo` `MemTotal`
  - 计算 `memory_percent`
- 运行时间：
  - 优先 `gateway.json.started`（PID 匹配时）
  - 回退 `/proc/<pid>/stat` 的 `starttime` + `/proc/uptime`
  - 返回 `started_at`（UTC ISO）与 `uptime_seconds`

### 6.4 架构与二进制

- `host_arch()`：`x86_64` / `arm64`。
- `read_elf_info(binary)`：
  - ELF magic、class、endianness、`e_machine`
  - 读取 program header；存在 `PT_INTERP (3)` 则 `static=false`，否则 `true`
- `arch_platform()`：优先 manifest `platform`，否则从二进制/主机映射。

### 6.5 依赖

- `parse_install_deps(manifest.install_dep_apps)`：按 `:`, `,`, 空白切分并去重（如 `bunjs`、`nodejs_v26:bunjs`）。
- `resolve_bun()` 顺序：
  1. `PANEL_BUN_BIN`
  2. `/var/apps/bunjs/target/bin/bun`
  3. `/var/apps/*/target/bin/bun`（排序）
  4. `PATH` 中的 `bun`
- 执行 `bun --version`，按 mtime/size 缓存。

### 6.6 服务与 Web 端口

- Web 端口：`PANEL_MAGPIE_WEB_PORT` 或 manifest `service_port`（默认 3430）。
- `web_reachable`：TCP 连接 `127.0.0.1:<port>`，0.35s 超时。
- 网关地址：`PANEL_MAGPIE_GATEWAY_URL` 的 `netloc`；网关不可用但 `gateway.json` 有 `addr` 时显示其值。

## 7. 更新检查

代码位置：`_fetch_update_data()`、`check_updates()`、`finalize_update()`。

### 7.1 三个检查对象

1. **上游内核**：`yetone/magpie-releases/releases/latest`
2. **fnOS 应用包**：同时查询发布仓库 `FPK_REPO` 与原打包仓库 `ORIGINAL_FPK_REPO` 的 Releases；只在**包含主包资产**（`magpie-<ver>-fnos-{x86,arm64}.fpk`）的 Release 中按资产版本取最高者
3. **面板自身**：只从发布仓库 `FPK_REPO` 的 Releases 中寻找 `magpie-dashboard-*.fpk` 资产，按资产文件名中的面板版本取最高者

`FPK_REPO` 默认 `FateLightX/magpie-fnos`（`PANEL_FPK_REPO`），`ORIGINAL_FPK_REPO` 默认 `YUNXI-fi/magpie-fnos`（`PANEL_ORIGINAL_FPK_REPO`）。

这样面板-only Release（例如 `v1.0.1`，只有 `magpie-dashboard-*.fpk`）不会被误判为 magpie 主包更新（主包当前为 `0.1.4409`）。

### 7.2 资产选择

- 主包：
  - x86：文件名以 `magpie-` 开头、以 `.fpk` 结尾、含 `x86`，且**排除** `magpie-dashboard-` 前缀
  - arm：同上但含 `arm64`
- 面板：`magpie-dashboard-*.fpk`，版本从文件名正则 `magpie-dashboard-(\d+(?:\.\d+)*)` 提取
- 版本比较：`parse_version()` 去 `v`、按数字段比较；`None` 表示未知

### 7.3 缓存与并发

- 缓存文件：`<PANEL_DATA_DIR>/update-cache.json`，原子写入，0600。
- TTL：`PANEL_UPDATE_CACHE_SECONDS`（默认 600s）；手动检查绕过 TTL，但受 `PANEL_UPDATE_MIN_INTERVAL`（默认 5s）限制。
- 最多三个 GitHub 请求并发执行（发布仓库 Releases、原打包仓库 Releases、上游 latest）；任一失败仍返回另一部分结果，`ok=false` 并写 `error`。
- 服务端串行化 `check_updates`（`_update_lock`）；`save_update_cache` 另有锁。
- 前端打开后若缓存缺失或超过 10 分钟自动静默检查一次；手动按钮始终可触发。

### 7.4 安全边界

- 只发 GET 到固定 GitHub API，无用户输入 URL，无 SSRF。
- 不使用 GitHub token；未登录限流 60 次/小时，靠缓存与最小间隔控制。
- 不调用 magpie 的更新接口或二进制；检查结果只用于展示和跳转 Release 页面。

## 8. 前端数据绑定

`panel/app/www/app.js`：

- `applyStatus(status)`：更新版本、资源、架构、服务、依赖、路径、更新区。
- `renderUpdate(update)`：渲染三张更新卡（内核 / fnOS 包 / 面板）。
- `fetchStatus()`：`GET ./api/status`，3 秒轮询，页面隐藏时暂停。
- `checkUpdates(silent)`：`POST ./api/check-update`，按钮检查或首次自动检查。
- 所有动态文本使用 `textContent`；链接经 `safeUrl()` 只允许 http/https。
- Web 界面链接：`http://<当前浏览器 hostname>:<port>/`；首次登录可能需要安装时密钥（面板不读 `web.key`）。

## 9. 降级与失败模式

| 场景 | 行为 |
|------|------|
| magpie 停止 | 状态 `stopped`；运行版本回退 `gateway.json` 或二进制 `--version`；资源显示 `—` |
| 网关无响应但 PID 存活 | 状态 `degraded`（异常）；仍可读 `/proc` 与二进制信息 |
| 跨用户读不到 `gateway.json` | 忽略该文件；用回环网关 + `/proc` 计算 |
| `/proc` 不可读 | CPU/内存/线程为 `null`，前端显示 `—`；版本/服务仍可用 |
| Bun 缺失 | 依赖显示“缺失”，不影响面板自身运行 |
| GitHub API 限流/断网 | 保留旧缓存，`checked_at` 更新、`ok=false`、`error` 显示失败原因 |
| Python 3 缺失 | `cmd/main start` 失败，日志写入 `TRIM_TEMP_LOGFILE` 与 `panel.log` |
| socket 绑定失败 | `server.py` 重试最多 10 次（退避至 2s），失败退出 1 |

## 10. 扩展指南

### 加一个新指标

1. `collect_status()` 增加字段并保证缺失时为 `null`。
2. `app.js` 在 `applyStatus()` 中渲染，使用 `textContent`。
3. 更新 `docs/panel-api.md` 与 `docs/AI_CONTEXT.md`。
4. `panel/tests/test_server.py` 增加断言。

### 加一个新 API

1. `PanelHandler` 添加路由，`/api/*` 必须走 `_authorized()`（健康检查除外）。
2. 限制请求体，异常返回 JSON 错误，不泄露堆栈/路径。
3. 更新 `docs/panel-api.md` 与测试（401/200/405/异常）。

### 改打包/入口

- 保持 `appname=magpie-dashboard`、`gatewaySocket=app.sock`、`gatewayPrefix=/app/magpie-dashboard`、无 TCP 端口。
- `panel/build.sh` 只复制 `app/cmd/config/manifest/图标`，不复制 tests/preview。
- Linux 构建后用 `tar` 解包核对 `app.tgz` 内路径与权限。
