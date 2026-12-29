# Jizaihou Add-ons

<p align="center"><strong>English</strong> · <a href="README_ZH.md">简体中文</a> · <a href="CHANGELOG.md">Changelog</a></p>

Optional tools for [Jizaihou](https://github.com/zanex-dev/jizaihou). To inspect local activity in Codex or Antigravity, download the first ZIP and enable only the tools you want.

## Windows downloads

Use Python 3.15 with tkinter and pip. Extract the whole ZIP before opening a launcher. The launchers and detailed guides are in Chinese. Check file hashes against [SHA256SUMS](downloads/SHA256SUMS).

| Download | Use it for | First step |
| --- | --- | --- |
| [Four read-only MCP tools](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/Jizai-public.zip) | Codex model usage, Antigravity context, the Kiss-Shot queue or declared privacy settings | Open a launcher such as `jizai_models.cmd`, select your client, confirm 接入 (connect) and reload the client. [Guide](docs/public.md) |
| [Privacy Guard](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/Jizai-guard.zip) | Filter actions in Jizaihou and issue time-limited grants for specific directories | Open `jizai_guard.cmd` and verify the Python interpreter before installing. Grants are shared with agent-blindfold. [Scope](docs/guard.md) |
| [Model Fingerprint Lab](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/Jizai-fingerprint.zip) | Compare behavior across samples collected under the same conditions | Open `jizai_fingerprint_lab.cmd`. To add the optional read-only MCP tool, use `jizai_fingerprint.cmd`. [Sampling guide](docs/fingerprint.md) |

Diagnostics read local records on demand and share counts, timestamps and some identifiers with your client. Model declarations and behavior scores cannot establish backend identity. Preparing the reference library requires network access. Opting into three Codex samples consumes model quota.

### Try a query

After connecting the model tool, ask your assistant “Use jizai_models to count explicitly recorded model changes today.” If you see `history_missing`, check the Codex desktop history database and `CODEX_HOME`. To disconnect, select the same client in the launcher and choose 移除 (remove). Before upgrading, disconnect the tool in all clients, reload them and move its previous `.pyz` from `%LOCALAPPDATA%/Jizaihou/addons` to a backup folder.

## Python plugins for Jizaihou

Install the chosen wheel in the environment that runs Jizaihou, then restart the host. The ZIP packages above work independently of these two wheels.

- [Model Observer 0.1.0](https://raw.githubusercontent.com/zanex-dev/jizai-addons/main/downloads/jizai_model_observer-0.1.0-py3-none-any.whl) adds the `model_snapshot` command and the `jizai-models snapshot --json` CLI. [Source and tests](plugins/jizai-model-observer)
- [Connection Keepalive and browser skill 0.2.0](downloads/jizai_keepalive-0.2.0-py3-none-any.whl) provides idle probes for browser and JRP sessions. With `mcp --cdp-reuse` and a host that supports `include_skill`, request `jizai_cdp_targets(status_only=true, include_skill=true)` for the [browser workflow](plugins/jizai-keepalive/jizai_keepalive/skills/jizai-browser/SKILL.md) and current hold status. Older hosts with `--hold-s` or `--cdp-reuse` can still use the idle policy. [Setup](https://github.com/zanex-dev/jizaihou/blob/main/docs/connection_keepalive.md#开始使用) · [Source and tests](plugins/jizai-keepalive) · [0.1.0](downloads/jizai_keepalive-0.1.0-py3-none-any.whl)

```powershell
python -m pip install --no-deps .\jizai_model_observer-0.1.0-py3-none-any.whl
jizai-models snapshot --json
```

Open any `.pyz` or `.whl` as a ZIP to inspect the Python source. From a clone, run `python -B -m unittest discover -s tests` to verify the downloads and start all five MCP tools in temporary profiles. These tests register no clients and make no model calls.

<!-- license-std:start block="readme-license-en" -->
## License

- **License**: [`PolyForm-Noncommercial-1.0.0`](LICENSE) (Noncommercial Source-Available; [official text](https://polyformproject.org/licenses/noncommercial/1.0.0)). Uses outside its Permitted Purpose require prior written authorization from [`zanex-dev`](https://github.com/zanex-dev).

**External Contributions**: Feedback and bug reports via Issues are welcome. Without a prior written contributor license agreement granting `zanex-dev` commercial dual-licensing rights, external code pull requests are not merged and external copyrightable patches or contributions submitted via Issues, Discussions, or other channels are not incorporated (factual feedback may be independently re-implemented).
<!-- license-std:end -->
