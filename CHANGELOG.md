# Jizaihou Add-ons changelog

**English** · [简体中文](CHANGELOG_ZH.md)

## jizai-keepalive 0.2.0 · 2026-12-29

The [wheel](downloads/jizai_keepalive-0.2.0-py3-none-any.whl) now includes a [browser guide](plugins/jizai-keepalive/jizai_keepalive/skills/jizai-browser/SKILL.md) for reusing a connection, managing tabs and working in the background. Check the download against [SHA256SUMS](downloads/SHA256SUMS).

- On a host that supports `include_skill`, start `jizai mcp --cdp-reuse` and call `jizai_cdp_targets(status_only=true, include_skill=true)` to get the guide and the current task’s connection status together.
- Omit `include_skill` for subsequent checks. A status check neither opens a connection nor extends the hold. An active hold shows `keepalive_active=true` and a positive `remaining_s`.
- Older hosts can still use the existing idle policy for browsers with `--cdp-reuse` or for JRP event subscriptions with `--hold-s`.
