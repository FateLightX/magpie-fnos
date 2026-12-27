# AI Context

> 给直接接手的 AI 的最短上下文。完整约束见根目录 `AGENTS.md`，细节见 `panel-architecture.md`、`panel-api.md`、`panel-development.md`。

## 目标

在 **不修改原 magpie 应用目录** 的前提下，为 `YUNXI-fi/magpie-fnos` 增加一个 fnOS 独立伴生面板 `magpie-dashboard`（显示名「magpie 面板」），展示运行版本、资源占用、运行时间、架构、依赖、服务状态、快捷链接和只读更新检查。

发布仓库：`https://github.com/FateLightX/magpie-fnos`  
原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`  
上游二进制：`https://github.com/yetone/magpie-releases`

## 两个应用

| | 原应用 | 面板 |
|--|--------|------|
| appname | `magpie` | `magpie-dashboard` |
| 仓库目录 | `packaging/`（不动） | `panel/` |
| 安装目录 | `/var/apps/magpie/target` | `/var/apps/magpie-dashboard/target` |
| 数据目录 | `/vol1/@appdata/magpie` | `/vol1/@appdata/magpie-dashboard` |
| 入口 | `magpie.main`，端口 3430 | `magpie-dashboard.main`，`/app/magpie-dashboard/` |
| 网关 | 3425（仅回环） | `app.sock`（仅 Unix socket） |
| 平台 | `x86` / `arm` 分别构建 | `all`（Python 3 标准库 + 静态资源） |
| 图标 | 原 magpie 图标 | 复用原 magpie 图标 |

## 硬约束

- 不改 `packaging/`；不改 `/var/apps/magpie`、`/vol1/@appdata/magpie`、端口 `3430` / `3425`、`magpie.main`。
- 面板只读：不写 magpie 目录，不读取/返回 `web.key`、`settings.json`，不调用 `magpie update` / `/api/update/install`。
- 面板仅监听 `${TRIM_APPDEST}/app.sock`；`/api/*` 除 `/api/health` 外必须带 `X-Trim-Userid`（开发测试可 `PANEL_ALLOW_NO_AUTH=1`）。
- 不引入外部 CDN/脚本；数据写入使用 `textContent`。
- 版本三处一致：`panel/VERSION`、`panel/manifest`、tag `v<version>`；资产名 `magpie-dashboard-<version>-fnos-all.fpk`。

## 架构一图流

```text
浏览器（fnOS 桌面 iframe）
        │  /app/magpie-dashboard/*
        ▼
fnOS 统一网关（登录态，注入 X-Trim-Userid）
        │  Unix socket: /var/apps/magpie-dashboard/target/app.sock
        ▼
panel/app/server.py（Python 3 stdlib）
  ├─ 静态资源 panel/app/www/  (index.html / app.css / app.js / assets)
  ├─ GET  /api/health         公开，cmd/main 探活
  ├─ GET  /api/status         需 X-Trim-Userid，实时采集
  └─ POST /api/check-update   需 X-Trim-Userid，GitHub 只读检查
        │
        ├─ GET http://127.0.0.1:3425/      magpie 网关信息（version/pid/models/serves）
        ├─ /var/apps/magpie/manifest       包版本、platform、install_dep_apps
        ├─ <data>/home/.config/magpie/gateway.json  started/version/pid（可能无权限）
        ├─ /proc/<pid>/stat|status          CPU、RSS、线程、启动时间
        ├─ /var/apps/magpie/target/magpie   ELF 架构/静态链接、--version 回退
        ├─ /var/apps/bunjs/target/bin/bun   Bun 路径/版本
        └─ GitHub Releases API              上游/发布包/面板最新版本
```

## 关键数据来源

