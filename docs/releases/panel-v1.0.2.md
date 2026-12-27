# magpie v1.0.2

> 历史版本：v1.0.2 是内置 magpie 二进制的合并包；当前 v1.0.4 已改为壳包自动下载最新 magpie，并把 Web 入口放到 `/app/magpie`。

把 fnOS 控制面板直接合并进原 `magpie` 应用包。安装该版本会覆盖升级之前安装的 `YUNXI-fi/magpie-fnos` magpie，不会新增第二个应用。

## 主要变化

- `appname` 保持 `magpie`，桌面仍只有一个「magpie」图标
- 应用目录、数据目录、端口保持不变：
  - `/var/apps/magpie`
  - `/var/apps/magpie/target`
  - `/vol1/@appdata/magpie`
  - Web `3430`
  - 本地网关 `127.0.0.1:3425`
  - 桌面入口 `magpie.main`
- 面板入口改为 fnOS 统一网关 `/app/magpie/`，使用 `${TRIM_APPDEST}/app.sock`
- 同一生命周期脚本同时启动/停止 magpie 与面板，`status` 检查两者存活和 `/api/health`
- 面板显示运行版本、应用包版本、CPU/内存占用、运行时间、架构、依赖、服务状态与快捷链接
- 更新检查只保留“magpie 内核”和“fnOS 应用包”两张卡，旧独立面板资产不再混入
- 面板图标与应用图标均使用 magpie 图标
- 移除旧 `panel/manifest`、`panel/build.sh`、`panel/cmd/` 独立面板脚手架

## 安装 / 覆盖升级

下载对应架构的包，然后执行：

```bash
appcenter-cli install-fpk magpie-1.0.2-fnos-x86.fpk
# 或 ARM64
appcenter-cli install-fpk magpie-1.0.2-fnos-arm64.fpk
```

版本 `1.0.2` 高于原仓库最新包 `0.1.4409`，fnOS 会按 `appname=magpie` 执行覆盖升级。数据目录 `/vol1/@appdata/magpie` 保留，无需先卸载旧应用。

## 下载资产

- `magpie-1.0.2-fnos-x86.fpk`
- `magpie-1.0.2-fnos-arm64.fpk`
- `SHA256SUMS`

将三个文件下载到同一目录后可校验：

```bash
shasum -a 256 -c SHA256SUMS
```

## 验证

```bash
tar -xOzf magpie-1.0.2-fnos-x86.fpk manifest | grep -E '^(appname|version|display_name|service_port|micro_app|checkport)'
```

期望包含：

```text
appname=magpie
version=1.0.2
display_name=magpie
service_port=3430
micro_app=true
checkport=false
```

解包 `app.tgz` 后应同时存在 `magpie`、`panel/server.py`、`panel/www/index.html`。

## 说明

- 旧 `v1.0.0` / `v1.0.1` 的 `magpie-dashboard-*.fpk` 仅保留为历史 Release，不再作为当前版本资产。
- 更新检查为只读操作，不会执行 `magpie update` 或自动安装 fpk。
- 首次访问 magpie Web 界面仍需要安装时设置的访问密钥；面板不会读取或显示 `web.key`。
