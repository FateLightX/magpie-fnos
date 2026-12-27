# magpie 面板 v1.0.0

> 历史版本：v1.0.0 是旧的独立 `magpie-dashboard` 伴生面板。当前版本已改为 `appname=magpie` 单应用覆盖包，请以 `docs/releases/panel-v1.0.2.md` 与 `AGENTS.md` 为准。

独立伴生 fnOS 面板 `magpie-dashboard`，在不修改原 `magpie` 应用目录、数据目录和 `3430/3425` 端口的前提下，提供运行状态、资源占用、版本、架构、依赖、快捷链接与只读更新检查。

## 资产

- `magpie-dashboard-1.0.0-fnos-all.fpk`（`platform=all`，Python 3 标准库后端 + 静态前端）
- `SHA256SUMS`
- fpk SHA-256：`1148d0aa71ec21e64e24451dc617d20b17cfdce92535f6803a290bba8dc4fd7e`

## 安装

```bash
appcenter-cli install-fpk magpie-dashboard-1.0.0-fnos-all.fpk
```

安装后桌面出现「magpie 面板」图标，入口为 `/app/magpie-dashboard/`；原 magpie 应用目录 `/var/apps/magpie` 与数据目录 `/vol1/@appdata/magpie` 不变。

## 功能

- 运行版本（magpie 二进制/本地网关）与 fnOS 应用包版本分开显示
- CPU 占用、RSS 内存、运行时间、PID、模型数
- 主机架构、ELF 架构、fpk 平台、静态/动态链接
- `install_dep_apps` 依赖、Bun 路径与版本
- Web 界面 / 本地网关状态、复制网关地址
- 打开上游仓库 / 发布仓库 / Release 链接
- 只读检查三类更新：
  - 上游内核（`yetone/magpie-releases`）
  - 原 fnOS 应用包（`YUNXI-fi/magpie-fnos` 中含 `magpie-*.fpk` 的 Release）
  - 面板自身（本仓库 `magpie-dashboard-*.fpk`）
- 复用原 magpie 图标，另带 fnOS / Bun / Go / GitHub 标识

## 说明

- 面板通过 fnOS 统一网关 `app.sock` 提供入口（`/app/magpie-dashboard/`），不新增 TCP 端口。
- 除 `/api/health` 外，`/api/*` 要求网关注入的 `X-Trim-Userid`；面板不读取/暴露 `web.key`、`settings.json`。
- 更新检查仅只读提示，不调用 magpie 自更新，不自动安装 fpk。
- 当前原 `magpie` 应用包版本为 `0.1.4409`，实际内置内核为 `0.1.4405`，面板会分开显示。
- 面板自身使用 fnOS 主机 Python 3（`cmd/main` 自动探测候选路径）。
- 已知限制：独立包用户读取 `gateway.json` 或 `/proc` 可能受限，对应字段显示 `—`；升级主应用包需通过新的 fpk + 应用中心。

## 验证

- 静态检查：`bash -n`、`py_compile`、`node --check` 通过
- 自动化测试：13 项通过（macOS / Linux）
- 真实 `fnpack 1.2.3` 在 Linux 构建通过
- 解包核对 manifest、`app.tgz`、图标复用、权限与文件哈希
- 从 fpk 解包后验证 `cmd/main start/status/stop` 与 `/api/status` 200
