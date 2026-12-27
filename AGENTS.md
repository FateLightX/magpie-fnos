# AGENTS.md

本文件面向直接参与开发的 AI/工程师，说明本仓库的边界、硬约束、入口文件和验证命令。先读本文件，再读 `docs/AI_CONTEXT.md`。

## 1. 仓库是什么

本仓库基于 `YUNXI-fi/magpie-fnos`，包含两个 fnOS fpk 目标：

| 目录 | appname | 作用 |
|------|---------|------|
| `packaging/` | `magpie` | 原 magpie 应用打包，保持不动 |
| `panel/` | `magpie-dashboard` | 独立伴生面板（显示名 `magpie`），只读监控原应用 |

- 上游 magpie 二进制：`https://github.com/yetone/magpie-releases`
- 原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`
- 当前发布仓库：`https://github.com/FateLightX/magpie-fnos`
- 当前发布版本：面板 `1.0.1`（tag `v1.0.1`）

## 2. 不可破坏的约束

1. **原应用目录不变**
   - 不得修改 `packaging/` 下的文件（除非用户明确要求改原 magpie 包）。
   - 保持 `appname=magpie`、`/var/apps/magpie`、`/var/apps/magpie/target`、`/var/apps/magpie/var` → `/vol1/@appdata/magpie`、Web 端口 `3430`、本地网关 `127.0.0.1:3425`、桌面入口 `magpie.main`。
2. **面板独立**
   - 面板 `appname=magpie-dashboard`，独立目录 `/var/apps/magpie-dashboard` 与 `/vol1/@appdata/magpie-dashboard`。
   - `platform=all`、`micro_app=true`、`gatewaySocket=app.sock`、`gatewayPrefix=/app/magpie-dashboard`、`url=/app/magpie-dashboard/`、`checkport=false`，不声明 TCP `service_port`。
   - 面板图标必须复用原 magpie 图标，不要另画。
3. **只读与安全**
   - 面板不得写入 magpie 目录，不读取/返回 `web.key`、`settings.json` 或任何密钥。
   - 不执行 `magpie update`、`magpie update --force` 或 magpie 的 `/api/update/install`。
   - 面板只监听 `${TRIM_APPDEST}/app.sock`（开发模式可通过 `PANEL_PORT` 绑定 `127.0.0.1`）。
   - `/api/*` 除 `/api/health` 外必须校验 `X-Trim-Userid`（`PANEL_ALLOW_NO_AUTH=1` 仅限本地测试）。
   - 浏览器端无外链脚本/CDN，所有数据用 `textContent` 写入，外链只允许 http/https。
4. **版本与发布**
   - `panel/VERSION`、`panel/manifest` 的 `version`、Git tag、Release 资产名必须一致：`v<version>` / `magpie-dashboard-<version>-fnos-all.fpk`。
   - 已发布 tag 不得复用或重打；需要修复时递增版本。
   - `dist/` 和 `*.fpk` 不入库；发布时上传到 GitHub Release。

## 3. 推荐阅读顺序

1. `docs/AI_CONTEXT.md`（一页速览）
2. `docs/panel-architecture.md`（组件、数据流、更新检查、安全）
3. `docs/panel-api.md`（JSON 契约与错误码）
4. `docs/panel-development.md`（开发、测试、构建、发布）
5. 代码：
   - `panel/app/server.py`
   - `panel/app/www/app.js`
   - `panel/app/www/index.html`
   - `panel/cmd/main`
   - `panel/build.sh`
   - `panel/tests/test_server.py`

## 4. 关键文件地图

| 文件 | 职责 |
|------|------|
| `panel/manifest` | fnOS 应用元数据、版本、入口、平台、`micro_app` |
| `panel/VERSION` | 面板版本单一来源 |
| `panel/app/ui/config` | 桌面 iframe 入口 + 网关前缀/socket |
| `panel/app/server.py` | Python 3 标准库后端：静态页、状态采集、更新检查、鉴权 |
| `panel/app/www/` | 面板静态资源（`index.html` / `app.css` / `app.js` / `assets`） |
| `panel/cmd/main` | `start / stop / restart / status` 生命周期与健康检查 |
| `panel/build.sh` | 下载/调用 `fnpack 1.2.3` 构建 `platform=all` fpk |
| `panel/tests/test_server.py` | 13 项单元/集成/生命周期/打包测试 |
| `panel/README.md` | 面板使用与构建说明 |
| `preview/index.html` | 静态 UI 设计预览（模拟数据） |
| `docs/` | AI 上下文、架构、API、开发发布、Release 说明 |
| `packaging/` | 原 magpie 打包，**不要修改** |

## 5. 常用命令

