# magpie for fnOS

把 [magpie](https://github.com/yetone/magpie)（多 Agent 统一的本地模型网关）做成飞牛 fnOS 原生**壳包**：应用包只带生命周期脚本，不包含面板或 magpie 二进制；启动时自动查询并下载上游最新 magpie，校验 SHA-256 后启动。

- 上游项目：https://github.com/yetone/magpie
- 上游开发者：yetone
- 发布仓库：https://github.com/FateLightX/magpie-fnos
- 当前版本：`1.0.10`

## 特点

- **纯净壳包**：包内没有控制面板，也没有 `/app/magpie`、`/app/magpie/panel` 等外部网关入口。
- **桌面直达后台**：桌面点击「magpie」图标，通过 `magpie.main` 直接打开 `http://<NAS 地址>:3430/`。
- **启动自动更新**：每次 `cmd/main start` 查询 `yetone/magpie-releases/releases/latest`，下载对应架构的 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS`，校验后替换 `${TRIM_APPDEST}/magpie`。
- **失败可回退**：已安装同版本时跳过下载；网络或校验失败时保留旧二进制继续启动（首次安装且无旧二进制时启动失败并写日志）。
- **旧版清理**：升级或启动时会自动停止旧版遗留的面板/代理进程，删除残留的 `app.sock`、`web.sock` 与 `panel/` 目录。

## 下载安装

在 [Releases](https://github.com/FateLightX/magpie-fnos/releases) 下载对应架构的包：

| 架构 | 文件 |
|------|------|
| x86_64 | `magpie-1.0.10-fnos-x86.fpk` |
| ARM64 | `magpie-1.0.10-fnos-arm64.fpk` |

```bash
appcenter-cli install-fpk magpie-1.0.10-fnos-x86.fpk
# 或 ARM64
appcenter-cli install-fpk magpie-1.0.10-fnos-arm64.fpk
```

覆盖升级原 `YUNXI-fi/magpie-fnos` 的 `appname=magpie` 应用，不新增第二个应用：

- 应用目录：`/var/apps/magpie`、`/var/apps/magpie/target`
- 数据目录：`/vol1/@appdata/magpie`（`/var/apps/magpie/var`）
- Web 端口：`3430`
- 本地网关：`3425`
- 桌面入口：`magpie.main`（图标为原 magpie 图标）
- 依赖：`install_dep_apps=bunjs`

安装时填写 16–64 位网页访问密钥（字母、数字及 `. _ ~ -`）。首次登录 Web 界面可用 `http://<设备地址>:3430/?k=<密钥>`。

## 构建

在 Linux 或 GitHub Actions `ubuntu-latest` 运行（`fnpack` 仅提供 Linux 版本）：

```bash
bash packaging/build.sh
```

脚本只调用 `fnpack 1.2.3` 打包 `packaging/`，**不下载、不打入 magpie 二进制，也不复制任何面板文件**。输出：

```text
dist/fnos-x86/magpie-1.0.10-fnos-x86.fpk
dist/fnos-arm64/magpie-1.0.10-fnos-arm64.fpk
dist/SHA256SUMS
```

可选环境变量：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `PKG_VERSION` | 读取 `packaging/VERSION` | 壳包版本 |
| `FNPACK` | 自动查找/下载 | 指定 fnpack 可执行文件 |
| `MAGPIE_CACHE` | `~/.cache/magpie-fpk` | fnpack 与构建缓存目录 |

运行时环境变量：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `MAGPIE_REPO` | `https://github.com/yetone/magpie-releases` | 上游 Release 仓库 |
| `MAGPIE_UPDATE_OFF` | 未设置 | 设为 `1` 跳过启动自动更新，直接使用现有二进制 |

## 目录结构

```text
packaging/
├── build.sh              # 壳包构建（只打包 packaging/）
├── VERSION               # 当前应用包版本
├── manifest              # appname=magpie、3430、bunjs、desktop_applaunchname=magpie.main
├── app/ui/config         # 桌面入口 magpie.main → http://<host>:3430/
├── app/ui/images/        # magpie 图标
├── cmd/main              # 启动时自动拉最新 magpie；start/stop/restart/status
├── cmd/upgrade_init      # 升级前清理旧版残留面板进程
├── cmd/upgrade_callback  # 升级后清理旧版 socket 与 panel/ 目录
├── config/               # privilege（run-as=package）、resource
└── wizard/install        # 安装时收集网页访问密钥
tests 位于 packaging/tests/test_shell.py（不进入 fpk）
```

## 测试

```bash
bash -n packaging/cmd/main packaging/build.sh
python3 -m unittest discover -s packaging/tests -v
```

AI/开发约束见 `AGENTS.md` 和 `docs/AI_CONTEXT.md`。
