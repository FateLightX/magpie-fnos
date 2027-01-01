# magpie v1.0.6

> v1.0.7 起面板头部不再显示 `fnOS 应用` 文案。

修复升级后浏览器缓存旧 `app.js` 导致的状态读取错误：

`Cannot set properties of null (setting 'textContent')`

## 原因与修复

- v1.0.5 从页面删除了 `packageVersion` 元素的可见内容，但旧缓存中的 `app.js` 仍会写入该元素。
- `index.html` 保留一个隐藏的 `#packageVersion` 兼容节点，旧缓存 JS 不再因 `null.textContent` 报错。
- `app.css` / `app.js` 增加版本查询参数，避免浏览器继续使用旧静态资源。
- `index.html`、`app.js`、`app.css` 改为 `Cache-Control: no-cache`，后续版本更新不再出现新旧资源混用。

## 其他

- 仍保留 v1.0.5 的局域网地址、Web/面板入口和更新源修正。
- 静态资源版本：`v1.0.6`。

## 资产

- `magpie-1.0.6-fnos-x86.fpk`
- `magpie-1.0.6-fnos-arm64.fpk`
- `SHA256SUMS`
