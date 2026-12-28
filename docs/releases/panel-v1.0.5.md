# magpie v1.0.5

> v1.0.6 修复了本版本升级后旧 `app.js` 缓存导致的 `textContent` 空节点报错。

面板改为优先使用 NAS 的局域网地址：

- 「打开 Web 界面」：`http://<NAS 局域网 IP>:3430/`
- 「复制网关地址」：`http://<NAS 局域网 IP>:3425/`（仅当网关监听 `0.0.0.0/[::]`；调用需要 Magpie 网关 Key）
- 当前 NAS 检测到的主地址：`10.0.0.5`

## 实现

- 服务端通过 UDP 默认路由探测局域网 IPv4，失败时回退主机地址解析
- `/api/status` 新增：
  - `magpie.web.lan_host`
  - `magpie.web.lan_url`
  - `magpie.gateway.lan_addr`
  - `magpie.gateway.lan_url`
- 前端优先使用 `lan_url`；只有探测不到或网关未监听 LAN 时才回退到本地/浏览器地址
- `/app/magpie/` 仍保留为 fnOS 网关 Web 入口，`/app/magpie/panel/` 为面板入口
- 运行版本右侧不再显示 `fnOS 包 xxx`，包版本仍保留在「版本与更新」卡片中
- 「fnOS 应用包」更新源固定为当前发布仓库 `FateLightX/magpie-fnos`，旧 `YUNXI-fi` 缓存会自动失效，链接指向对应 `v<latest>` Release

## 资产

- `magpie-1.0.5-fnos-x86.fpk`
- `magpie-1.0.5-fnos-arm64.fpk`
- `SHA256SUMS`

```bash
shasum -a 256 -c SHA256SUMS
```
