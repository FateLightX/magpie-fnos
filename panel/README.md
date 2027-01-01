# magpie 控制面板（内置于 magpie fpk）

控制面板不再是独立应用。它直接打包在 `appname=magpie` 的 fnOS 应用包中，覆盖升级原来安装的 `YUNXI-fi/magpie-fnos` magpie，应用目录、数据目录和端口保持不变。

## 应用约定

- `appname=magpie`
- 应用目录：`/var/apps/magpie`、`/var/apps/magpie/target`
- 数据目录：`/vol1/@appdata/magpie`
- Web 界面：`0.0.0.0:3430`
- 本地模型网关：`127.0.0.1:3425`
- 桌面入口：`magpie.panel`
- 面板入口：fnOS 统一网关 `/app/magpie/panel/`，Unix socket `${TRIM_APPDEST}/app.sock`
- Web 入口：fnOS 统一网关 `/app/magpie/`，Unix socket `${TRIM_APPDEST}/web.sock`，由原始 TCP 代理到 `127.0.0.1:3430`
- 图标：复用原 magpie 图标（`packaging/ICON*.PNG` 与 `panel/app/www/assets/magpie-icon.png`）

旧 `panel/manifest`、`panel/build.sh`、`panel/cmd/` 等独立包脚手架已移除，避免误打出 `magpie-dashboard` 包。

## 功能

- 运行版本（magpie 二进制 / 本地网关）与 fnOS 壳包版本分开显示
- CPU 占用、RSS 内存占用、运行时间、进程 PID、模型数量
- 主机架构、二进制 ELF 架构、fpk 平台、静态/动态链接
- `install_dep_apps` 依赖、Bun 运行时路径与版本
- Web 界面与本地网关状态、复制网关地址、打开上游/发布仓库
- 只读检查两类更新：
  - `yetone/magpie-releases` 的上游内核
  - 发布仓库 `FateLightX/magpie-fnos` 中含 `magpie-<ver>-fnos-*.fpk` 主包资产的 Release

## 构建

在 Linux（或 GitHub Actions `ubuntu-latest`）运行：

```bash
bash packaging/build.sh
```

脚本只下载 Linux 版 `fnpack 1.2.3`，不再把 magpie 二进制打进 fpk，输出：

```text
dist/fnos-x86/magpie-<版本>-fnos-x86.fpk
dist/fnos-arm64/magpie-<版本>-fnos-arm64.fpk
dist/SHA256SUMS
```

可用环境变量：

- `PKG_VERSION`：覆盖 `packaging/VERSION`
- `FNPACK`：指定 `fnpack` 可执行文件

## 安装与升级

```bash
appcenter-cli install-fpk magpie-1.0.8-fnos-x86.fpk
```

安装后桌面仍只有一个「magpie」图标，点击打开内置面板 `/app/magpie/panel/`。面板的「打开 Web 界面」使用 `/app/magpie/`，实际由 `web.sock` 代理到 3430。它会覆盖升级原 `magpie` 应用，不新增 `magpie-dashboard` 应用。

## 运行方式

- `packaging/cmd/main` 同时启动 magpie、Web 代理与面板；`status` 要求三者存活、3430 可达且 `/api/health` 返回 200。
- 启动前自动查询 `yetone/magpie-releases/releases/latest`，下载 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS`，校验后替换 `${TRIM_APPDEST}/magpie`；已安装同版本时跳过；网络/校验失败保留旧二进制继续启动（`MAGPIE_UPDATE_OFF=1` 可跳过，`MAGPIE_REPO` 可覆盖仓库地址）。
- 面板为 Python 3 标准库后端 + 静态前端，无第三方 Python 依赖；`platform` 跟随 fpk 的 `x86` / `arm`。
- 面板通过 fnOS 统一网关提供入口：`micro_app=true`、`gatewaySocket=app.sock`、`gatewayPrefix=/app/magpie/panel`、`url=/app/magpie/panel/`。
- Web 入口通过 `web.sock` 提供：`gatewaySocket=web.sock`、`gatewayPrefix=/app/magpie`、`url=/app/magpie/`；`web_proxy.py` 做原始 TCP 转发，支持 HTTP/WebSocket。
- 除 `/api/health` 外，`/api/*` 要求 fnOS 网关传入的 `X-Trim-Userid`；静态资源允许直接加载。
- 面板不读取、不返回 `web.key`、`settings.json` 等敏感内容。
- “打开 Web 界面”使用服务端识别的 NAS 局域网地址 + `3430`；首次访问可能需要输入安装 magpie 时设置的密钥。
- “复制网关地址”使用 NAS 局域网地址 + `3425`（仅当网关监听 `0.0.0.0/[::]`）；调用需要 Magpie 网关 Key。

## 数据来源

- 运行状态/版本/PID：`GET http://127.0.0.1:3425/`（回环网关），回退 `gateway.json`
- 应用包版本/依赖：`/var/apps/magpie/manifest`
- CPU/内存/线程：`/proc/<pid>/stat`、`/proc/<pid>/status`
- 启动时间/运行时间：`gateway.json` 的 `started`，回退 `/proc/<pid>/stat` + `/proc/uptime`
- 架构：`uname -m` + magpie 二进制 ELF 头
- Bun 依赖：`/var/apps/bunjs/target/bin/bun` 或 `/var/apps/*/target/bin/bun` 的 `--version`

面板与 magpie 运行在同一个应用用户下，但仍按只读方式采集；系统限制 `/proc` 时对应字段显示 `—`。

如果 magpie CPU 出现周期性高占用，优先检查 Settings → Privacy & Security 的“使用本地模型查找”；`astrlink-guard` 在 CPU 上处理长请求可能占用多核，关闭该开关可保留规则脱敏并显著降低 CPU。

## 更新检查说明

- 更新检查只请求 GitHub Releases 页面/资产 HEAD 并缓存结果，不调用 REST API，不执行 `magpie update` 或 `/api/update/install`，不会触发上游自更新。
- 主包只接受 `magpie-<version>-fnos-{x86,arm64}.fpk` 资产；旧 `magpie-dashboard-*.fpk` 不会被当成当前应用包。
- 上游有新版本时提示“需重新打包 fpk”；fnOS 应用包升级应通过应用中心/新的 fpk 完成。
- 壳包版本与上游运行版本分开显示；运行版本以自动下载的最新上游二进制为准。

## 测试

```bash
bash -n packaging/cmd/main packaging/build.sh
python3 -m py_compile panel/app/server.py panel/app/web_proxy.py panel/tests/test_server.py
node --check panel/app/www/app.js
python3 -m unittest discover -s panel/tests -v
```
