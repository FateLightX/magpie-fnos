# magpie 控制面板

控制面板内嵌在 `appname=magpie` 的 fnOS 应用包中，只在 fnOS 桌面内通过统一网关 iframe 打开。

## 入口

- 桌面默认入口：`magpie.panel`
- fnOS 网关：`app.sock`，前缀 `/app/magpie/panel`，页面 `/app/magpie/panel/`
- 仅允许 fnOS 桌面 iframe 加载；浏览器顶层直接打开静态页返回 403
- magpie Web：独立监听 `0.0.0.0:3430`，直接访问 `http://<NAS 地址>:3430/`
- 不注册隐藏的 `magpie.web` / `/app/magpie` Web 网关，不启动 `web.sock` 或 `web_proxy.py`

## 安全与只读

- 除 `/api/health` 外，`/api/*` 要求 fnOS 网关传入的 `X-Trim-Userid`
- 本地调试可使用 `PANEL_PORT` 绑定 `127.0.0.1`，生产只监听 `${TRIM_APPDEST}/app.sock`
- 面板不读取、不返回 `web.key`、`settings.json` 或任何密钥
- 检查更新只读，不执行 magpie 自更新

## 构建与测试

`packaging/build.sh` 会把 `panel/app/server.py` 与 `panel/app/www/` 复制到 fpk 的 `target/panel/`。

```bash
bash -n packaging/cmd/main packaging/build.sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s panel/tests -v
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s packaging/tests -v
```
