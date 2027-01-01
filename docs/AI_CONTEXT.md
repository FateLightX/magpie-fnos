# AI Context

> 给直接接手的 AI 的最短上下文。完整约束见根目录 `AGENTS.md`，细节见 `panel-architecture.md`、`panel-api.md`、`panel-development.md`。

## 目标

在 `YUNXI-fi/magpie-fnos` 基础上维护**一个** fnOS 壳包 `magpie`：`appname=magpie`，包内只有启动脚本和只读控制面板，启动时自动查询并下载上游最新 magpie（校验 SHA-256），覆盖升级之前安装的 magpie，而不是另建 `magpie-dashboard` 应用。

发布仓库：`https://github.com/FateLightX/magpie-fnos`

原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`

上游二进制：`https://github.com/yetone/magpie-releases`

当前版本：`1.0.8`（tag `v1.0.8`）

## 单应用模型

| 项目 | 当前值 |
|------|--------|
| `appname` | `magpie` |
| 打包目录 | `packaging/`（壳包，不内置 magpie 二进制） |
| 面板源码 | `panel/app/`，构建时进入 fpk 的 `target/panel/` |
| 安装目录 | `/var/apps/magpie`、`/var/apps/magpie/target` |
| 数据目录 | `/vol1/@appdata/magpie`（`/var/apps/magpie/var` 软链） |
| 桌面入口 | `magpie.panel` → `/app/magpie/panel/` |
| 面板网关 | `app.sock`，前缀 `/app/magpie/panel` |
| Web 网关 | `web.sock`，前缀 `/app/magpie`，原始 TCP 代理到 `0.0.0.0:3430` |
| 局域网地址 | 服务端自动识别局域网 IPv4（当前 NAS 为 `10.0.0.5`）；Web `:3430`、网关 `:3425` |
| 本地模型网关 | `127.0.0.1:3425` |
| 依赖 | `install_dep_apps=bunjs` |
| 平台 | `x86` / `arm` 分别构建 |
| 图标 | 原 magpie 图标 |

旧 `v1.0.0` / `v1.0.1` 的 `magpie-dashboard-*.fpk` 是历史独立面板包；当前构建不再生成它们。

## 硬约束

- 不改应用目录、数据目录、端口、桌面入口；新包版本必须高于原包 `0.1.4409`。
- 面板只读：不写 magpie 目录，不读取/返回 `web.key`、`settings.json`，不调用 `magpie update` / `/api/update/install`。
- 面板仅监听 `${TRIM_APPDEST}/app.sock`；Web 入口由 `${TRIM_APPDEST}/web.sock` 转发到 3430；`/api/*` 除 `/api/health` 外必须带 `X-Trim-Userid`（开发测试可 `PANEL_ALLOW_NO_AUTH=1`）。
- 不引入外部 CDN/脚本；数据写入使用 `textContent`。
- 版本一致：`packaging/VERSION`、`packaging/manifest`、tag `v<version>`；资产名 `magpie-<version>-fnos-{x86,arm64}.fpk`。
- `packaging/cmd/main` 同时管理 magpie、Web 代理与面板；`status` 需三者存活、3430 可达且 `/api/health` 200。

## 架构一图流

```text
浏览器（fnOS 桌面 iframe）
        │  /app/magpie/panel/*        /app/magpie/*
        ▼
fnOS 统一网关（登录态，注入 X-Trim-Userid）
        ├─ Unix socket: /var/apps/magpie/target/app.sock
        │     → panel/app/server.py（面板）
        └─ Unix socket: /var/apps/magpie/target/web.sock
              → web_proxy.py → 127.0.0.1:3430（magpie Web）
        ▼
panel/app/server.py（Python 3 stdlib）
  ├─ 静态资源 panel/app/www/  (index.html / app.css / app.js / assets)
  ├─ GET  /api/health         公开，cmd/main 探活
  ├─ GET  /api/status         需 X-Trim-Userid，实时采集
  └─ POST /api/check-update   需 X-Trim-Userid，GitHub 只读检查
        │
        ├─ GET http://127.0.0.1:3425/      magpie 网关信息（version/pid/models/serves）
        ├─ /var/apps/magpie/manifest       包版本、platform、install_dep_apps
        ├─ <data>/home/.config/magpie/gateway.json  started/version/pid
        ├─ /proc/<pid>/stat|status          CPU、RSS、线程、启动时间
        ├─ /var/apps/magpie/target/magpie   cmd/main 启动时自动下载最新上游二进制，ELF 架构/静态链接、--version 回退
        ├─ /var/apps/bunjs/target/bin/bun   Bun 路径/版本
        └─ GitHub Releases 页面重定向         上游内核 / fnOS 应用包最新版本（不用 REST API）
```

## 关键数据来源

