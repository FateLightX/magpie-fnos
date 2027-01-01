# Panel Development Guide

## 1. 环境要求

- Python 3（fnOS 端由 `packaging/cmd/main` 探测 `/var/apps/python312/target/bin/python3`、`/var/apps/python3/target/bin/python3`、`/usr/bin/python3` 等）
- Node.js（仅用于 `node --check panel/app/www/app.js`）
- Bash、curl、tar（Linux 构建 fpk）
- `fnpack 1.2.3`（`packaging/build.sh` 在 Linux 上自动下载到 `~/.cache/magpie-fpk`）
- Git

说明：`fnpack` 是 Linux amd64 二进制；macOS 本地不能直接运行，需使用 Linux、CI 或 Lima/Colima 虚拟机。测试时可设置 `FNPACK` 指向假脚本验证构建流程。

## 2. 仓库与远端

```text
origin   https://github.com/FateLightX/magpie-fnos     # 发布仓库
upstream https://github.com/YUNXI-fi/magpie-fnos              # 原始打包仓库（只读参考）
```

- `packaging/`：唯一的 fnOS 壳包打包目录（`appname=magpie`），不内置 magpie 二进制。
- `panel/app/`：内嵌面板源码，构建时进入 `app/panel/`（安装后 `target/panel/`）。
- `panel/tests/`：自动化测试，不进入 fpk。
- `preview/`：静态设计预览，不进入 fpk。
- `docs/`：开发与 AI 文档。

当前没有独立面板包；旧的 `panel/manifest`、`panel/build.sh`、`panel/cmd/` 已删除。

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
WWW_DIR="$PWD/panel/app/www" PANEL_DATA_DIR=/tmp/magpie-panel \
GATEWAY_PREFIX=/app/magpie/panel \
python3 panel/app/server.py

curl http://127.0.0.1:8788/api/health
curl http://127.0.0.1:8788/api/status
curl -X POST -d '{}' http://127.0.0.1:8788/api/check-update
```

在 macOS 上 `/proc` 不存在，CPU/内存等字段会显示 `—`；版本、依赖与 UI 仍可调试。完整模拟可参考 `panel/tests/test_server.py` 的 `BaseFixture`。

### 3.3 在目标 NAS 上开发/覆盖升级

1. Linux 构建 fpk：`bash packaging/build.sh`
2. 传输到 NAS：`scp dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk <user>@<nas>:/tmp/`
3. 安装：`sudo /usr/local/bin/appcenter-cli install-fpk /tmp/magpie-1.0.8-fnos-x86.fpk`
4. 打开 fnOS 桌面「magpie」，或访问 `https://<nas>:5667/app/magpie/panel/`
5. 查看日志：`/vol1/@appdata/magpie/panel.log` 与 `/vol1/@appdata/magpie/service.log`
6. 手动生命周期：
   ```bash
   sudo /var/apps/magpie/cmd/main status
   sudo /var/apps/magpie/cmd/main restart
   ```
   不要直接用 root 手动启动 `server.py`，否则会改变数据/socket 属主；优先通过应用中心或 `appcenter-cli start/stop`。

该 fpk 的 `appname=magpie`，会覆盖升级原 magpie，不新增 `magpie-dashboard` 应用。

## 4. 测试

```bash
bash -n packaging/cmd/main packaging/build.sh
python3 -m py_compile panel/app/server.py panel/app/web_proxy.py panel/tests/test_server.py
node --check panel/app/www/app.js
python3 -m unittest discover -s panel/tests -v
```

当前测试（23 项）：

- 纯函数：版本比较、依赖解析、主包资产识别、ELF 解析、`/proc/<pid>/stat` 解析、面板进程排除
- `collect_status`：网关/PID/版本/包版本/内存/CPU/架构/Bun/Web 可达性/路径
- `read_current_versions` 与 `TRIM_APPDEST` / `TRIM_PKGVAR` 安装布局解析
- 更新检查：合并主包优先、旧 `magpie-dashboard-*.fpk` 不参与、`panel` 兼容字段镜像 `fnos`
- 旧 `YUNXI-fi` 更新缓存自动失效，不再显示旧包链接
- 前端 DOM 绑定检查：所有 `$()` 引用的 id 都存在，且保留旧缓存所需的隐藏兼容节点
- Unix socket HTTP：健康检查、401 鉴权、status、静态文件、308 前缀重定向、路径穿越、check-update
- `packaging/cmd/main` 生命周期：start → status → 再次 start 幂等 → socket API → stop → status=3
- 端口占用时 `start` 失败并清理，不留下面板进程
- 启动自动下载并校验最新 magpie（假仓库 302 + SHA256SUMS）
- 局域网 Web/网关 URL 生成（UDP 地址探测 + wildcard 网关判断）
- Web 代理：Unix socket 原始 TCP 转发（HTTP/WebSocket 基础）
- 打包：壳包无 `magpie` 二进制、manifest/ui config、旧独立脚手架已移除、图标哈希、假 fnpack 双架构构建与 `app.tgz` 内容

