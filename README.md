# magpie for fnOS

把 [magpie](https://github.com/yetone/magpie)（多 Agent 统一的本地模型网关）做成飞牛 fnOS 原生**壳包**：应用包只带启动脚本和控制面板，启动时自动查询并下载上游最新 magpie，校验 SHA-256 后原子替换；失败时保留旧二进制继续启动。

- 上游项目：https://github.com/yetone/magpie
- 上游开发者：yetone
- 发布仓库：https://github.com/FateLightX/magpie-fnos
- 本仓库只提供 fnOS 打包（第三方，`source=thirdparty`）

## 下载安装

在 [Releases](https://github.com/FateLightX/magpie-fnos/releases) 下载对应架构的包：

| 架构 | 文件 |
|------|------|
| x86_64 | `magpie-<版本>-fnos-x86.fpk` |
| ARM64 | `magpie-<版本>-fnos-arm64.fpk` |

```bash
appcenter-cli install-fpk magpie-1.0.5-fnos-x86.fpk
```

这个包就是原 `YUNXI-fi/magpie-fnos` 的 `appname=magpie` 应用，会**覆盖升级**之前安装的 magpie，不会新增第二个应用：

- 应用目录仍为 `/var/apps/magpie`、`/var/apps/magpie/target`
- 数据目录仍为 `/vol1/@appdata/magpie`
- Web 端口仍为 `3430`，本地网关仍为 `127.0.0.1:3425`
- 桌面入口仍显示为「magpie」，图标仍为 magpie 图标；面板入口为 `/app/magpie/panel/`

安装时仍需填写 16–64 位网页访问密钥（字母、数字及 `. _ ~ -`）。应用依赖应用商店的 **Bun**（`install_dep_apps=bunjs`），插件运行时会复用该 Bun。

## 功能

- 桌面点击「magpie」打开内置控制面板（fnOS 统一网关 `/app/magpie/panel/`）
- 面板的「打开 Web 界面」使用 `/app/magpie/`，由 `web.sock` 代理到本机 `3430`
- 「打开 Web 界面」和「复制网关地址」优先展示 NAS 局域网地址（例如 `10.0.0.5:3430` / `10.0.0.5:3425`），不再固定回环地址
- 运行版本、应用包版本、PID、模型数、健康状态
- CPU 占用、RSS 内存占用、运行时间、主机架构、二进制 ELF 信息
- 依赖列表与 Bun 运行时版本/路径
- 打开 magpie Web 界面、复制本地网关地址、跳转上游和发布仓库
- 只读检查更新：magpie 内核与 fnOS 应用包，不触发 magpie 自更新
- 启动自动更新：`cmd/main start` 查询 `yetone/magpie-releases/releases/latest`，下载对应架构的 `magpie-cli-linux-{amd64,arm64}` 与 `SHA256SUMS`，校验通过后替换 `${TRIM_APPDEST}/magpie`；已安装同版本时跳过下载

## 使用

- 控制面板：桌面点击「magpie」，或访问 `https://<nas>:5667/app/magpie/panel/`
- magpie 网页：面板按钮打开 `http://<NAS 局域网地址>:3430/`
- 局域网网关：复制按钮给出 `http://<NAS 局域网地址>:3425/`（调用需 Magpie 网关 Key）
- 本地模型网关：`http://127.0.0.1:3425`，供运行在本机的 Agent 使用
- 数据与配置：`/vol1/@appdata/magpie`（`/var/apps/magpie/var` 指向该目录），升级后保留
- 运行用户：`config/privilege` 使用 `run-as: package`，fnOS 映射为以 `appname` 命名的专用用户 `magpie`

## 构建

在 Linux 或 GitHub Actions `ubuntu-latest` 运行（`fnpack` 仅提供 Linux 版本）：

```bash
bash packaging/build.sh
```

脚本只下载 `fnpack 1.2.3`，把 `panel/app/` 内嵌到应用包的 `target/panel/`；**不再把 magpie 二进制打进 fpk**。输出：

```text
dist/fnos-x86/magpie-1.0.5-fnos-x86.fpk
dist/fnos-arm64/magpie-1.0.5-fnos-arm64.fpk
dist/SHA256SUMS
```

可用环境变量：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `PKG_VERSION` | 读取 `packaging/VERSION` | 壳包版本，用于覆盖升级 |
| `FNPACK` | 自动查找/下载 | 指定 fnpack 可执行文件 |

运行时可用环境变量（写入 `cmd/main` 环境）：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `MAGPIE_REPO` | `https://github.com/yetone/magpie-releases` | 上游 Release 仓库 |
| `MAGPIE_UPDATE_OFF` | 未设置 | 设为 `1` 跳过启动时自动更新，直接使用现有二进制 |

## 目录结构

```text
packaging/
├── build.sh              # 嵌入面板、双架构壳包构建
├── VERSION               # 当前应用包版本
├── manifest              # appname=magpie、3430、bunjs、micro_app
├── app/ui/config         # magpie.panel → /app/magpie/panel/；magpie.web → /app/magpie/
├── app/ui/images/        # magpie 图标
├── cmd/main              # 自动拉取最新 magpie，并管理 magpie、Web 代理与面板
├── config/               # privilege（run-as=package）、resource
└── wizard/install        # 安装时收集网页访问密钥
panel/
├── app/server.py         # 面板后端（Python 3 标准库）
├── app/web_proxy.py      # Unix socket → 127.0.0.1:3430 原始 TCP 代理
├── app/www/              # 面板前端静态资源
├── tests/                # 自动化测试
└── README.md             # 面板说明
preview/                  # 静态 UI 预览
docs/                     # AI/开发/API/Release 文档
```

## 文档

- [AGENTS.md](AGENTS.md)
- [llms.txt](llms.txt)
- [docs/AI_CONTEXT.md](docs/AI_CONTEXT.md)
- [docs/panel-architecture.md](docs/panel-architecture.md)
- [docs/panel-api.md](docs/panel-api.md)
- [docs/panel-development.md](docs/panel-development.md)
- [docs/releases/panel-v1.0.5.md](docs/releases/panel-v1.0.5.md)
- [panel/README.md](panel/README.md)
