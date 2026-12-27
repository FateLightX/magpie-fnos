# magpie v1.0.1

> 历史版本：v1.0.1 是旧的独立 `magpie-dashboard` 伴生面板。当前版本已改为 `appname=magpie` 单应用覆盖包，请以 `docs/releases/panel-v1.0.2.md` 与 `AGENTS.md` 为准。

独立伴生 fnOS 面板 `magpie-dashboard` 的显示名调整版本：应用图标下方和页面标题从「magpie 面板」改为「magpie」。

## 变更

- `panel/manifest` `display_name`：`magpie`
- `panel/app/ui/config` `title`：`magpie`
- 页面 `<title>`、主标题、顶部版本徽标改为 `magpie` / `v1.0.1`
- 更新卡中的面板条目改名为「面板组件」，避免与真正的 `magpie` 内核混淆
- 内部 `appname=magpie-dashboard`、目录 `/var/apps/magpie-dashboard`、入口 `/app/magpie-dashboard/` 均保持不变
- 原 magpie 应用目录、数据目录、3430/3425 端口保持不变

## 资产

- `magpie-dashboard-1.0.1-fnos-all.fpk`
- `SHA256SUMS`
- fpk SHA-256：`86e454d93f85675cf93176b8e10aee4eea93f207566f51ed9de9a64e5e0b66e1`

## 安装

```bash
appcenter-cli install-fpk magpie-dashboard-1.0.1-fnos-all.fpk
```

## 说明

- 更新检查仍为只读：上游内核（`yetone/magpie-releases`）、原主包（`YUNXI-fi/magpie-fnos` 及发布仓库中包含 `magpie-*.fpk` 的 Release）、面板自身（`magpie-dashboard-*.fpk`）分开识别。
- 面板图标继续复用原 magpie 图标。
- 13 项测试与 Linux 真实 `fnpack 1.2.3` 构建验证通过。
