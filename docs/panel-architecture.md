# Panel Architecture

本文说明 `appname=magpie` 单应用包的组件边界、运行路径、数据采集、更新检查和扩展方式。AI 开发前应先读根目录 `AGENTS.md` 与 `docs/AI_CONTEXT.md`。

## 1. 设计目标与边界

- 只发布一个 fnOS 壳包：`appname=magpie`，覆盖升级之前安装的 `YUNXI-fi/magpie-fnos` magpie。
- 保持应用目录 `/var/apps/magpie`、数据目录 `/vol1/@appdata/magpie`、端口 `3430` / `3425`；桌面默认入口为 `magpie.panel`。
- 控制面板以工作目录 `app/panel/`（安装后 `target/panel/`）形式内嵌进壳包，不再生成独立 `magpie-dashboard` 应用包。
- 壳包不内置 magpie 二进制；`cmd/main start` 在启动前自动查询 `yetone/magpie-releases/releases/latest`，下载并校验最新二进制。
- `/app/magpie/panel/` 走面板 `app.sock`；`/app/magpie/` 走 `web.sock` → `web_proxy.py` → `127.0.0.1:3430`。
- 面板是**只读监控与检查工具**：不修改 magpie 文件、不读取密钥、不触发自更新、不自动安装 fpk。
- 面板通过 fnOS 统一网关（Unix socket）提供入口，不额外暴露 TCP 端口。

## 2. 组件关系

```text
fnOS 应用中心 / 桌面
  │  安装 / 启停：/var/apps/magpie/cmd/main
  │  桌面图标：magpie.panel → /app/magpie/panel/
  ▼
fnOS 统一网关
  │  校验登录态，注入 X-Trim-Userid / X-Trim-Username / X-Trim-Isadmin
  ├─ /app/magpie/panel → /var/apps/magpie/target/app.sock
  └─ /app/magpie       → /var/apps/magpie/target/web.sock
                              → web_proxy.py → 127.0.0.1:3430
  ▼
target/panel/server.py（Python 3 stdlib）
  ├─ 静态资源：target/panel/www/index.html + app.css + app.js + assets/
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
  └─ GitHub Releases 页面重定向：发布仓库 + yetone/magpie-releases

同一个壳包的另一个进程：
  ├─ /var/apps/magpie/cmd/main start 先自动下载最新 magpie 二进制（SHA-256 校验）
  └─ /var/apps/magpie/target/magpie web --addr 0.0.0.0:3430 --no-open
```

## 3. 打包与安装目录

### 3.1 仓库目录

| 路径 | 说明 |
|------|------|
| `packaging/manifest` | fnOS 应用元数据（`appname=magpie`、版本、平台、依赖） |
| `packaging/VERSION` | 当前 fpk 版本单一来源 |
| `packaging/app/ui/config` | 桌面入口 `magpie.panel`（`/app/magpie/panel/`）与隐藏 Web 入口 `magpie.web`（`/app/magpie/`） |
| `packaging/app/ui/images/` | 原 magpie 图标（64/256） |
| `packaging/cmd/main` | 同时管理 magpie、Web 代理与面板的生命周期脚本 |
| `packaging/cmd/*_init` / `*_callback` | fnOS 生命周期空钩子 |
| `packaging/config/privilege` | `run-as: package` |
| `packaging/config/resource` | `{}` |
| `packaging/wizard/install` | 安装时收集网页访问密钥 |
| `packaging/build.sh` | Linux/CI 双架构构建脚本 |
| `panel/app/server.py` | 面板后端入口，构建时复制到工作目录 `app/panel/server.py`（安装后 `target/panel/server.py`） |
| `panel/app/web_proxy.py` | Unix socket → `127.0.0.1:3430` 原始 TCP 代理，构建后位于 `target/panel/web_proxy.py` |
| `panel/app/www/` | 面板前端静态资源，构建时复制到工作目录 `app/panel/www/`（安装后 `target/panel/www/`） |
| `panel/tests/` | 自动化测试，不进入 fpk |
| `preview/` | 静态设计预览，不进入 fpk |

旧独立面板脚手架（`panel/manifest`、`panel/VERSION`、`panel/build.sh`、`panel/cmd/`、`panel/config/`、`panel/app/ui/`、`panel/ICON*.PNG`）已移除。