| 字段 | 来源 | 说明 |
|------|------|------|
| 运行版本 | 网关 `GET /` `.version`，回退 `gateway.json` / `magpie --version` | 不把 manifest 当运行版本 |
| 应用包版本 | `/var/apps/magpie/manifest` `version` | 当前原包为 `0.1.4409`，实际内核 `0.1.4405` |
| PID / 模型数 / serves | 网关 `GET /`（回环请求会返回 pid/serves） | 回退 `gateway.json` / `app.pid` / `/proc` 扫描 |
| CPU | `/proc/<pid>/stat` 两次采样差值 | 单核百分比，首采 0.12s，之后 3s 轮询 |
| 内存 | `/proc/<pid>/status` `VmRSS` + `/proc/meminfo` | RSS 字节与主机占比 |
| 运行时间 | `gateway.json.started`，回退 `/proc/<pid>/stat` + `/proc/uptime` | 返回 `started_at` ISO + `uptime_seconds` |
| 架构 | `uname -m` + ELF `e_machine` + `PT_INTERP` | 主机 / 二进制 / fpk 平台 / static |
| 依赖 | manifest `install_dep_apps` + Bun 探测 | `bunjs`、Bun 版本/路径、二进制静态链接 |
| 更新 | 发布仓库（面板）+ `YUNXI-fi/magpie-fnos`（主包）+ `yetone/magpie-releases`（内核） | 只读，缓存 600s，不自动安装 |

## API 速览

- `GET /api/health` → `{ok,name,version,gateway_prefix}`
- `GET /api/status`（`X-Trim-Userid`）→ `{ok, status:{panel, magpie, dependencies, update}}`
- `POST /api/check-update`（`X-Trim-Userid`）→ `{ok, update:{checked_at, ok, error, upstream, fnos, panel}}`

完整字段与示例见 `docs/panel-api.md`。

## 版本与更新语义

- `magpie.version`：实际运行内核版本（网关 / 二进制）。
- `magpie.package_version`：fnOS 应用包 manifest 版本。
- `panel.version`：面板 fpk 版本（`panel/VERSION` / `TRIM_APPVER`）。
- 上游最新：`yetone/magpie-releases` 最新 Release。
- 面板最新：发布仓库中含 `magpie-dashboard-*.fpk` 的 Release。
- fnOS 应用包最新：发布仓库与原打包仓库中，含 `magpie-<ver>-fnos-{x86,arm64}.fpk` 主包资产的 Release；仅面板资产的 `v1.0.0` Release 不会参与主包版本比较。
- 检查更新是只读的；升级必须走新的 fpk + 应用中心/安装命令，不能触发 magpie 自更新。

## 开发命令

```bash
# 静态检查 + 测试
bash -n panel/cmd/main panel/build.sh
python3 -m py_compile panel/app/server.py
node --check panel/app/www/app.js
python3 -m unittest discover -s panel/tests -v

# Linux/CI 构建 fpk
bash panel/build.sh
# → dist/fnos-all/magpie-dashboard-1.0.0-fnos-all.fpk + SHA256SUMS
```

静态预览：`preview/index.html`（模拟数据）；本地后端调试：`PANEL_PORT=8788 PANEL_ALLOW_NO_AUTH=1 ... python3 panel/app/server.py`。

## 常见坑

1. **原包版本 ≠ 内核版本**：当前原 `magpie` fpk `0.1.4409` 内置二进制 `0.1.4405`；不要从 manifest 推导运行版本。
2. **网关前缀**：页面在 `/app/magpie-dashboard/` 下，静态资源必须用 `./` 相对路径；服务端会剥离前缀，`/app/magpie-dashboard` 会 308 到带斜杠地址。
3. **鉴权**：除 `/api/health` 外缺少 `X-Trim-Userid` 返回 401；不要为了省事把 `PANEL_ALLOW_NO_AUTH=1` 写进 `cmd/main` 或生产 manifest。
4. **跨用户权限**：面板是独立包用户，读不到 `gateway.json` / `/proc` 时对应字段返回 `null`，前端显示 `—`；不要 chmod 放宽 magpie 敏感文件。
5. **fnOS 单桌面入口**：原 `magpie.main` 已占用；面板必须是独立 fpk，不能把第二个入口塞进原 fpk。
6. **fnpack 是 Linux 二进制**：macOS 本地不能直接跑；用 Linux/CI，或测试时设置 `FNPACK` 为假脚本。
7. **同版本重装**：fnOS 可能跳过同版本 fpk；发布修复必须递增 `panel/VERSION` 和 `panel/manifest`，不要复用已发布 tag。
