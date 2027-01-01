# AGENTS.md

本文件面向直接接手的 AI/工程师。先读本文件，再读 `docs/AI_CONTEXT.md`。

## 1. 仓库是什么

本仓库基于 `YUNXI-fi/magpie-fnos`，只发布**一个** fnOS 壳包应用 `appname=magpie`：

| 目录 | 作用 |
|------|------|
| `packaging/` | 唯一的 fnOS fpk 打包目录：只有生命周期脚本、桌面入口图标和安装配置，**不含面板、不含 magpie 二进制** |
| `packaging/tests/` | 壳包与生命周期测试，不进入 fpk |
| `docs/` | AI 上下文与开发说明 |
| `docs/releases/` | Release 说明 |

- 上游二进制：`https://github.com/yetone/magpie-releases`
- 原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`
- 当前发布仓库：`https://github.com/FateLightX/magpie-fnos`
- 当前版本：`1.0.10`（tag `v1.0.10`）

## 2. 不可破坏的约束

1. **纯壳包，无面板、无外部网关入口**
   - 不恢复 `panel/`、`preview/`、`panel/app/server.py`、`web_proxy.py` 等面板或代理代码。
   - 不出现 `/app/magpie`、`/app/magpie/panel` 或任何 `gatewayPrefix` / `gatewaySocket` 配置。
   - `packaging/manifest` 不得包含 `micro_app`、`disable_authorization_path`；`desktop_applaunchname=magpie.main`、`service_port=3430`、`install_dep_apps=bunjs`。
   - `packaging/app/ui/config` 只有唯一入口 `magpie.main`：`type=iframe`、`protocol=http`、`port="3430"`、`url="/"`。
2. **覆盖原 magpie 应用**
   - 保持 `appname=magpie`、`/var/apps/magpie`、`/var/apps/magpie/target`、`/var/apps/magpie/var` → `/vol1/@appdata/magpie`。
   - 保持 Web 端口 `3430`、本地网关 `3425`（桌面应用直接打开 magpie 自带后台）。
   - 桌面显示名仍为 `magpie`，图标使用原 magpie 图标。
   - 包版本递增（当前 `1.0.10`），保证能覆盖已安装版本。
3. **生命周期与自动更新**
   - `packaging/cmd/main` 只管理 magpie 本体进程（`magpie web --addr 0.0.0.0:3430 --no-open`），保留 `HOME` / XDG、`web.key` 和 Bun 解析逻辑。
   - `start` 启动前查询 `MAGPIE_REPO`（默认 `https://github.com/yetone/magpie-releases`）的 `/releases/latest`，按架构下载 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS`，校验 SHA-256 后替换 `${TRIM_APPDEST}/magpie`。
   - 已安装版本一致时跳过下载；网络或校验失败时保留旧二进制继续启动；没有可用二进制时启动失败并清理进程。
   - `MAGPIE_UPDATE_OFF=1` 可跳过自动更新；`MAGPIE_REPO` 可覆盖仓库地址。
   - `status` 检查 magpie 进程存活 + `3430` 端口可达；`stop` 只停 magpie 本体并清理 `app.pid`。
   - 启动或升级时清理旧版遗留的面板/代理进程、`app.sock`、`web.sock` 和 `target/panel/`。
   - 不修改 `wizard/install` 的密钥流程和 `config/privilege` 的 `run-as: package`。
4. **版本与发布**
   - `packaging/VERSION`、`packaging/manifest` 的 `version`、Git tag、Release 资产名一致：`v<version>` / `magpie-<version>-fnos-{x86,arm64}.fpk`。
   - `dist/SHA256SUMS` 使用 basename 条目；发布资产为两个 fpk + `SHA256SUMS`。
   - 已发布 tag 不得复用或重打；需要修改时递增版本。
   - `dist/`、`*.fpk` 不入库。

## 3. 关键文件地图

| 文件 | 职责 |
|------|------|
| `packaging/VERSION` | 当前壳包版本单一来源 |
| `packaging/manifest` | 应用元数据、3430、`magpie.main`、bunjs |
| `packaging/app/ui/config` | 唯一桌面入口 `magpie.main` → `http://<host>:3430/` |
| `packaging/cmd/main` | magpie 本体生命周期 + 启动时自动拉取最新上游二进制 |
| `packaging/cmd/upgrade_init` | 升级前清理旧版残留面板/代理进程 |
| `packaging/cmd/upgrade_callback` | 升级后清理旧版 socket、`panel.pid`、`panel/` 目录 |
| `packaging/cmd/uninstall_init` | 卸载前兜底清理旧版面板/代理进程 |
| `packaging/build.sh` | Linux 下双架构壳包构建，不下载/嵌入 magpie 或面板 |
| `packaging/tests/test_shell.py` | 壳包元数据、包内容、自动下载与旧面板清理测试 |

## 4. 常用命令

```bash
# 语法检查
bash -n packaging/cmd/main packaging/build.sh packaging/cmd/upgrade_init packaging/cmd/upgrade_callback
python3 -m py_compile packaging/tests/test_shell.py

# 全量测试
python3 -m unittest discover -s packaging/tests -v

# Linux 构建（fnpack 为 Linux 二进制）
bash packaging/build.sh

# 解包检查
tar -xOzf dist/fnos-x86/magpie-1.0.10-fnos-x86.fpk manifest
tar -tzf dist/fnos-x86/magpie-1.0.10-fnos-x86.fpk
```

## 5. 发布流程

1. 递增 `packaging/VERSION` 与 `packaging/manifest` 的 `version`，更新测试中的版本断言。
2. 运行测试和 `bash -n` / `python3 -m py_compile`。
3. Linux 执行 `bash packaging/build.sh`（macOS 可在 Lima VM 的 `/tmp` 中构建后复制回 `dist/`）。
4. 提交并推送 `origin master`。
5. 新建并推送 `v<version>` tag，执行：
   ```bash
   gh release create v<version> \
     --repo FateLightX/magpie-fnos \
     --title "v<version> · magpie" \
     --notes-file docs/releases/v<version>.md \
     --latest \
     dist/fnos-x86/magpie-<version>-fnos-x86.fpk \
     dist/fnos-arm64/magpie-<version>-fnos-arm64.fpk \
     dist/SHA256SUMS
   ```
6. 回下载校验 `shasum -a 256 -c SHA256SUMS`，确认 manifest 中 `appname=magpie`、版本正确且无面板文件。