### 3.2 安装后目录

```text
/var/apps/magpie/
├── manifest
├── cmd/
│   ├── main
│   └── ...
├── config/
│   ├── privilege
│   └── resource
├── ICON.PNG
├── ICON_256.PNG
├── wizard/
│   └── install
└── target -> @appcenter/...（fnOS 软链）
    ├── magpie                   # 上游 Linux 二进制
    ├── app.sock                 # 统一网关 socket（运行期生成）
    ├── web.sock                 # Web 反向代理 socket（运行期生成）
    ├── panel/
    │   ├── server.py
    │   ├── web_proxy.py
    │   └── www/
    │       ├── index.html
    │       ├── app.css
    │       ├── app.js
    │       └── assets/
    ├── ui/
    │   ├── config
    │   └── images/icon_{64,256}.png
    └── config/{privilege,resource}

/vol1/@appdata/magpie/           # TRIM_PKGVAR，/var/apps/magpie/var 指向这里
├── service.log                  # magpie 日志
├── app.pid                      # magpie PID
├── web.key                      # 网页访问密钥（面板不读取）
├── home/                        # magpie 的 HOME/XDG 数据
├── panel.log                    # 面板日志
├── panel.pid                    # 面板 PID
├── web-proxy.log                # Web 代理日志
├── web-proxy.pid                # Web 代理 PID
├── magpie.version               # 已下载上游版本
└── update-cache.json            # 更新检查缓存（0600）
```

注意：`TRIM_APPDEST` 指向 `/var/apps/magpie/target`，不是 `/var/apps/magpie`；`TRIM_PKGVAR` 通常落在 `/vol1/@appdata/magpie`。

## 4. 生命周期（`packaging/cmd/main`）

| 命令 | 行为 | 退出码 |
|------|------|--------|
| `start` | 已运行则直接成功；否则清理陈旧 PID/socket，查询上游最新 Release，下载 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS` 校验后替换 `${TRIM_APPDEST}/magpie`；网络/校验失败保留旧二进制继续启动；再启动 magpie、Web 代理、面板，等待 3430 与 `/api/health` 就绪 | 0 成功 / 1 失败 |
| `stop` | 先停面板（TERM→10s→KILL），再停 Web 代理，最后停 magpie（TERM→15s→KILL），清理 PID/socket | 0 |
| `restart` | `stop` 后 `start` | 跟随 `start` |
| `status` | magpie 进程存活 + 3430 端口可达 + Web 代理 socket 存在 + 面板进程存活 + `/api/health` 200 | 0 运行 / 3 未运行 |

关键函数：`magpie_release_tag`、`magpie_arch`、`download_file`、`sha256_file`、`update_magpie`、`pid_matches_path`、`web_proxy_running`、`start_web_proxy`、`stop_web_proxy`、`health_check`、`port_check`、`status_app`、`start_magpie`、`start_panel`、`stop_app`。

`start` 失败时会停止已经启动的另一半进程，避免只留下 magpie 或面板。

环境变量：

| 变量 | 用途 | 回退 |
|------|------|------|
| `TRIM_APPNAME` | 应用名 | `magpie` |
| `TRIM_APPDEST` | app 内容目录 | `/var/apps/magpie/target` |
| `TRIM_PKGVAR` | 数据目录 | `/var/apps/magpie/var` |
| `TRIM_APPDEST_SOCK` | 网关 socket | `${TRIM_APPDEST}/app.sock` |
| `TRIM_APPVER` | 应用/面板版本 | 读取 `../manifest` 的 `version`，再回退 `1.0.8` |
| `MAGPIE_REPO` | 上游 Release 仓库 | `https://github.com/yetone/magpie-releases` |
| `MAGPIE_UPDATE_OFF` | 设为 `1` 跳过启动自动更新 | 未设置 |

`cmd/main` 会传递 `GATEWAY_PREFIX=/app/magpie/panel`、`WWW_DIR`、`SOCKET_PATH`、`PANEL_DATA_DIR`、`PANEL_VERSION`、`TRIM_APPDEST`、`TRIM_PKGVAR`、`TRIM_APPNAME` 给面板进程；Web 代理使用 `WEB_PROXY_SOCKET`、`WEB_PROXY_HOST`、`WEB_PROXY_PORT`。magpie 进程保留原有 `HOME`、XDG、`MAGPIE_WEB_KEY` 和 Bun 解析逻辑。