```bash
# 语法检查
bash -n panel/cmd/main panel/build.sh
python3 -m py_compile panel/app/server.py
node --check panel/app/www/app.js

# 全量测试（macOS/Linux）
python3 -m unittest discover -s panel/tests -v

# 构建面板 fpk（需要 Linux；fnpack 为 Linux 二进制）
bash panel/build.sh
# 产物：
# dist/fnos-all/magpie-dashboard-1.0.1-fnos-all.fpk
# dist/fnos-all/SHA256SUMS

# 校验构建产物
(cd dist/fnos-all && shasum -a 256 -c SHA256SUMS)
tar -tzf dist/fnos-all/magpie-dashboard-1.0.1-fnos-all.fpk
tar -xOzf dist/fnos-all/magpie-dashboard-1.0.1-fnos-all.fpk app.tgz | tar -tzf -
```

本地运行后端（不经过 fnOS 网关，仅开发用）：

```bash
PANEL_PORT=8788 PANEL_ALLOW_NO_AUTH=1 \
WWW_DIR="$PWD/panel/app/www" PANEL_DATA_DIR=/tmp/magpie-dashboard \
GATEWAY_PREFIX=/app/magpie-dashboard \
python3 panel/app/server.py
# 打开 http://127.0.0.1:8788/
```

## 6. 运行契约速查

- `cmd/main` 读取：`TRIM_APPNAME`、`TRIM_APPDEST`、`TRIM_PKGVAR`、`TRIM_APPDEST_SOCK`、`TRIM_APPVER`。
- 服务端关键环境变量：`GATEWAY_PREFIX`、`WWW_DIR`、`SOCKET_PATH`、`PANEL_DATA_DIR`、`PANEL_VERSION`、`PANEL_FPK_REPO`、`PANEL_ORIGINAL_FPK_REPO`、`PANEL_GITHUB_API`。
- 测试/开发可覆盖：`PANEL_MAGPIE_APP_DIR`、`PANEL_MAGPIE_DATA_DIR`、`PANEL_MAGPIE_BIN`、`PANEL_MAGPIE_GATEWAY_URL`、`PANEL_MAGPIE_WEB_PORT`、`PANEL_BUN_BIN`、`PANEL_PROC_ROOT`、`PANEL_ALLOW_NO_AUTH`、`PANEL_PORT`。
- 数据来源：
  - 运行版本/PID/模型数：`GET http://127.0.0.1:3425/`（回环）
  - 应用包版本/依赖：`/var/apps/magpie/manifest`
  - 启动时间：`gateway.json` 的 `started`，回退 `/proc/<pid>/stat` + `/proc/uptime`
  - CPU/内存：`/proc/<pid>/stat`、`/proc/<pid>/status`
  - 架构：`uname -m` + ELF 头（`e_machine` / `PT_INTERP`）
  - Bun：`/var/apps/bunjs/target/bin/bun` 或 `/var/apps/*/target/bin/bun`
- 版本关系：
  - 原 magpie 包 `0.1.4409` 当前内置二进制 `0.1.4405`，**不能把包版本当运行版本**。
  - 面板同时展示运行版本、应用包版本、面板版本和最新版本。
- 更新检查：
  - 面板自身：`FateLightX/magpie-fnos` 中含 `magpie-dashboard-*.fpk` 的 Release（`PANEL_FPK_REPO`）
  - fnOS 应用包：`YUNXI-fi/magpie-fnos`（及发布仓库）中含 `magpie-<ver>-fnos-*.fpk` 的 Release（`PANEL_ORIGINAL_FPK_REPO`）；仅面板资产的 `v1.0.1` Release 不得与主包 `0.1.4409` 比较
  - 上游内核：`yetone/magpie-releases`
  - 只读、缓存、并发请求；不触发 magpie 自更新。

## 7. 修改检查清单

- **加字段**：`collect_status` → `app.js applyStatus/renderUpdate` → `docs/panel-api.md` → `panel/tests/test_server.py`。
- **加 API**：`PanelHandler` 路由 → 鉴权 → 响应 schema → 文档 → 测试（含 401/200）。
- **改 UI**：保持相对路径 `./`（fnOS 网关前缀 `/app/magpie-dashboard/`），不要引入外部 CDN；更新 `preview/index.html` 时同步设计。
- **改打包**：检查 `panel/manifest`、`panel/app/ui/config`、`cmd/main`、图标复用；Linux 运行 `bash panel/build.sh` 并解包核对。
- **发布**：递增 `panel/VERSION` 与 `panel/manifest` → 测试 → 构建 → 校验 SHA-256 → commit → tag `v<version>` → GitHub Release 上传 fpk + `SHA256SUMS` → 验证 Release 资产 digest。

## 8. 已知限制

- fnOS 默认 Python 3 由 `cmd/main` 按候选路径探测；无 Python 3 时面板无法启动。
- 独立包用户读取 magpie 的 `gateway.json`、`/proc` 可能受权限限制；此时对应字段显示 `—`，不影响网关版本/状态读取。
- 面板自身 fpk 发布前，更新卡显示“预览版”；发布 `magpie-dashboard-*.fpk` 后自动识别。
- fnOS 对同版本 fpk 安装可能静默跳过；重建同版本需递增版本或使用 `hot-apply`。
- 本仓库验证环境不含真机 fnOS 安装；发布前建议在目标 NAS 上完成应用中心安装、`/app/magpie-dashboard/` 网关访问和原 magpie 回归检查。
