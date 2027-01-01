# magpie v1.0.8

面板细节与更新检查优化：

- 删除头部 fnOS 图标和 `fnOS 应用` 文案，只保留 magpie 图标与标题
- 更新检查改用 GitHub Releases 页面重定向（`/releases/latest`）和资产 HEAD，不再调用 GitHub REST API，避免未登录 60 次/小时限流
- fnOS 主包和上游最新版本仍显示精确 Release 链接

## 资产

- `magpie-1.0.8-fnos-x86.fpk`
- `magpie-1.0.8-fnos-arm64.fpk`
- `SHA256SUMS`

```bash
shasum -a 256 -c SHA256SUMS
```
