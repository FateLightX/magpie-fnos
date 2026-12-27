# magpie v1.0.3

> v1.0.4 起 Web 入口改为 `/app/magpie/`，面板改为 `/app/magpie/panel/`；本页保留 v1.0.3 历史说明。

将 fnOS 应用包改为**壳包**：不再内置 90MB magpie 二进制，启动时自动查询并下载上游最新 magpie。

## 主要变化

- fpk 只包含启动脚本、生命周期脚本和只读控制面板，体积更小
- `packaging/cmd/main start` 自动执行：
  1. 请求 `https://github.com/yetone/magpie-releases/releases/latest` 获取最新 tag
  2. 按架构下载 `magpie-cli-linux-amd64` 或 `magpie-cli-linux-arm64`
  3. 下载同版本 `SHA256SUMS` 并校验 SHA-256
  4. 校验通过后替换 `${TRIM_APPDEST}/magpie`，写入 `${TRIM_PKGVAR}/magpie.version`
- 已安装版本与最新 tag 一致时跳过下载
- 下载/校验失败保留旧二进制继续启动；没有旧二进制时启动失败并写入日志
- `MAGPIE_UPDATE_OFF=1` 可跳过启动自动更新；`MAGPIE_REPO` 可覆盖上游 Release 仓库
- 应用目录、数据目录、端口、桌面入口保持不变：
  - `/var/apps/magpie`
  - `/vol1/@appdata/magpie`
  - `3430` / `127.0.0.1:3425`
  - `magpie.main`
- 面板仍显示运行版本、壳包版本、CPU/内存、运行时间、架构、依赖、服务与只读更新检查

## 安装 / 覆盖升级

```bash
appcenter-cli install-fpk magpie-1.0.3-fnos-x86.fpk
# 或 ARM64
appcenter-cli install-fpk magpie-1.0.3-fnos-arm64.fpk
```

版本 `1.0.3` 高于 v1.0.2，会按 `appname=magpie` 覆盖升级，数据目录保留。首次启动需要能访问 GitHub；之后若上游发布新版，重启应用即可自动拉取。

## 下载资产

- `magpie-1.0.3-fnos-x86.fpk`
- `magpie-1.0.3-fnos-arm64.fpk`
- `SHA256SUMS`

```bash
shasum -a 256 -c SHA256SUMS
```

## 验证

```bash
tar -xOzf magpie-1.0.3-fnos-x86.fpk manifest | grep -E '^(appname|version|platform)='
tar -xOzf magpie-1.0.3-fnos-x86.fpk app.tgz | tar -tzf -
```

期望包含 `appname=magpie`、`version=1.0.3`、`platform=x86`；`app.tgz` 内不含 `magpie` 二进制，但包含 `panel/server.py` 与 `panel/www/index.html`。
