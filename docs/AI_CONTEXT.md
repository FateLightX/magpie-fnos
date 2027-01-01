# AI Context

## 一句话目标

维护飞牛 fnOS 应用 `appname=magpie`：fnOS 桌面通过单一 `magpie.panel` iframe（`app.sock` → `/app/magpie/panel/`）打开控制面板，同时 magpie 本体保持 `0.0.0.0:3430` 端口直连；启动时自动下载上游最新 `magpie` 二进制。

## 仓库与版本

- 原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`
- 当前发布仓库：`https://github.com/FateLightX/magpie-fnos`
- 上游 Release：`https://github.com/yetone/magpie-releases`
- 当前版本：`1.0.13`（tag `v1.0.13`）

## 目录与运行契约

| 项目 | 值 |
|------|----|
| `appname` | `magpie` |
| 安装目录 | `/var/apps/magpie`、`/var/apps/magpie/target` |
| 数据目录 | `/vol1/@appdata/magpie`（`/var/apps/magpie/var`） |
| 桌面入口 | `magpie.panel` → `/app/magpie/panel/`（`app.sock`，仅 iframe） |
| Web 端口 | `0.0.0.0:3430` 直连开放 |
| 本地网关 | `127.0.0.1:3425` |
| 依赖 | `install_dep_apps=bunjs` |
| 二进制位置 | `${TRIM_APPDEST}/magpie`（启动时自动拉取） |
| 已安装版本记录 | `${TRIM_PKGVAR}/magpie.version` |
| 密钥文件 | `${TRIM_PKGVAR}/web.key` |

## 生命周期行为

1. `start`：
   - 若 magpie、3430 端口、面板进程与 `/api/health` 都正常，清理旧 web proxy 残留后直接成功。
   - 否则停止旧面板/magpie，清理旧 `web-proxy.pid` / `web.sock` / 旧 web proxy 进程；不清除 `target/panel/`。
   - 优先从 `${TRIM_PKGVAR}/bin/` 的版本化缓存激活 `${TRIM_APPDEST}/magpie`；已有可执行二进制则直接进入启动流程，不同步等待 GitHub。
   - 没有二进制且无缓存时，才同步执行 `update_magpie`（查询超时默认 10 秒、单文件下载默认 90 秒）并激活。
   - 启动 `magpie web --addr 0.0.0.0:3430 --no-open`，保持 `HOME` / XDG 和 `MAGPIE_WEB_KEY`。
   - 启动面板 `target/panel/server.py`，监听 `app.sock`，`GATEWAY_PREFIX=/app/magpie/panel`。
   - 二者就绪后才启动后台更新进程（单实例锁 `bin/update.lock`）：下载并校验新版本写入 `${TRIM_PKGVAR}/bin/` 缓存，下次 `start` 自动激活，不重启当前服务。
2. `status`：magpie 进程存活、3430 可连接、面板进程存活且 `app.sock /api/health` 200 → 退出码 `0`，否则 `3`。
3. `stop`：停止面板与 magpie，清理 `app.pid`、`panel.pid`、`app.sock` 和旧 web proxy 残留。

## 硬约束

- `packaging/app/ui/config` 仅保留 `magpie.panel` 一个 iframe 入口，`gatewaySocket=app.sock`、`gatewayPrefix=/app/magpie/panel`，不包含 `microApp`。
- 禁止恢复 `magpie.web`、`/app/magpie` Web 网关入口、`web.sock` 与 `panel/app/web_proxy.py`。
- `manifest` 保持 `appname=magpie`、`desktop_applaunchname=magpie.panel`、`service_port=3430`、`disable_authorization_path=true`，不包含 `micro_app`。
- 面板静态页只接受 fnOS iframe：顶层文档导航（`Sec-Fetch-Dest: document`）返回 403；`/app/magpie` 不注册。
- 面板读取只读状态，不读取/返回 `web.key`、`settings.json`；除 `/api/health` 外面板 API 校验 `X-Trim-Userid`。
- `packaging/build.sh` 嵌入 `panel/app/`，不下载或嵌入 magpie 二进制。
- 版本三处一致：`packaging/VERSION`、`packaging/manifest`、Git tag / Release 资产名。

## 开发与验证命令

```bash
bash -n packaging/cmd/main packaging/build.sh
python3 -m py_compile panel/app/server.py panel/tests/test_server.py packaging/tests/test_shell.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s packaging/tests -v
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s panel/tests -v
bash packaging/build.sh   # 在 Linux 中执行
```
