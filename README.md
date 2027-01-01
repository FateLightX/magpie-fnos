# magpie for fnOS

把 [magpie](https://github.com/yetone/magpie)（多 Agent 统一的本地模型网关）做成飞牛 fnOS 原生应用：应用包内置 fnOS 桌面内嵌控制面板，启动时自动查询并下载上游最新 magpie，校验 SHA-256 后启动。

- 上游项目：https://github.com/yetone/magpie
- 上游开发者：yetone
- 发布仓库：https://github.com/FateLightX/magpie-fnos
- 当前版本：`1.0.11`

## 特点

- **fnOS 内嵌面板**：桌面点击「magpie」图标，经 fnOS 统一网关 `app.sock` 打开控制面板（`/app/magpie/panel/`）。
- **3430 端口直连**：magpie Web 继续监听 `0.0.0.0:3430`，可通过 `http://<NAS 地址>:3430/` 直接访问。
- **无隐藏 Web 网关**：不注册 `magpie.web`，不启动 `web.sock` 或 `web_proxy.py`。
- **启动自动更新**：每次 `cmd/main start` 查询 `yetone/magpie-releases/releases/latest`，下载对应架构的 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS`，校验后替换 `${TRIM_APPDEST}/magpie`。
- **失败可回退**：已安装同版本时跳过下载；网络或校验失败时保留旧二进制继续启动（首次安装且无旧二进制时启动失败并写日志）。
- **旧代理清理**：启动或停止时清理旧版遗留的 `web-proxy.pid`、`web.sock` 和旧 web proxy 进程。

## 下载安装

在 [Releases](https://github.com/FateLightX/magpie-fnos/releases) 下载对应架构的包：

| 架构 | 文件 |
|------|------|
| x86_64 | `magpie-1.0.11-fnos-x86.fpk` |
| ARM64 | `magpie-1.0.11-fnos-arm64.fpk` |

```bash
appcenter-cli install-fpk magpie-1.0.11-fnos-x86.fpk
# 或 ARM64
appcenter-cli install-fpk magpie-1.0.11-fnos-arm64.fpk
```

覆盖升级原 `YUNXI-fi/magpie-fnos` 的 `appname=magpie` 应用，不新增第二个应用：

- 应用目录：`/var/apps/magpie`、`/var/apps/magpie/target`
- 数据目录：`/vol1/@appdata/magpie`（`/var/apps/magpie/var`）
- Web 端口：`3430`
- 本地网关：`3425`
- 桌面入口：`magpie.panel`（fnOS 内嵌 iframe）
- 依赖：`install_dep_apps=bunjs`

安装时填写 16–64 位网页访问密钥（字母、数字及 `. _ ~ -`）。首次登录 Web 界面可用 `http://<设备地址>:3430/?k=<密钥>`。

## 构建

在 Linux 或 GitHub Actions `ubuntu-latest` 运行（`fnpack` 仅提供 Linux 版本）：

```bash
bash packaging/build.sh
```

脚本只调用 `fnpack 1.2.3` 打包 `packaging/` 并嵌入 `panel/app/` 面板源码，**不下载、不打入 magpie 二进制**。输出：

```text
dist/fnos-x86/magpie-1.0.11-fnos-x86.fpk
dist/fnos-arm64/magpie-1.0.11-fnos-arm64.fpk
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
├── build.sh              # 嵌入面板并构建双架构壳包
├── VERSION               # 当前应用包版本
├── manifest              # appname=magpie、3430、bunjs、micro_app、magpie.panel
├── app/ui/config         # 唯一入口 magpie.panel → /app/magpie/panel/（app.sock）
├── app/ui/images/        # magpie 图标
├── cmd/main              # 自动更新 magpie；管理 magpie、3430 端口与内嵌面板
├── config/               # privilege（run-as=package）、resource
└── wizard/install        # 安装时收集网页访问密钥
panel/
├── app/server.py         # 面板后端（Python 3 标准库）
├── app/www/              # 面板静态资源
└── tests/                # 面板测试
```

## 测试

```bash
bash -n packaging/cmd/main packaging/build.sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s packaging/tests -v
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s panel/tests -v
```

AI/开发约束见 `AGENTS.md` 和 `docs/AI_CONTEXT.md`。