## 5. HTTP 路由与网关适配

### 5.1 前缀处理

`PanelHandler._normalize_path()` 处理：

- `/app/magpie/panel` → `308` 重定向到 `/app/magpie/panel/`（保留 query）。
- `/app/magpie/panel/...` → 剥掉前缀后路由到面板。
- `/app/magpie/...` → 由 `web.sock` 原始代理到 `127.0.0.1:3430`。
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

1. `PANEL_MAGPIE_APP_DIR`（测试覆盖）或 `TRIM_APPDEST` 的父目录或 `/var/apps/magpie`。
2. 若 `app_root/target/magpie` 存在，`target=app_root/target`；否则回退 `app_root`。
3. 二进制：`PANEL_MAGPIE_BIN` 或 `target/magpie`。
4. manifest：`app_root/manifest`，回退 `target/manifest`。
5. 数据目录：`PANEL_MAGPIE_DATA_DIR` / `TRIM_PKGVAR` → `app_root/var`（解析软链）→ `/vol*/@appdata/magpie` 第一个 → `/vol1/@appdata/magpie`。

### 6.2 运行状态、PID、版本

`collect_status()` 顺序：

1. `GET http://127.0.0.1:3425/`（`PANEL_MAGPIE_GATEWAY_URL` 可覆盖，回环请求绕过代理）。
   - 返回 `name="magpie"` 时视为 `healthy`。
   - 读取 `version`、`pid`、`serves`、`models`。
2. 读取 `<data>/home/.config/magpie/gateway.json`，用于回退 PID、版本、`started`、`serves`。
3. 读取 `<data>/app.pid`。
4. 扫描 `/proc/<pid>/cmdline`，匹配 magpie 二进制路径或 `magpie` 进程；排除 `panel/server.py` / `magpie-panel`。
5. 健康状态：
   - `healthy`：网关 `/` 返回 magpie
   - `degraded`：PID 存活但网关无响应
   - `stopped`：无有效进程

版本优先级：

1. 网关 `/` 的 `version`
2. 匹配当前 PID 的 `gateway.json.version`
3. 执行 `magpie --version`（最小环境、2 秒超时，按 mtime/size 缓存）

包版本来自 manifest，绝不与运行版本混用。面板内部名称是 `magpie-panel`，应用 `appname` 是 `magpie`。

### 6.3 CPU、内存、运行时间

- `/proc/<pid>/stat` 字段解析：`utime`、`stime`、`num_threads`、`starttime`、`vsize`、`rss`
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
- 局域网地址：`host_lan_ip()` 通过 UDP 默认路由探测 IPv4（失败时回退主机解析）；`web.lan_url` 始终可用；`gateway.lan_url` 只在 `gateway.json.addr` 为 `0.0.0.0:*` / `[::]:*` 时给出。

## 7. 更新检查

代码位置：`_fetch_update_data()`、`check_updates()`、`finalize_update()`。

### 7.1 检查对象

1. **上游内核**：`yetone/magpie-releases/releases/latest`
2. **fnOS 应用包**：只查询发布仓库 `FPK_REPO` 的 Releases；在**包含主包资产**（`magpie-<ver>-fnos-{x86,arm64}.fpk`）的 Release 中按资产版本取最高者

`FPK_REPO` 默认 `FateLightX/magpie-fnos`（`PANEL_FPK_REPO`）。原 `YUNXI-fi` 仓库只作历史参考，不参与更新判断。

面板已合并进 fpk，因此不再单独检查 `magpie-dashboard-*.fpk`。旧独立面板 Release 只作历史，不会参与主包版本比较。API 仍保留 `update.panel` 字段以兼容旧调用方，其 `latest` / `release_url` / `asset_url` 与 `update.fnos` 一致。

### 7.2 资产选择

- 主包：
  - x86：文件名以 `magpie-` 开头、以 `.fpk` 结尾、含 `x86`，且排除 `magpie-dashboard-` 前缀
  - arm：同上但含 `arm64`
  - 版本从文件名正则 `magpie-(\d+(?:\.\d+)*)-fnos-` 提取
- 版本比较：`parse_version()` 去 `v`、按数字段比较；`None` 表示未知

### 7.3 缓存与并发

