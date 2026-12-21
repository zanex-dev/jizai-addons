# 自在法 · 四个可选 MCP

解压后双击需要的 .cmd，选择 Codex 或 Antigravity，点「接入」并确认，随后重新加载客户端。每个包只注册同名的一个只读工具。可以只装其中一个。再次打开同一入口选「移除」即可撤下该客户端的注册。

| 双击入口 | 能查到什么 | 可直接对助手说 |
| --- | --- | --- |
| jizai_models.cmd | Codex 客户端选择、服务端声明、明示路由变化、辅助模型、用量、转写错误、重试与邻近周额度 | 用 jizai_models 查昨天的语音失败，看看有没有明示的模型切换。 |
| jizai_context.cmd | Acerola-Orion 的 Antigravity 步数、模型、缓存读取量、额度和当天上下文 | 用 jizai_context 看今天的上下文还剩多少缓存时间。 |
| jizai_queue.cmd | Kiss-Shot 任务状态、待上传对象与回执计数 | 用 jizai_queue 查有没有任务在排队。 |
| jizai_privacy.cmd | 刃下心的钩子、时长策略声明和本 Python 环境中拦截插件的安装信息 | 用 jizai_privacy 查当前配置的有效期。 |

模型和上下文可指定本地日期 YYYY-MM-DD 与明细条数 limit，默认今天和 5 条，最多 50 条。队列和隐私查询无参数。模型记录按响应计数，辅助任务单列。服务端声明和实际执行模型可能不同，backend_identity 固定标作 unknown。日志有保留期限，缺数时结合 warnings 和 runtime_log 判断。失败的转写可能没落入附件计数。附近一次额度只供定位时间，不代表故障原因。

工具按请求读取本机诊断信息。返回值包含计数、模型名、时间和部分会话、回合、响应标识，调用方可以看到这些信息。不会返回会话正文、原始错误、媒体、队列载荷或授权凭证。隐私查询只检查声明，enforcement 为 unverified。实际执行拦截请单独使用刃下心策略包。

## 使用条件

### 模型来源与持续观察

若 `jizai_models` 提示 `history_missing`，请检查 Codex 桌面端是否已写入历史库，以及 `CODEX_HOME` 是否指向正确的目录。遇到损坏的记录，工具会尽量保留有效统计，并在 `partial` 结果中列出 `malformed_record`。当天的计数可能不完整。

今天的 jizai_models 包含本机 models_cache.json 当前可见及隐藏型号、输入模态、上下文长度和本地首次观察时间。目录首次读取作为起点，新增和移除均相对上次成功读取。首次观察时间只代表本站记录。安装指纹参考库后按完整模型 ID 标记覆盖，空值表示未准备参考库。历史日期不附加当前目录。

MCP 每次查询时读取数据。要保持观察，双击 jizai_models.cmd 并点「持续监测」。它在前台每五秒采集一次，按 Ctrl+C 停止，不会自启或发起模型请求。默认 Codex 目录的首次观察时间和上次型号列表保存在 %LOCALAPPDATA%/Jizaihou/catalog.json。未启用监视器或指定其他 CODEX_HOME 时，首次观察只在进程内保留。

turn_selections 来自回合选择，selected_models 保留按响应用量记录统计的旧口径。server_reports 按序列出每轮最近的声明，server_report_count 是总条数。reroutes 合并同一回合可以配对的运行日志差异与明确换模事件，保留 evidence。缺少回合 ID 时仅在同会话、同方向的两秒内有唯一候选时合并。缺少服务端声明时 mismatch_reports 为空，routing_evidence 显示 events_only 或 no_declarations。reroute_count 是已记录的变化次数，无法推断服务端未声明的切换。

Antigravity 的 model_source 为 response、selection、unknown 或 legacy。新版 Orion 在同步新增或重算步骤时分别记录模型选择与响应字段。只有沿用选择值的步骤不计入 reported_models_by_step。旧账本仍可查询，旧行的两个来源按未知处理。展示名与标识不同可能来自别名。

- Windows 上的 Python 3.15，含 tkinter。启动器优先使用 py -3.15。建议解压到自己的可信目录，保留同名 .cmd 和 .pyz。
- 模型工具依赖本机 Codex 桌面端的历史库、会话记录和诊断日志，默认使用用户目录中的 .codex，支持 CODEX_HOME。无需转发网络流量。
- 上下文工具读取 ~/.gemini/acerola_orion/ledger.db，当天的额外实时信息依赖该 Python 环境中已安装的 Acerola-Orion。指定 ACEROLA_ORION_HOME 时只读对应账本。
- 队列工具优先使用 KISS_SHOT_WORK_DIR，其次读取 %LOCALAPPDATA%/Jizaihou/addons/jizai_queue.toml 中的 work_dir 本地绝对目录。两者都没有时，从 kiss_shot 安装位置找 .kissshot_jobs.sqlite3。显式指定目录时也兼容旧面板的 .jobs.sqlite3。两种账本同时存在时优先使用前者。旧格式只统计累计回执，缺少销毁和更新时间的字段显示为 null。缺少账本会报告 ledger_missing，不会创建空库。
- 「接入」确认后，会复制单个工具到 %LOCALAPPDATA%/Jizaihou/addons，修改所选客户端的 .codex/config.toml 或 .gemini/config/mcp_config.json。已有配置在同级 _versions 下保留副本，如含敏感信息请一并保护。遇到不同的同名条目停止写入。移除注册后会保留共享的 .pyz 文件，两个客户端都已移除时可手动删除该文件。

## 更新已接入的工具

如果提示已有其他版本，请先在用过该工具的每个客户端中移除它的注册，重新加载客户端。把 `%LOCALAPPDATA%/Jizaihou/addons` 中对应的旧 `.pyz` 移到备份目录，再通过新包的同名 `.cmd` 重新接入。其他工具可以照常使用。
