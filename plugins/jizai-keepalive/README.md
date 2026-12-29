# 自在法长连接保活与浏览器操作

0.2.0 将[浏览器子技能](jizai_keepalive/skills/jizai-browser/SKILL.md)和保活策略打入同一个 wheel。使用支持 `include_skill` 的完整自在法 MCP，在 `jizai_cdp_targets(status_only=true, include_skill=true)` 中同时取回当前任务状态和操作说明。普通状态查询不读取技能文件，也不会新建连接。

`keepalive_available` 表示策略已加载。连接就绪后，`keepalive_active=true` 且 `remaining_s` 为正才表示正在保活。连接复用、开窗、切页和后台操作由宿主执行。老版宿主仍可使用原有的保活策略。Codex 和 Antigravity 需分别启用 `mcp --cdp-reuse`，各自使用自己的连接。

> **先确认宿主支持。** 公开版自在法 v0.10.0 能加载插件，但还没有调用保活策略的入口。请检查 `jizai ui --help` 是否列出 `--cdp-reuse`（浏览器），或 `jizai run watch --help` 是否列出 `--hold-s`（JRP）。只需核对你要使用的那一项。

可选的 Python 3.15+ 插件。安装到运行自在法的同一环境，在本目录执行 `python -m pip install --no-deps .`。启动支持复用的宿主，例如 `jizai ui --cdp-reuse`。在「启动与挂载」中点「连接浏览器」，支持 Chrome、Edge 和提供相同调试接口的浏览器。如浏览器提示授权，请本人确认，再选择保活时长。使用自定义用户数据目录时，在自在法宿主的 `JIZAIHOU_CDP_USER_DATA_DIRS` 中指定含 `DevToolsActivePort` 的本机绝对目录，Windows 下多个目录用分号分隔。仅安装插件不会发起连接。

新版宿主也支持本机 JRP 运行事件流。在「运行卡片」中填写回环地址和任务 ID 后点「连接并保活」，或执行 `jizai run watch --endpoint 127.0.0.1:9000 --run-id demo --hold-s 3600`，把端口与任务名改为实际值。只用 JRP 时无需 `--cdp-reuse`。订阅、快照与只读握手复用同一条 TCP 连接，停止观察不会取消任务。未加载插件时，省略 `--hold-s` 仍可按原方式监听。

| 当前状态 | 插件建议 |
| --- | --- |
| 最近 30 秒内有响应 | 等到空闲满 30 秒 |
| 正在处理请求 | 延后 1 秒复查 |
| 空闲满 30 秒 | 在原连接上探测，限时 5 秒 |
| 首次超时 | 等 5 秒后复核一次 |
| 连续两次超时 | 结束连接 |

宿主负责计时、收发和释放。策略只看时长、忙碌标记和连续超时次数，心跳不会延长选择的截止时间。「关闭保活」恢复普通空闲回收。「立即断开」会释放对应连接。对于 JRP，它只停止观察，后台任务仍会继续运行。断线后不会自动重连，重新连接浏览器时仍需本人确认。

在 `JIZAIHOU_DISABLED_PLUGINS` 中加入 `connection_keepalive` 并重启宿主即可禁用。也可以执行 `python -m pip uninstall jizai-keepalive`。基础连接复用仍可独立工作。

本目录运行 `python -B -m unittest discover -s tests -v` 验证策略。
