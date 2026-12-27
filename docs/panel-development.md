# Panel Development Guide

## 1. 环境要求

- Python 3（fnOS 端由 `panel/cmd/main` 探测 `/var/apps/python312/target/bin/python3`、`/var/apps/python3/target/bin/python3`、`/usr/bin/python3` 等）
- Node.js（仅用于 `node --check panel/app/www/app.js`）
- Bash、curl、tar（Linux 构建 fpk）
- `fnpack 1.2.3`（`panel/build.sh` 在 Linux 上自动下载到 `~/.cache/magpie-fpk`）
- Git

说明：`fnpack` 是 Linux amd64 二进制；macOS 本地不能直接运行，需使用 Linux、CI 或 Lima/Colima 虚拟机。测试时可设置 `FNPACK` 指向假脚本验证构建流程。

## 2. 仓库与远端

```text
origin   https://github.com/FateLightX/magpie-fnos     # 发布仓库
upstream https://github.com/YUNXI-fi/magpie-fnos              # 原始打包仓库（只读参考）
```

- `packaging/`：原 magpie 打包，保持不变。
- `panel/`：面板伴生 fpk。
- `preview/`：静态设计预览，不进 fpk。
- `docs/`：开发与 AI 文档。

## 3. 快速开始

### 3.1 查看静态 UI 预览

```bash
python3 -m http.server 8000 -d preview
# 打开 http://127.0.0.1:8000/
```

### 3.2 本地运行面板后端

不需要 fnOS 网关，使用 TCP 回环端口：

```bash
PANEL_PORT=8788 PANEL_ALLOW_NO_AUTH=1 \
WWW_DIR="$PWD/panel/app/www" PANEL_DATA_DIR=/tmp/magpie-dashboard \
GATEWAY_PREFIX=/app/magpie-dashboard \
python3 panel/app/server.py

curl http://127.0.0.1:8788/api/health
curl http://127.0.0.1:8788/api/status
curl -X POST -d '{}' http://127.0.0.1:8788/api/check-update
```

在 macOS 上 `/proc` 不存在，CPU/内存等字段会显示 `—`；版本、依赖与 UI 仍可调试。需要完整模拟可参考 `panel/tests/test_server.py` 的 `BaseFixture`。

### 3.3 在目标 NAS 上开发

1. Linux 构建 fpk：`bash panel/build.sh`
2. 传输到 NAS：`scp dist/fnos-all/magpie-dashboard-1.0.0-fnos-all.fpk <user>@<nas>:/tmp/`
3. 安装：`sudo /usr/local/bin/appcenter-cli install-fpk /tmp/magpie-dashboard-1.0.0-fnos-all.fpk`
4. 打开 fnOS 桌面「magpie 面板」或访问 `https://<nas>:5667/app/magpie-dashboard/`
5. 查看日志：`/vol1/@appdata/magpie-dashboard/panel.log`
6. 手动生命周期：
   ```bash
   sudo /var/apps/magpie-dashboard/cmd/main status
   sudo /var/apps/magpie-dashboard/cmd/main restart
   ```
   不要直接用 root 手动启动 `server.py`，否则会改变数据/socket 属主；优先通过应用中心或 `appcenter-cli start/stop`。

## 4. 测试

```bash
bash -n panel/cmd/main panel/build.sh
python3 -m py_compile panel/app/server.py
node --check panel/app/www/app.js
python3 -m unittest discover -s panel/tests -v
```

当前测试（13 项）：

- 版本比较、依赖解析、ELF 解析、`/proc/<pid>/stat` 解析
- `collect_status`：网关/PID/版本/内存/CPU/架构/Bun/Web 可达性
- 更新检查：上游/原包/面板资产区分，面板 Release 不误判为主包更新
- Unix socket HTTP：健康检查、401 鉴权、status、静态文件、308 前缀重定向、路径穿越、check-update
- `cmd/main` 生命周期：start → status → socket API → stop → status=3
- 打包检查：manifest/ui config/原 `packaging/` 未改动/假 fnpack 构建

