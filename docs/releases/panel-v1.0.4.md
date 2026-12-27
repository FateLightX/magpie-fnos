# magpie v1.0.4

> v1.0.5 起「打开 Web 界面」和「复制网关地址」改为优先使用 NAS 局域网 IP；本页保留 v1.0.4 历史说明。

调整 fnOS 入口路由：

- `/app/magpie/` 现在通过 `web.sock` 代理到 magpie Web 的 `127.0.0.1:3430`
- 控制面板改到 `/app/magpie/panel/`
- 桌面默认图标仍打开面板 `magpie.panel`
- 面板的「打开 Web 界面」按钮改为 `/app/magpie/`，不再写死 `http://主机:3430/`

## 技术变化

- 新增 `panel/app/web_proxy.py`：Unix socket → TCP 原始代理，支持 HTTP 和 WebSocket
- `packaging/app/ui/config` 增加隐藏的 `magpie.web` 入口：
  - `gatewaySocket=web.sock`
  - `gatewayPrefix=/app/magpie`
  - `url=/app/magpie/`
- 面板入口：
  - `gatewaySocket=app.sock`
  - `gatewayPrefix=/app/magpie/panel`
  - `url=/app/magpie/panel/`
- `desktop_applaunchname=magpie.panel`
- `cmd/main` 同时管理 magpie、Web 代理和面板；`status` 要求 3430、`web.sock`、面板和 `/api/health` 都正常
- 修复真实 fnOS 上 `/var/apps/magpie/target` 软链与进程真实路径不一致导致 `status` 误判的问题

## 安装

```bash
appcenter-cli install-fpk magpie-1.0.4-fnos-x86.fpk
# 或 ARM64
appcenter-cli install-fpk magpie-1.0.4-fnos-arm64.fpk
```

覆盖升级后：

- 面板：`https://<nas>:5667/app/magpie/panel/`
- Web：`https://<nas>:5667/app/magpie/`
- 直连 Web 仍可用：`http://<nas>:3430/`

## 资产

- `magpie-1.0.4-fnos-x86.fpk`
- `magpie-1.0.4-fnos-arm64.fpk`
- `SHA256SUMS`

```bash
shasum -a 256 -c SHA256SUMS
```
