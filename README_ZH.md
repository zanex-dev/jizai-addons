# 自在法可选组件

<p align="center"><a href="README.md">English</a> · <strong>简体中文</strong> · <a href="CHANGELOG_ZH.md">更新日志</a></p>

这里收录了[自在法](https://github.com/zanex-dev/jizaihou)的可选组件。想在 Codex 或 Antigravity 里查看本机诊断信息，下载第一个压缩包就够了。每个工具都能单独接入。

## Windows 下载

安装带 tkinter 和 pip 的 Python 3.15，完整解压所选的 ZIP，保留同目录的启动器和程序文件。可用 [SHA256SUMS](downloads/SHA256SUMS) 核对下载。

| 下载 | 适合什么场景 | 从哪里开始 |
| --- | --- | --- |
| [四个只读 MCP](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/Jizai-public.zip) | 查看 Codex 模型和用量、Antigravity 上下文、Kiss-Shot 队列或隐私策略声明 | 例如双击 `jizai_models.cmd`，选客户端，确认「接入」后重新加载客户端。[完整说明](docs/public.md) |
| [刃下心](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/Jizai-guard.zip) | 在自在法里拦截受限动作，按目录临时授权 | 双击 `jizai_guard.cmd`，核对自在法使用的解释器后确认安装。与 agent-blindfold 共用凭证。[作用范围](docs/guard.md) |
| [模型指纹面板](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/Jizai-fingerprint.zip) | 用相同条件的样本比较模型行为变化 | 双击 `jizai_fingerprint_lab.cmd`。可选的只读 MCP 使用 `jizai_fingerprint.cmd`。[采样说明](docs/fingerprint.md) |

诊断工具按需读取本机记录。客户端能看到汇总、时间和部分标识。模型声明和行为相似度都不能确定后台模型身份。指纹面板首次准备参考库需要联网，主动选择「Codex 三次采样」会消耗模型额度。

### 第一次查询

接入模型工具后，可以直接问助手「用 jizai_models 查今天有几次明确记录的模型切换」。如果返回 `history_missing`，请检查 Codex 桌面端的历史库和 `CODEX_HOME`。要停用，回到同一启动器，选中客户端并点「移除」。[升级时如何处理旧文件](docs/public.md#更新已接入的工具)。

## 自在法 Python 插件

已安装自在法的用户还可以在同一 Python 环境中安装 wheel。把下方命令中的文件名换成下载的插件文件名，安装后重启自在法。上面的 ZIP 可以独立于这两个 wheel 使用。

- [模型观察 0.1.0](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/jizai_model_observer-0.1.0-py3-none-any.whl) 增加 `model_snapshot` 命令和 `jizai-models snapshot --json` 命令行入口。[源码和测试](plugins/jizai-model-observer)
- [长连接保活与浏览器操作 0.2.0](downloads/jizai_keepalive-0.2.0-py3-none-any.whl) 为浏览器连接和 JRP 事件订阅提供保活策略。若宿主支持 `include_skill`，以 `mcp --cdp-reuse` 启动后，用 `jizai_cdp_targets(status_only=true, include_skill=true)` 一次读取[浏览器子技能](plugins/jizai-keepalive/jizai_keepalive/skills/jizai-browser/SKILL.md)和实际保活状态。旧宿主支持 `--hold-s` 或 `--cdp-reuse` 时仍可使用原有保活策略。[安装和使用](https://github.com/zanex-dev/jizaihou/blob/main/docs/connection_keepalive.md#开始使用) · [插件源码和测试](plugins/jizai-keepalive) · [旧版 0.1.0](downloads/jizai_keepalive-0.1.0-py3-none-any.whl)

```powershell
python -m pip install --no-deps .\jizai_model_observer-0.1.0-py3-none-any.whl
jizai-models snapshot --json
```

仓库中的 `.pyz` 和 `.whl` 均可作为 ZIP 打开并查看 Python 源码。克隆仓库后运行 `python -B -m unittest discover -s tests`，可在临时目录验证下载文件和 5 个 MCP 的启动。测试不会注册客户端或调用模型。

<!-- license-std:start block="readme-license-zh" -->
## 许可证

- **许可协议**：[`PolyForm-Noncommercial-1.0.0`](LICENSE)（非商业源码可见许可；[官方原文](https://polyformproject.org/licenses/noncommercial/1.0.0)）。超出 Permitted Purpose 的使用须事先取得 [`zanex-dev`](https://github.com/zanex-dev) 书面授权。

**外部贡献**：欢迎通过 Issue 交流与反馈；在未事先签署允许 `zanex-dev` 进行商业双许可的书面贡献者授权协议前，本仓库暂不合并外部代码 PR，也不直接采纳通过 Issue、Discussion 或其他渠道提交的外部可版权代码/文档补丁（无书面协议时仅可基于事实性问题反馈独立实现）。
<!-- license-std:end -->