## 5. 构建 fpk

Linux 环境：

```bash
bash panel/build.sh
```

可选环境变量：

- `PKG_VERSION`：覆盖 `panel/VERSION`
- `FNPACK`：指定 fnpack 可执行文件
- `FNPACK_CACHE`：fnpack 缓存目录（默认 `~/.cache/magpie-fpk`）

输出：

```text
dist/fnos-all/magpie-dashboard-<version>-fnos-all.fpk
dist/fnos-all/SHA256SUMS
```

验证：

```bash
(cd dist/fnos-all && shasum -a 256 -c SHA256SUMS)
tar -tzf dist/fnos-all/magpie-dashboard-1.0.0-fnos-all.fpk
tar -xOzf dist/fnos-all/magpie-dashboard-1.0.0-fnos-all.fpk app.tgz | tar -tzf -
```

检查点：

- 外层包含 `manifest`、`app.tgz`、`cmd/main`、`config/privilege`、`ICON.PNG`、`ICON_256.PNG`
- `app.tgz` 内包含 `server.py`、`www/`、`ui/config`、`ui/images/icon_*.png`，不含 `tests/`、`preview/`、`__pycache__`
- `manifest` 中 `platform=all`、`micro_app=true`、`checkport=false`、无 `service_port`、`desktop_applaunchname=magpie-dashboard.main`
- `ui/config` 仅一个入口，`gatewaySocket=app.sock`、`gatewayPrefix=/app/magpie-dashboard`、`url=/app/magpie-dashboard/`
- 图标与 `packaging/ICON*.PNG` 哈希一致

## 6. 开发修改指南

### 6.1 新增状态字段

1. `panel/app/server.py` 的 `collect_status()` 增加字段，缺失值返回 `null`。
2. `panel/app/www/app.js` 的 `applyStatus()` 使用 `textContent` 渲染。
3. 更新 `docs/panel-api.md`、`docs/AI_CONTEXT.md`。
4. 在 `panel/tests/test_server.py` 增加断言。

### 6.2 新增 API

1. `PanelHandler.do_GET` / `do_POST` 添加路由。
2. `/api/*` 必须走 `_authorized()`（`/api/health` 除外）。
3. 返回 JSON，限制请求体，不泄露堆栈/敏感路径。
4. 增加 401/200/405 测试，并更新 API 文档。

### 6.3 修改 UI

- 文件：`panel/app/www/index.html`、`app.css`、`app.js`、`assets/`
- 资源必须用相对路径 `./`，因为页面挂在 `/app/magpie-dashboard/` 下。
- 不使用外部 CDN/脚本；保持 CSP `script-src 'self'` 可运行。
- 改设计后同步 `preview/index.html` 和 `preview/preview.png`（可选）。
- 图标继续使用原 magpie 图标；品牌 logo 放 `assets/`。

### 6.4 修改更新检查

- 上游内核：`yetone/magpie-releases/releases/latest`
- 发布仓库（面板）：`FateLightX/magpie-fnos`（`PANEL_FPK_REPO`）
- 原打包仓库（主包）：`YUNXI-fi/magpie-fnos`（`PANEL_ORIGINAL_FPK_REPO`）
- 主包更新只从包含 `magpie-<version>-fnos-{x86,arm64}.fpk` 资产的 Release 中选择，**不能**拿面板 tag `v1.0.0` 与主包版本 `0.1.4409` 直接比较。
- 检查更新只读，禁止调用 magpie 自更新或自动安装。

### 6.5 修改生命周期/打包

- `panel/cmd/main` 的 `status` 必须返回 0（运行）或非 0（停止），不能无条件 `exit 0`。
- `start` 必须校验进程身份（cmdline 含本应用 `server.py`）+ `/api/health`，避免陈旧 PID 复用。
- socket 位于 `${TRIM_APPDEST}/app.sock`；不要增加 `service_port`。
- `panel/build.sh` 只复制 `app/cmd/config/manifest/图标`，不复制 `tests/`、`preview/`、`__pycache__`。

