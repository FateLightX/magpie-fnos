# magpie 伴生面板（fnOS fpk）

独立伴生应用 `magpie-dashboard`（桌面显示名 `magpie`），在不修改原 `magpie` 应用目录的前提下，提供运行状态、版本、资源占用、运行时间、架构、依赖、快捷链接和更新检查。

## 目录不变约定

- 原应用保持不变：`appname=magpie`、`/var/apps/magpie`、`/vol1/@appdata/magpie`、Web 端口 `3430`、网关 `127.0.0.1:3425` 都不动。
- 面板使用独立应用目录：`/var/apps/magpie-dashboard`，数据目录 `/vol1/@appdata/magpie-dashboard`。
- 面板只读采集信息，不修改 magpie 的配置、密钥或二进制。
- 面板图标直接复用原仓库的 magpie 图标（`panel/ICON.PNG`、`panel/ICON_256.PNG`、`panel/app/ui/images/icon_*.png`）。

## 功能

- 运行版本（magpie 二进制 / 本地网关）与 fnOS 应用包版本分开显示
- CPU 占用、RSS 内存占用、运行时间、进程 PID、模型数量
- 主机架构、二进制 ELF 架构、fpk 平台、静态/动态链接
- `install_dep_apps` 依赖、Bun 运行时路径与版本
- Web 界面与本地网关状态、复制网关地址、打开上游/打包仓库
- 只读检查三类更新：
  - 原 fnOS 应用包（`YUNXI-fi/magpie-fnos` 及发布仓库中含 `magpie-<ver>-fnos-*.fpk` 的 Release）
  - `yetone/magpie-releases` 的上游内核
  - 发布仓库 `FateLightX/magpie-fnos` 中 `magpie-dashboard-*.fpk` 面板包（未发布时显示预览版）

## 构建

在 Linux（或 GitHub Actions `ubuntu-latest`）运行：

```bash
bash panel/build.sh
```

脚本会自动下载 Linux 版 `fnpack 1.2.3` 到 `~/.cache/magpie-fpk`，输出：

```text
dist/fnos-all/magpie-dashboard-<版本>-fnos-all.fpk
dist/fnos-all/SHA256SUMS
```

可用环境变量：

- `PKG_VERSION`：覆盖面板包版本（默认读取 `panel/VERSION`）
- `FNPACK`：指定 `fnpack` 可执行文件
- `FNPACK_CACHE`：fnpack 缓存目录

## 安装

```bash
appcenter-cli install-fpk dist/fnos-all/magpie-dashboard-1.0.1-fnos-all.fpk
```

安装后桌面会出现「magpie」图标，入口为 `/app/magpie-dashboard/`。原 magpie 图标和目录不变。

## 运行方式

- 面板为 `platform=all`，后端使用 Python 3 标准库，无第三方 Python 依赖。
- 通过 fnOS 统一网关提供入口：`micro_app=true`、`gatewaySocket=app.sock`、`gatewayPrefix=/app/magpie-dashboard`，不额外监听 TCP 端口。
- 服务监听 `${TRIM_APPDEST}/app.sock`；`cmd/main` 处理 `start`、`stop`、`restart`、`status`。
- 除 `/api/health` 外，`/api/*` 要求 fnOS 网关传入的 `X-Trim-Userid`；静态资源允许直接加载。
- 面板不读取、不返回 `web.key`、`settings.json` 等敏感内容。
- “打开 Web 界面”使用 `http://<当前 NAS 主机>:3430/` 裸链接；首次访问可能需要输入安装 magpie 时设置的密钥，浏览器登录一次后会记住。

## 数据来源

- 运行状态/版本/PID：`GET http://127.0.0.1:3425/`（回环网关），回退 `gateway.json`
- 应用包版本/依赖：`/var/apps/magpie/manifest`
- CPU/内存/线程：`/proc/<pid>/stat`、`/proc/<pid>/status`
- 启动时间/运行时间：`gateway.json` 的 `started`，回退 `/proc/<pid>/stat` + `/proc/uptime`
- 架构：`uname -m` + magpie 二进制 ELF 头
- Bun 依赖：`/var/apps/bunjs/target/bin/bun` 或 `/var/apps/*/target/bin/bun` 的 `--version`

面板是独立包用户，若系统限制读取 magpie 进程的 `/proc` 或 `gateway.json`，对应字段会显示 `—`，不会影响其他信息展示。

## 更新检查说明

- 更新检查只请求 GitHub API 并缓存结果，不执行 `magpie update` 或 `/api/update/install`，不会触发上游自更新。
- 主包与面板资产分开识别：只有 `magpie-dashboard-*.fpk` 的面板 Release 不会触发“fnOS 应用包有新版本”。
- 上游有新版本时提示“需重新打包 fpk”；fnOS 应用包升级应通过应用中心/新的 fpk 完成。
- 当前 `magpie` 包内二进制版本可能与 fpk 包版本不同（例如包 `0.1.4409` 内置内核 `0.1.4405`），面板会分开显示。

## 测试

```bash
bash -n panel/cmd/main panel/build.sh
python3 -m py_compile panel/app/server.py
node --check panel/app/www/app.js
python3 -m unittest discover -s panel/tests -v
```
