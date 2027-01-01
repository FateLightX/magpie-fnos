# AGENTS.md

本文件面向直接接手的 AI/工程师。先读本文件，再读 `docs/AI_CONTEXT.md`。

## 1. 仓库是什么

本仓库基于 `YUNXI-fi/magpie-fnos`，只发布**一个** fnOS 应用 `appname=magpie`：

| 目录 | 作用 |
|------|------|
| `packaging/` | 唯一的 fnOS fpk 打包目录：生命周期脚本、fnOS 桌面入口和安装配置；magpie 二进制在启动时自动拉取 |
| `panel/app/` | 内嵌控制面板源码（`server.py` + `www/`），构建时复制到 `app/panel/`，安装后位于 `target/panel/` |
| `panel/tests/` | 面板自动化测试，不进入 fpk |
| `packaging/tests/` | 壳包与生命周期测试，不进入 fpk |
| `docs/` | AI 上下文与 Release 说明 |

- 上游二进制：`https://github.com/yetone/magpie-releases`
- 原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`
- 当前发布仓库：`https://github.com/FateLightX/magpie-fnos`
- 当前版本：`1.0.13`（tag `v1.0.13`）

## 2. 不可破坏的约束

1. **单一 fnOS 内嵌面板 + 3430 端口直连**
   - `packaging/manifest`：`desktop_applaunchname=magpie.panel`、`service_port=3430`、`install_dep_apps=bunjs`、`disable_authorization_path=true`、`checkport=false`；不包含 `micro_app`，避免 fnOS 自动注册 `/app/magpie`。
   - `packaging/app/ui/config` 只有唯一入口 `magpie.panel`：`type=iframe`、`gatewaySocket="app.sock"`、`gatewayPrefix="/app/magpie/panel"`、`url="/app/magpie/panel/"`、`allUsers=true`；不包含 `microApp`。
   - 不恢复隐藏的 `magpie.web`、`/app/magpie` Web 网关入口、`web.sock` 或 `panel/app/web_proxy.py`。
   - 面板静态页只允许 fnOS iframe 加载：浏览器顶层直开（`Sec-Fetch-Dest: document`）返回 403；`/app/magpie` 不注册。
   - magpie 本体始终监听 `0.0.0.0:3430`，保持 3430 端口直连开放；本地模型网关为 `127.0.0.1:3425`。
2. **覆盖原 magpie 应用**
   - 保持 `appname=magpie`、`/var/apps/magpie`、`/var/apps/magpie/target`、`/var/apps/magpie/var` → `/vol1/@appdata/magpie`。
   - 桌面显示名仍为 `magpie`，图标使用原 magpie 图标。
   - 版本递增（当前 `1.0.13`），保证覆盖已安装版本。