## 7. 发布流程

1. 更新版本：
   - `panel/VERSION`
   - `panel/manifest` 的 `version` 与 `changelog`
   - 新增 `docs/releases/panel-v<version>.md`
2. 全量测试：
   ```bash
   bash -n panel/cmd/main panel/build.sh
   python3 -m py_compile panel/app/server.py
   node --check panel/app/www/app.js
   python3 -m unittest discover -s panel/tests -v
   ```
3. Linux 构建并校验：
   ```bash
   bash panel/build.sh
   (cd dist/fnos-all && shasum -a 256 -c SHA256SUMS)
   ```
4. 提交并推送：
   ```bash
   git add AGENTS.md README.md docs panel preview .gitignore
   git commit -m "feat(panel): add magpie-dashboard fnOS companion panel"
   git push origin master
   ```
5. 打 tag 并创建 Release：
   ```bash
   git tag -a v1.0.0 -m "magpie-dashboard v1.0.0"
   git push origin v1.0.0
   gh release create v1.0.0 \
     --repo FateLightX/magpie-fnos \
     --title "v1.0.0 · magpie 面板" \
     --notes-file docs/releases/panel-v1.0.0.md \
     dist/fnos-all/magpie-dashboard-1.0.0-fnos-all.fpk \
     dist/fnos-all/SHA256SUMS
   ```
6. 验证 Release：
   ```bash
   gh release view v1.0.0 --repo FateLightX/magpie-fnos \
     --json tagName,isDraft,isPrerelease,assets
   ```
   确认非 draft、非 prerelease，资产包含 fpk 与 SHA256SUMS，且 digest 与本地 `shasum -a 256` 一致。

注意：不要复用/覆盖已发布 tag；fnOS 会跳过同版本安装，修复必须递增版本。

## 8. 排障

| 现象 | 排查 |
|------|------|
| 页面 API 401 | 是否经 fnOS 网关访问；请求是否带 `X-Trim-Userid`；不要在生产设置 `PANEL_ALLOW_NO_AUTH=1` |
| 面板 `Bad Gateway` | `cmd/main status`；`panel.log`；`target/app.sock` 是否存在；`is_app_process` 是否匹配 `server.py` |
| `start` 报 Python 缺失 | 检查 `/usr/bin/python3` 或 `/var/apps/python3*/target/bin/python3` |
| CPU/内存显示 `—` | 面板包用户是否有权限读 `/proc/<pid>/stat|status`；PID 是否正确 |
| 版本显示 `—` | 网关 `127.0.0.1:3425/` 是否可访问；manifest 是否可读；二进制是否可执行 |
| 更新检查失败 | 查看 `lastChecked` tooltip/`update.error`；GitHub 403 为未登录限流，等待或稍后重试 |
| fnOS 提示已安装但未更新 | 同版本重装会被跳过；递增 `panel/VERSION` + `panel/manifest`，或开发环境用 `hot-apply` |
| 打开 Web 界面要求密钥 | 正常；面板不读取 `web.key`，首次需输入安装 magpie 时设置的密钥 |

## 9. 真机 fnOS 验收清单

- [ ] `appcenter-cli install-fpk magpie-dashboard-1.0.0-fnos-all.fpk` 成功
- [ ] 桌面出现「magpie 面板」，图标为原 magpie 图标
- [ ] `/app/magpie-dashboard/` 加载正常，无 401/404
- [ ] 状态显示原 magpie 运行状态、运行版本、包版本、PID、模型数
- [ ] CPU/内存/运行时间/架构/依赖显示正常（无权限字段允许 `—`）
- [ ] 打开 Web 界面、复制网关地址可用
- [ ] 检查更新可显示上游/主包/面板状态，且不会触发 magpie 自更新
- [ ] 停止/启动面板后 socket 自动恢复，原 `/var/apps/magpie` 与 `/vol1/@appdata/magpie` 无变化
- [ ] 卸载面板不影响原 magpie 应用与数据
