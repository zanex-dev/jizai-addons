# 自在法可选组件更新日志

[English](CHANGELOG.md) · **简体中文**

## jizai-keepalive 0.2.0 · 2026-12-29

新版 [wheel 安装包](downloads/jizai_keepalive-0.2.0-py3-none-any.whl)内附[浏览器操作指南](plugins/jizai-keepalive/jizai_keepalive/skills/jizai-browser/SKILL.md)，介绍怎样复用连接、管理标签页和在后台操作网页。下载后可用 [SHA256SUMS](downloads/SHA256SUMS) 校验文件。

- 如果宿主支持 `include_skill`，用 `jizai mcp --cdp-reuse` 启动后，调用 `jizai_cdp_targets(status_only=true, include_skill=true)` 就能同时获取操作指南和当前任务的连接状态。
- 后续只查状态时可省略 `include_skill`。查询不会建立新连接，也不会延长保活时间。`keepalive_active=true` 且 `remaining_s` 大于零，表示当前连接正在保活。
- 旧宿主仍可沿用原来的空闲探测策略。浏览器连接需要支持 `--cdp-reuse`，JRP 事件订阅需要支持 `--hold-s`。
