# AGENTS.md

本文件面向直接接手的 AI/工程师。先读本文件，再读 `docs/AI_CONTEXT.md`。

## 1. 仓库是什么

本仓库基于 `YUNXI-fi/magpie-fnos`，当前只发布**一个** fnOS 应用：

| 目录 | 作用 |
|------|------|
| `packaging/` | 唯一的 fnOS fpk 打包目录：`appname=magpie` 壳包，包含生命周期脚本和控制面板；magpie 二进制在启动时自动拉取上游最新版 |
| `panel/app/` | 内嵌控制面板源码（`server.py` + `www/`），构建时复制到工作目录 `app/panel/`，安装后位于 `target/panel/` |
| `panel/tests/` | 自动化测试，不进入 fpk |
| `preview/` | 静态 UI 设计预览，不进入 fpk |
| `docs/` | AI 上下文、架构、API、开发发布与 Release 说明 |

- 上游二进制：`https://github.com/yetone/magpie-releases`
- 原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`
- 当前发布仓库：`https://github.com/FateLightX/magpie-fnos`
- 当前发布版本：`1.0.8`（tag `v1.0.8`）
- 历史 `v1.0.0` / `v1.0.1` 是旧的独立 `magpie-dashboard` 面板包，仅作历史记录；不要再新增独立面板应用。

## 2. 不可破坏的约束

1. **覆盖原 magpie 应用，不另建 app**
   - 保持 `appname=magpie`、`/var/apps/magpie`、`/var/apps/magpie/target`、`/var/apps/magpie/var` → `/vol1/@appdata/magpie`。
   - 保持 Web 端口 `3430`、本地网关 `127.0.0.1:3425`；桌面默认入口 `magpie.panel`。
   - 应用图标和面板图标都使用原 magpie 图标，不另画。
   - 新包版本必须高于已安装的原包版本（原仓库最新为 `0.1.4409`），这样 fnOS 才会执行覆盖升级。
2. **单包结构**
   - `packaging/manifest`：`service_port=3430`、`install_dep_apps=bunjs`、`micro_app=true`、`checkport=false`、`disable_authorization_path=true`、`desktop_applaunchname=magpie.panel`。
   - `packaging/app/ui/config`：
     - `magpie.panel`（桌面默认）：`gatewaySocket=app.sock`、`gatewayPrefix=/app/magpie/panel`、`url=/app/magpie/panel/`
     - `magpie.web`（隐藏入口）：`gatewaySocket=web.sock`、`gatewayPrefix=/app/magpie`、`url=/app/magpie/`
   - `web.sock` 由 `panel/app/web_proxy.py` 做 Unix socket 到 `127.0.0.1:3430` 的原始 TCP 代理，支持 HTTP/WebSocket。
   - `packaging/build.sh` 构建 `x86` / `arm` 两个架构的**壳包**，产物为 `dist/fnos-x86/magpie-<version>-fnos-x86.fpk` 与 `dist/fnos-arm64/magpie-<version>-fnos-arm64.fpk`；包内不再内置 magpie 二进制。
   - `panel/app/server.py` 和 `panel/app/www/` 只能通过 `packaging/build.sh` 复制到构建工作目录 `app/panel/`（安装后 `target/panel/`），不要恢复 `panel/manifest`、`panel/build.sh`、`panel/cmd/` 等独立包脚手架。