3. **生命周期与自动更新**
   - `packaging/cmd/main` 同时启动 magpie 本体（`magpie web --addr 0.0.0.0:3430 --no-open`）和面板（Python 3，`panel/server.py`，监听 `${TRIM_APPDEST}/app.sock`，前缀 `/app/magpie/panel`）。
   - `start` 优先激活 `${TRIM_PKGVAR}/bin/` 中已校验缓存并立即启动 magpie 与面板；已有 `${TRIM_APPDEST}/magpie` 时直接启动，不等待 GitHub 查询。
   - 服务和面板就绪后才启动后台更新进程（`setsid`/`nohup`，单实例锁 `${TRIM_PKGVAR}/bin/update.lock`）：查询 `MAGPIE_REPO`（默认 `https://github.com/yetone/magpie-releases`）的 `/releases/latest`，下载 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS`，校验 SHA-256 后写入版本化缓存，下次 `start` 自动激活。
   - 首次安装且没有二进制/缓存时才同步下载并激活；超时默认查询 10 秒、单文件下载 90 秒（`MAGPIE_QUERY_MAX_TIME` / `MAGPIE_DOWNLOAD_MAX_TIME` 可覆盖）；失败保留旧二进制或启动失败并清理进程。
   - `MAGPIE_UPDATE_OFF=1` 可跳过自动更新；`MAGPIE_REPO` 可覆盖仓库地址。
   - `status` 检查 magpie 进程、3430 端口、面板进程和 `/api/health`；`stop` 停止面板与 magpie，并清理 `app.pid`、`panel.pid`、`app.sock`。
   - 启动时清理旧版遗留的 `web-proxy.pid`、`web.sock` 和旧 web proxy 进程；不要删除 `target/panel/`。
   - 保持 `wizard/install` 的密钥流程和 `config/privilege` 的 `run-as: package`。
   - 面板不得写入 magpie 配置或二进制，不读取/返回 `web.key`、`settings.json`；`/api/*` 除 `/api/health` 外要求 `X-Trim-Userid`（仅本地测试可 `PANEL_ALLOW_NO_AUTH=1`）。
4. **版本与发布**
   - `packaging/VERSION`、`packaging/manifest` 的 `version`、Git tag、Release 资产名一致：`v<version>` / `magpie-<version>-fnos-{x86,arm64}.fpk`。
   - `dist/SHA256SUMS` 使用 basename 条目；发布资产为两个 fpk + `SHA256SUMS`。
   - 已发布 tag 不得复用或重打；需要修改时递增版本。
   - `dist/`、`*.fpk` 不入库。

## 3. 关键文件地图

| 文件 | 职责 |
|------|------|
| `packaging/VERSION` | 当前壳包版本单一来源 |
| `packaging/manifest` | 应用元数据、3430、`magpie.panel`、bunjs（无 `micro_app`） |
| `packaging/app/ui/config` | 唯一 fnOS 桌面入口 `magpie.panel` → `/app/magpie/panel/`（`app.sock`） |
| `packaging/cmd/main` | magpie 本体生命周期、快速启动、后台更新与二进制缓存、内嵌面板、旧 web proxy 清理 |
| `packaging/build.sh` | Linux 下双架构壳包构建，嵌入面板、不下载/嵌入 magpie 二进制 |
| `panel/app/server.py` | Python 3 标准库面板后端：静态页、状态采集、更新检查、鉴权 |
| `panel/app/www/` | 面板静态资源 |
| `panel/tests/test_server.py` | 面板健康检查、鉴权、前缀与静态资源测试 |
| `packaging/tests/test_shell.py` | 壳包元数据、包内容、快速启动、后台更新缓存、首次下载、内嵌面板与旧 web proxy 清理测试 |

## 4. 常用命令

```bash
# 语法检查
bash -n packaging/cmd/main packaging/build.sh packaging/cmd/upgrade_init packaging/cmd/upgrade_callback
python3 -m py_compile panel/app/server.py panel/tests/test_server.py packaging/tests/test_shell.py

# 全量测试
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s packaging/tests -v
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s panel/tests -v

# Linux 构建（fnpack 为 Linux 二进制）
bash packaging/build.sh

# 解包检查
tar -xOzf dist/fnos-x86/magpie-1.0.13-fnos-x86.fpk manifest
tar -tzf dist/fnos-x86/magpie-1.0.13-fnos-x86.fpk
```

## 5. 发布流程

1. 递增 `packaging/VERSION` 与 `packaging/manifest` 的 `version`，更新测试中的版本断言。
2. 运行 `bash -n`、测试与语法检查。
3. Linux 执行 `bash packaging/build.sh`（macOS 可在 Lima VM 的 `/tmp` 中构建后复制回 `dist/`）。
4. 提交并推送 `origin master`。
5. 新建并推送 `v<version>` tag，执行：
   ```bash
   gh release create v<version> \
     --repo FateLightX/magpie-fnos \
     --title "v<version> · magpie" \
     --notes-file docs/releases/v<version>.md \
     --latest \
     dist/fnos-x86/magpie-<version>-fnos-x86.fpk \
     dist/fnos-arm64/magpie-<version>-fnos-arm64.fpk \
     dist/SHA256SUMS
   ```
6. 回下载校验 `shasum -a 256 -c SHA256SUMS`，确认 manifest 中 `appname=magpie`、版本正确、包含 `magpie.panel` iframe 且无 `web.sock` / `web_proxy.py`。