- 缓存文件：`<PANEL_DATA_DIR>/update-cache.json`，原子写入，0600。
- TTL：`PANEL_UPDATE_CACHE_SECONDS`（默认 600s）；手动检查绕过 TTL，但受 `PANEL_UPDATE_MIN_INTERVAL`（默认 5s）限制。
- 最多两个 GitHub Releases 页面请求并发执行（发布仓库 latest、上游 latest），再对 fnOS 主包资产做一次 HEAD；任一失败仍返回另一部分结果，`ok=false` 并写 `error`。
- 服务端串行化 `check_updates`（`_update_lock`）；`save_update_cache` 另有锁。
- 前端打开后若缓存缺失或超过 10 分钟自动静默检查一次；手动按钮始终可触发。

### 7.4 安全边界

- 只访问固定 GitHub Releases 页面和资产 URL，无用户输入 URL，无 SSRF。
- 不调用 GitHub REST API，不使用 token，不受未登录 60 次/小时 API 限额影响。
- 不调用 magpie 的更新接口或二进制；检查结果只用于展示和跳转 Release 页面。

## 8. 前端数据绑定

`panel/app/www/app.js`：

- `applyStatus(status)`：更新版本、资源、架构、服务、依赖、路径、更新区。
- `renderUpdate(update)`：渲染两张更新卡（magpie 内核 / fnOS 应用包）；面板版本合并进 fnOS 应用包卡。
- `fetchStatus()`：`GET ./api/status`，3 秒轮询，页面隐藏时暂停。
- `checkUpdates(silent)`：`POST ./api/check-update`，按钮检查或首次自动检查。
- 所有动态文本使用 `textContent`；链接经 `safeUrl()` 只允许 http/https。
- Web 界面链接：`http://<当前浏览器 hostname>:<port>/`；首次登录可能需要安装时密钥（面板不读 `web.key`）。

## 9. 降级与失败模式

| 场景 | 行为 |
|------|------|
| magpie 停止 | 状态 `stopped`；运行版本回退 `gateway.json` 或二进制 `--version`；资源显示 `—` |
| 网关无响应但 PID 存活 | 状态 `degraded`（异常）；仍可读 `/proc` 与二进制信息 |
| 读不到 `gateway.json` | 忽略该文件；用回环网关 + `/proc` 计算 |
| `/proc` 不可读 | CPU/内存/线程为 `null`，前端显示 `—`；版本/服务仍可用 |
| Bun 缺失 | 依赖显示“缺失”，不影响面板自身运行 |
| GitHub 页面/资产请求失败 | 保留旧缓存，`checked_at` 更新、`ok=false`、`error` 显示失败原因 |
| Python 3 缺失 | `cmd/main start` 失败，日志写入 `TRIM_TEMP_LOGFILE` 与 `panel.log` |
| socket 绑定失败 | `server.py` 重试最多 10 次（约 11 秒），失败退出并写日志 |
| 面板进程不健康 | `cmd/main start` 会重启面板；magpie 失败时清理已启动进程 |

## 10. 安全边界

- 面板不读取 `web.key`、`settings.json`，不返回任何密钥。
- 面板只监听 Unix socket（开发模式可回环 TCP），不暴露新的公网端口。
- 静态资源路径做 `resolve()` 越界检查。
- API 除健康检查外强制 `X-Trim-Userid`；不设置 CORS。
- 浏览器端 CSP 禁止外部脚本，数据用 `textContent` 渲染，外链仅允许 http/https。
- 不执行任意命令：只读取文件、`/proc`、回环 HTTP 和固定 GitHub Releases 页面/资产。

## 11. 扩展规则

1. 新增状态字段：`collect_status()` → `app.js` → `docs/panel-api.md` → 测试。
2. 新增 API：`PanelHandler` 路由 → 鉴权 → 文档 → 测试。
3. 修改打包：保持 `appname=magpie`、目录、端口、入口和图标不变；更新 `packaging/manifest` / `packaging/app/ui/config` / `packaging/cmd/main` / `packaging/build.sh`。
4. 修改 UI：保持相对路径 `./` 和 CSP 兼容；同步 `preview/index.html` 与 `preview/preview.png`。
5. 发布前必须运行 `python3 -m unittest discover -s panel/tests -v` 并在 Linux 构建双架构 fpk。