3. **生命周期**
   - `packaging/cmd/main` 同时启动：
     1. 启动前查询 `yetone/magpie-releases/releases/latest`，下载 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS`，校验后替换 `${TRIM_APPDEST}/magpie`；网络/校验失败保留旧二进制继续启动（`MAGPIE_UPDATE_OFF=1` 可跳过，`MAGPIE_REPO` 可覆盖仓库地址）。
     2. Web 代理：Python 3 运行 `app/panel/web_proxy.py`，监听 `${TRIM_APPDEST}/web.sock`，转发到 `127.0.0.1:3430`。
     3. magpie：`magpie web --addr 0.0.0.0:3430 --no-open`，保持 `HOME` / XDG 目录在应用数据目录下，保留 `web.key` 逻辑。
     4. 面板：Python 3 运行 `app/panel/server.py`，监听 `${TRIM_APPDEST}/app.sock`，前缀 `/app/magpie/panel`。
   - `status` 必须同时确认 magpie 进程、3430 端口、Web 代理、面板进程和 `/api/health` 200；`stop` 同时停止全部。
   - 不修改 `wizard/install` 的密钥流程和 `config/privilege` 的 `run-as: package`。
4. **只读与安全**
   - 面板不得写入 magpie 配置或二进制，不读取/返回 `web.key`、`settings.json` 或任何密钥。
   - 不执行 `magpie update`、`magpie update --force` 或 `/api/update/install`。
   - 面板只监听 `${TRIM_APPDEST}/app.sock`；开发模式可通过 `PANEL_PORT` 绑定 `127.0.0.1`。
   - `/api/*` 除 `/api/health` 外必须校验 `X-Trim-Userid`；`PANEL_ALLOW_NO_AUTH=1` 仅限本地测试。
   - 浏览器端不引入外链脚本/CDN；动态文本用 `textContent`；外链只允许 http/https。
5. **版本与发布**
   - `packaging/VERSION`、`packaging/manifest` 的 `version`、Git tag、Release 资产名一致：`v<version>` / `magpie-<version>-fnos-{x86,arm64}.fpk`。
   - `SHA256SUMS` 使用 basename 条目，发布资产上传到同一个 GitHub Release，用户下载到同目录后可直接校验。
   - 已发布 tag 不得复用或重打；需要修复时递增版本。
   - `dist/`、`*.fpk` 不入库。

## 3. 推荐阅读顺序

1. `docs/AI_CONTEXT.md`（一页速览）
2. `docs/panel-architecture.md`（单包架构、生命周期、数据采集、更新检查）
3. `docs/panel-api.md`（JSON 契约与错误码）
4. `docs/panel-development.md`（开发、测试、构建、发布、排障）
5. 代码：
   - `packaging/manifest`、`packaging/app/ui/config`、`packaging/build.sh`
   - `packaging/cmd/main`
   - `panel/app/server.py`
   - `panel/app/www/app.js`、`panel/app/www/index.html`
   - `panel/tests/test_server.py`

## 4. 关键文件地图

| 文件 | 职责 |
|------|------|
| `packaging/VERSION` | 当前 fpk 版本单一来源 |
| `packaging/manifest` | fnOS 应用元数据、端口、平台、依赖、微应用开关 |
| `packaging/app/ui/config` | 桌面入口 `magpie.panel`（`/app/magpie/panel/`）与隐藏 Web 入口 `magpie.web`（`/app/magpie/`） |
| `packaging/cmd/main` | 同一应用生命周期：启动/停止 magpie 与面板 |
| `packaging/build.sh` | 嵌入面板/Web 代理、双架构 `fnpack` 壳包构建与校验和（不下载 magpie 二进制） |
| `panel/app/web_proxy.py` | Unix socket → `127.0.0.1:3430` 原始 TCP 代理 |
| `panel/app/server.py` | Python 3 标准库后端：静态页、状态采集、更新检查、鉴权 |
| `panel/app/www/` | 面板静态资源（`index.html` / `app.css` / `app.js` / `assets`） |
| `panel/tests/test_server.py` | 23 项单元/集成/生命周期/打包测试（含自动下载、LAN 地址、缓存清理、DOM 绑定和 Web 代理） |
| `panel/README.md` | 面板功能与运行说明 |
| `preview/index.html` | 静态 UI 设计预览（模拟数据） |
| `docs/` | AI 上下文、架构、API、开发发布、Release 说明 |

## 5. 常用命令

```bash
# 语法检查
bash -n packaging/cmd/main packaging/build.sh
python3 -m py_compile panel/app/server.py panel/tests/test_server.py
node --check panel/app/www/app.js

# 全量测试（macOS/Linux）
python3 -m unittest discover -s panel/tests -v

# 构建 fpk（需要 Linux；fnpack 为 Linux 二进制）
bash packaging/build.sh
# 产物：
# dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk
# dist/fnos-arm64/magpie-1.0.8-fnos-arm64.fpk
# dist/SHA256SUMS

# 解包检查
tar -tzf dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk
tar -xOzf dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk manifest
tar -xOzf dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk app.tgz | tar -tzf -
```

本地运行面板后端（不经过 fnOS 网关，仅开发用）：

```bash
PANEL_PORT=8788 PANEL_ALLOW_NO_AUTH=1 \
WWW_DIR="$PWD/panel/app/www" PANEL_DATA_DIR=/tmp/magpie-panel \
GATEWAY_PREFIX=/app/magpie/panel \
python3 panel/app/server.py
# 打开 http://127.0.0.1:8788/
```

## 6. 运行契约速查

- `packaging/cmd/main` 读取：`TRIM_APPNAME`、`TRIM_APPDEST`、`TRIM_PKGVAR`、`TRIM_APPDEST_SOCK`、`TRIM_APPVER`。
- 服务端关键环境变量：`GATEWAY_PREFIX`、`WWW_DIR`、`SOCKET_PATH`、`PANEL_DATA_DIR`、`PANEL_VERSION`、`PANEL_FPK_REPO`、`PANEL_GITHUB_BASE`；Web 代理使用 `WEB_PROXY_SOCKET`、`WEB_PROXY_HOST`、`WEB_PROXY_PORT`。
- 测试/开发可覆盖：`PANEL_MAGPIE_APP_DIR`、`PANEL_MAGPIE_DATA_DIR`、`PANEL_MAGPIE_BIN`、`PANEL_MAGPIE_GATEWAY_URL`、`PANEL_MAGPIE_WEB_PORT`、`PANEL_BUN_BIN`、`PANEL_PROC_ROOT`、`PANEL_ALLOW_NO_AUTH`、`PANEL_PORT`。
- 数据来源：
  - 运行版本/PID/模型数：`GET http://127.0.0.1:3425/`（回环）
  - 应用包版本/依赖：`/var/apps/magpie/manifest`
  - 启动时间：`gateway.json` 的 `started`，回退 `/proc/<pid>/stat` + `/proc/uptime`
  - CPU/内存：`/proc/<pid>/stat`、`/proc/<pid>/status`
  - 架构：`uname -m` + ELF 头（`e_machine` / `PT_INTERP`）
  - Bun：`/var/apps/bunjs/target/bin/bun` 或 `/var/apps/*/target/bin/bun`
- 局域网地址：服务端 `host_lan_ip()` 通过 UDP 默认路由探测 IPv4；`web.lan_url` 用于打开 Web，`gateway.lan_url` 用于复制网关（仅网关监听 `0.0.0.0/[::]` 时）。
- 面板内部名称是 `magpie-panel`，但应用 `appname` 始终是 `magpie`。

## 7. 版本与更新语义

- 运行版本（`magpie.version`）来自本地网关或二进制，不等于应用包版本（壳包版本）。
- 应用包版本（`magpie.package_version`）来自 `/var/apps/magpie/manifest`。
- 面板版本（`panel.version`）跟随 fpk 版本（`TRIM_APPVER` / manifest）。
- 上游内核：`yetone/magpie-releases` 最新 Release；`cmd/main start` 会自动下载并替换二进制。
- fnOS 应用包：只从当前发布仓库 `FateLightX/magpie-fnos` 中含 `magpie-<ver>-fnos-{x86,arm64}.fpk` 主包资产的 Release 获取；不再回退到原 `YUNXI-fi` 旧包。
- 旧 `magpie-dashboard-*.fpk` Release 只作历史，不参与主包更新判断。
- API 的 `update.panel` 与 `update.fnos` 指向同一个合并包版本（兼容旧字段）；前端只显示“magpie 内核”和“fnOS 应用包”两张卡。
- 检查更新只读、缓存 600 秒，不触发 magpie 自更新。
- 更新检查走 GitHub Releases 页面重定向和资产 HEAD，不调用 REST API，不受 60 次/小时未登录 API 限额影响。

## 8. 修改检查清单

- **加字段**：`collect_status` → `app.js applyStatus/renderUpdate` → `docs/panel-api.md` → `panel/tests/test_server.py`。
- **加 API**：`PanelHandler` 路由 → 鉴权 → 响应 schema → 文档 → 测试（含 401/200）。
- **改 UI**：保持相对路径 `./`（面板挂在 `/app/magpie/panel/`），不要引入外部 CDN；同步 `preview/index.html`，必要时重生成 `preview/preview.png`。
- **改打包**：检查 `packaging/manifest`、`packaging/app/ui/config`、`packaging/cmd/main`、图标复用；Linux 运行 `bash packaging/build.sh` 并解包核对。
- **发布**：递增 `packaging/VERSION` 与 `packaging/manifest` → 测试 → 构建 → 校验 SHA-256 → commit → tag `v<version>` → GitHub Release 上传两个 fpk + `SHA256SUMS` → 验证 Release 资产 digest。

## 9. 已知限制

- fnOS 默认 Python 3 由 `packaging/cmd/main` 按候选路径探测；无 Python 3 时面板无法启动。
- fnOS 可能跳过同版本 fpk 安装；重建同版本需递增版本或使用开发环境 `hot-apply`。
- magpie 的“使用本地模型查找”会加载 `astrlink-guard` ONNX 模型，可能在多线程请求下产生 CPU 峰值；只需要规则脱敏时应关闭该开关，保留 `redact` / `redactPersonal`。
- 本仓库验证环境不含真机 fnOS 安装；发布前建议在目标 NAS 上完成覆盖升级、`/app/magpie/panel/` 面板访问、`/app/magpie/` Web 访问和原 magpie 网页/网关回归检查。