## 5. 构建 fpk

Linux 环境：

```bash
bash packaging/build.sh
```

可选环境变量：

- `PKG_VERSION`：覆盖 `packaging/VERSION`
- `FNPACK`：指定 fnpack 可执行文件

输出：

```text
dist/fnos-x86/magpie-<version>-fnos-x86.fpk
dist/fnos-arm64/magpie-<version>-fnos-arm64.fpk
dist/SHA256SUMS
```

`SHA256SUMS` 使用 basename 条目，便于 Release 下载到同一目录后直接校验：

```text
<sha256>  magpie-1.0.8-fnos-x86.fpk
<sha256>  magpie-1.0.8-fnos-arm64.fpk
```

本地构建产物在子目录中，可用以下方式核对：

```bash
tar -tzf dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk
tar -xOzf dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk manifest
tar -xOzf dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk app.tgz | tar -tzf -
```

发布后下载三个资产到同一目录再校验：

```bash
shasum -a 256 -c SHA256SUMS
```

检查点：

- 外层包含 `manifest`、`app.tgz`、`cmd/main`、`config/privilege`、`ICON.PNG`、`ICON_256.PNG`、`wizard/install`
- `app.tgz` 内不包含 `magpie` 二进制（启动时自动下载），包含 `panel/server.py`、`panel/web_proxy.py`、`panel/www/`、`ui/config`、`ui/images/icon_*.png`
- `app.tgz` 不包含 `panel/manifest`、`tests/`、`preview/`、`__pycache__`
- x86 manifest：`appname=magpie`、`version=1.0.8`、`platform=x86`、`service_port=3430`、`micro_app=true`、`checkport=false`、`desktop_applaunchname=magpie.panel`
- arm manifest：`platform=arm`
- `ui/config` 有两个入口：`magpie.panel`（`app.sock`、`/app/magpie/panel/`）与隐藏的 `magpie.web`（`web.sock`、`/app/magpie/`）
- 图标与 `packaging/ICON*.PNG` / `panel/app/www/assets/magpie-icon.png` 哈希一致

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
- 资源必须用相对路径 `./`，因为页面挂在 `/app/magpie/panel/` 下。
- 不使用外部 CDN/脚本；保持 CSP `script-src 'self'` 可运行。
- 改设计后同步 `preview/index.html` 和 `preview/preview.png`。
- 图标继续使用原 magpie 图标；品牌 logo 放 `assets/`。
- 更新区只保留“magpie 内核”和“fnOS 应用包”两张卡，避免重复展示面板版本。

### 6.4 修改更新检查

- 上游内核：`yetone/magpie-releases/releases/latest`
- 发布仓库：`FateLightX/magpie-fnos`（`PANEL_FPK_REPO`）
- 原打包仓库：`YUNXI-fi/magpie-fnos`（仅参考，不参与 fnOS 包更新）
- 主包只从包含 `magpie-<version>-fnos-{x86,arm64}.fpk` 资产的 Release 中选择；旧 `magpie-dashboard-*.fpk` 不参与。
- 检查更新只读，禁止调用 magpie 自更新或自动安装。

### 6.5 修改生命周期/打包

- `packaging/cmd/main` 的 `status` 必须返回 0（运行）或 3（停止），且同时检查 magpie 与面板。
- `start` 必须校验进程身份（cmdline 含 `panel/server.py` / magpie 二进制）+ `/api/health`，避免陈旧 PID 复用。
- socket 位于 `${TRIM_APPDEST}/app.sock`；不要新增独立面板应用或额外公网端口。
- `packaging/build.sh` 复制 `packaging/` 全部内容，并额外把 `panel/app/server.py` 与 `panel/app/www/` 放入 `app/panel/`；不要把 `panel/tests/`、`preview/`、`__pycache__` 打进包。
- 保持 `appname=magpie`、`/var/apps/magpie`、`/vol1/@appdata/magpie`、`3430`、`3425`；桌面默认入口 `magpie.panel`。
- Web 入口 `/app/magpie` 由 `web.sock` → `web_proxy.py` → 3430；面板入口 `/app/magpie/panel` 由 `app.sock` 提供。

## 7. 发布流程