| 字段 | 来源 | 说明 |
|------|------|------|
| 运行版本 | 网关 `GET /` `.version`，回退 `gateway.json` / `magpie --version` | 不把 manifest 当运行版本 |
| 应用包版本 | `/var/apps/magpie/manifest` `version` | 当前为 `1.0.8`（壳包版本），运行版本以自动下载的上游二进制为准 |
| PID / 模型数 / serves | 网关 `GET /`（回环请求返回 pid/serves） | 回退 `gateway.json` / `app.pid` / `/proc` 扫描 |
| CPU | `/proc/<pid>/stat` 两次采样差值 | 单核百分比，首采 0.12s，之后 3s 轮询 |
| 内存 | `/proc/<pid>/status` `VmRSS` + `/proc/meminfo` | RSS 字节与主机占比 |
| 运行时间 | `gateway.json.started`，回退 `/proc/<pid>/stat` + `/proc/uptime` | 返回 `started_at` ISO + `uptime_seconds` |
| 架构 | `uname -m` + ELF `e_machine` + `PT_INTERP` | 主机 / 二进制 / fpk 平台 / static |
| 依赖 | manifest `install_dep_apps` + Bun 探测 | `bunjs`、Bun 版本/路径、二进制静态链接 |
| 局域网地址 | `host_lan_ip()` + `gateway.json.addr` | `web.lan_url`、`gateway.lan_url`；Web 按钮和复制网关优先使用 |
| 更新 | 发布仓库 `FateLightX/magpie-fnos` + `yetone/magpie-releases` | Releases 页面重定向 + 资产 HEAD，不用 REST API；缓存 600s |

## API 速览

- `GET /app/magpie/panel/api/health` → `{ok,name:"magpie-panel",version,gateway_prefix:"/app/magpie/panel"}`
- `GET /app/magpie/panel/api/status`（`X-Trim-Userid`）→ `{ok, status:{panel, magpie, dependencies, update}}`
- `POST /app/magpie/panel/api/check-update`（`X-Trim-Userid`）→ `{ok, update:{checked_at, ok, error, upstream, fnos, panel}}`

完整字段与示例见 `docs/panel-api.md`。

## 版本与更新语义

- `magpie.version`：实际运行内核版本（网关 / 二进制）。
- `magpie.package_version`：fnOS 壳包 manifest 版本（当前 `1.0.8`）。
- `panel.version`：内嵌面板版本，跟随 fpk 版本。
- 上游最新：`yetone/magpie-releases` 最新 Release。
- fnOS 应用包最新：只从发布仓库 `FateLightX/magpie-fnos` 中含 `magpie-<ver>-fnos-{x86,arm64}.fpk` 主包资产的 Release 获取。
- 旧 `magpie-dashboard-*.fpk` Release 只作历史，不参与主包更新判断。
- API 的 `update.panel` 与 `update.fnos` 指向同一个合并包版本（兼容旧字段）；前端只显示“magpie 内核”和“fnOS 应用包”两张卡。
- 检查更新只读；升级必须走新的 fpk + 应用中心/安装命令，不能触发 magpie 自更新。

## 开发命令

```bash
# 静态检查 + 测试
bash -n packaging/cmd/main packaging/build.sh
python3 -m py_compile panel/app/server.py panel/app/web_proxy.py panel/tests/test_server.py
node --check panel/app/www/app.js
python3 -m unittest discover -s panel/tests -v

# Linux/CI 构建 fpk
bash packaging/build.sh
# → dist/fnos-x86/magpie-1.0.8-fnos-x86.fpk
#   dist/fnos-arm64/magpie-1.0.8-fnos-arm64.fpk
#   dist/SHA256SUMS
```

静态预览：`preview/index.html`（模拟数据）；本地后端调试：`PANEL_PORT=8788 PANEL_ALLOW_NO_AUTH=1 ... python3 panel/app/server.py`。

## 常见坑

1. **覆盖升级**：必须保持 `appname=magpie`，版本高于已安装版本；不要新增 `magpie-dashboard` 应用。
2. **壳包版本 ≠ 内核版本**：壳包版本来自 manifest，运行版本来自启动时自动下载的上游二进制/网关，不要混用。
3. **网关前缀**：面板在 `/app/magpie/panel/` 下，静态资源必须用 `./` 相对路径；`/app/magpie/panel` 会 308 到带斜杠地址。`/app/magpie/` 是 Web 代理，不归面板 API 管。
4. **鉴权**：除 `/api/health` 外缺少 `X-Trim-Userid` 返回 401；不要为了省事把 `PANEL_ALLOW_NO_AUTH=1` 写进 `cmd/main` 或生产 manifest。
5. **进程区分**：`find_magpie_pid` 必须排除 `panel/server.py`，否则会把面板进程误认成 magpie。
6. **fnpack 是 Linux 二进制**：macOS 本地不能直接跑；用 Linux/CI，或测试时设置 `FNPACK` 为假脚本。
7. **同版本重装**：fnOS 可能跳过同版本 fpk；发布修复必须递增 `packaging/VERSION` 和 `packaging/manifest`，不要复用已发布 tag。
