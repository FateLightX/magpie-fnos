# AI Context

## 一句话目标

维护一个飞牛 fnOS **纯壳包** `appname=magpie`：包内不含面板、不含 `magpie` 二进制、不提供 `/app/magpie` 或 `/app/magpie/panel` 网关入口；桌面图标 `magpie.main` 直接打开 `3430` 的 magpie 后台，启动时自动下载上游最新 `magpie` 二进制。

## 仓库与版本

- 原始打包仓库：`https://github.com/YUNXI-fi/magpie-fnos`
- 当前发布仓库：`https://github.com/FateLightX/magpie-fnos`
- 上游 Release：`https://github.com/yetone/magpie-releases`
- 当前版本：`1.0.10`（tag `v1.0.10`）

## 目录与运行契约

| 项目 | 值 |
|------|----|
| `appname` | `magpie` |
| 安装目录 | `/var/apps/magpie`、`/var/apps/magpie/target` |
| 数据目录 | `/vol1/@appdata/magpie`（`/var/apps/magpie/var`） |
| 桌面入口 | `magpie.main` → `http://<host>:3430/` |
| Web / 本地网关 | `3430` / `3425` |
| 依赖 | `install_dep_apps=bunjs` |
| 二进制位置 | `${TRIM_APPDEST}/magpie`（启动时自动拉取） |
| 已安装版本记录 | `${TRIM_PKGVAR}/magpie.version` |
| 密钥文件 | `${TRIM_PKGVAR}/web.key` |

## 生命周期行为

1. `start`：
   - 若 `status_app` 已为真，顺手清理旧版遗留的面板/代理进程与 socket 后直接成功返回。
   - 否则停掉 magpie、清理旧版 `panel.pid` / `web-proxy.pid` / `app.sock` / `web.sock` / `target/panel/`。
   - 调用 `update_magpie` 检查最新 tag，下载并校验 SHA-256；失败时若已有二进制则继续用旧版启动。
   - 启动 `magpie web --addr 0.0.0.0:3430 --no-open`，保持 `HOME` / XDG 和 `MAGPIE_WEB_KEY`。
2. `status`：`app.pid` 指向本应用二进制进程且 `3430` 可连接 → 退出码 `0`，否则 `3`。
3. `stop`：只结束本应用 magpie 进程并删除 `app.pid`。
4. `upgrade_init` / `upgrade_callback`：额外清理旧版残留面板进程、`app.sock`、`web.sock`、`panel/` 目录。

## 硬约束

- 禁止恢复 `panel/`、`preview/`、`web_proxy.py` 或任何 `gatewayPrefix` / `gatewaySocket`。
- `manifest` 保持 `appname=magpie`、`desktop_applaunchname=magpie.main`、`service_port=3430`，不包含 `micro_app`。
- `packaging/build.sh` 只复制 `packaging/`，不下载或嵌入 magpie 二进制。
- 版本三处一致：`packaging/VERSION`、`packaging/manifest`、Git tag / Release 资产名。

## 开发与验证命令

```bash
bash -n packaging/cmd/main packaging/build.sh
python3 -m py_compile packaging/tests/test_shell.py
python3 -m unittest discover -s packaging/tests -v
bash packaging/build.sh   # 在 Linux 中执行
```