1. 更新版本：
   - `packaging/VERSION`
   - `packaging/manifest` 的 `version`
   - 新增 `docs/releases/panel-v<version>.md`
2. 全量测试：
   ```bash
   bash -n packaging/cmd/main packaging/build.sh
   python3 -m py_compile panel/app/server.py panel/tests/test_server.py
   node --check panel/app/www/app.js
   python3 -m unittest discover -s panel/tests -v
   ```
3. Linux 构建并解包校验：
   ```bash
   bash packaging/build.sh
   tar -xOzf dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk manifest | grep -E '^(appname|version|platform)='
   ```
4. 提交并推送：
   ```bash
   git add AGENTS.md README.md llms.txt docs panel preview packaging
   git commit -m "feat: 将控制面板合并进 magpie 应用并覆盖原 magpie fpk"
   git push origin master
   ```
5. 打 tag 并创建 Release：
   ```bash
   git tag -a v1.0.8 -m "magpie v1.0.8"
   git push origin v1.0.8
   gh release create v1.0.8 \
     --repo FateLightX/magpie-fnos \
     --title "v1.0.8 · magpie" \
     --notes-file docs/releases/panel-v1.0.8.md \
     dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk \
     dist/fnos-arm64/magpie-1.0.8-fnos-arm64.fpk \
     dist/SHA256SUMS
   ```
6. 验证 Release：
   ```bash
   gh release view v1.0.8 --repo FateLightX/magpie-fnos \
     --json tagName,isDraft,isPrerelease,assets
   ```
   确认非 draft、非 prerelease，资产包含两个 fpk 与 `SHA256SUMS`，且 digest 与本地 `shasum -a 256` 一致。

注意：不要复用/覆盖已发布 tag；fnOS 会跳过同版本安装，修复必须递增版本。

## 8. 排障

| 现象 | 排查 |
|------|------|
| 页面 API 401 | 是否经 fnOS 网关访问；请求是否带 `X-Trim-Userid`；不要在生产设置 `PANEL_ALLOW_NO_AUTH=1` |
| 面板 `Bad Gateway` | `packaging/cmd/main status`；`panel.log`；`target/app.sock` 是否存在；`panel_running` 是否匹配 `panel/server.py` |
| `start` 报 Python 缺失 | 检查 `/usr/bin/python3` 或 `/var/apps/python3*/target/bin/python3` |
| 启动失败但只留下一个进程 | `cmd/main` 应调用 `stop_app` 清理；检查 `service.log` / `panel.log` |
| CPU/内存显示 `—` | 应用用户是否有权限读 `/proc/<pid>/stat|status`；PID 是否正确 |
| magpie CPU 周期性冲到 100%+ | 检查 Settings → Privacy & Security → “使用本地模型查找”；关闭 `astrlink-guard` 本地模型，保留规则脱敏 |
| 版本显示 `—` | 网关 `127.0.0.1:3425/` 是否可访问；manifest 是否可读；二进制是否可执行 |
| 更新检查失败 | 查看 `lastChecked` tooltip/`update.error`；检查 GitHub Releases/资产网络是否可访问 |
| fnOS 提示已安装但未更新 | 同版本重装会被跳过；递增 `packaging/VERSION` + `packaging/manifest`，或开发环境用 `hot-apply` |
| 覆盖后仍出现旧 magpie-dashboard | 确认安装的是 `magpie-1.0.8-fnos-*.fpk`，`appname` 为 `magpie`；旧独立面板 Release 仅作历史 |
| 打开 Web 界面要求密钥 | 正常；面板不读取 `web.key`，首次需输入安装 magpie 时设置的密钥 |

## 9. 真机 fnOS 验收清单

- [ ] `appcenter-cli install-fpk magpie-1.0.8-fnos-x86.fpk` 成功覆盖原 magpie（或 ARM64 对应包）
- [ ] 桌面仍只有一个「magpie」，图标为原 magpie 图标
- [ ] `/app/magpie/panel/` 面板加载正常，`/app/magpie/` Web 代理加载正常，无 401/404
- [ ] 状态显示原 magpie 运行状态、运行版本、包版本、PID、模型数
- [ ] CPU/内存/运行时间/架构/依赖显示正常（无权限字段允许 `—`）
- [ ] 打开 Web 界面、复制网关地址可用
- [ ] 检查更新只显示 magpie 内核与 fnOS 应用包，不触发 magpie 自更新
- [ ] 停止/启动后 magpie 与 `app.sock` 自动恢复
- [ ] `/var/apps/magpie`、`/vol1/@appdata/magpie` 与原有数据保留
- [ ] 升级后 3430 Web 与 3425 本地网关正常
