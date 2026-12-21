"""Human and machine views of the same read-only query."""

import argparse
import json
import sys
import time

from .mcp import serve
from .plugin import discover


def _models(items):
    return "，".join(f"{k} × {v}" for k, v in items.items()) or "无记录"


def format_report(report):
    lines = [f"{report['date']}  本地时间    采集于 {report['observed_at'][11:19]}"]
    for name, r in report["sources"].items():
        lines.append(f"\n{name}  [{r['status']}]")
        if r.get("warnings") or r.get("reason"):
            lines.append("  信息缺口  " + ", ".join(r.get("warnings") or [r["reason"]]))
        if "selected_models" in r:
            lines.extend(
                [
                    f"  客户端选择  {_models(r['turn_selections'])}",
                    f"  用量记录  {_models(r['selected_models'])}",
                    f"  服务器声明  {_models(r['server_models'])}    已记录路由变化 {r['reroute_count']} 次",
                    f"  后台辅助任务  {_models(r['auxiliary_models'])}",
                    f"  带音频的已完成轮次 {r['audio']['completed_turns']}    音频附件 {r['audio']['files']}    失败轮次 {r['failure_count']}",
                ]
            )
            if not r["server_models"]:
                lines.append("  缺少服务端声明，无法核对执行型号。")
            if r.get("last_week_used_pct") is not None:
                lines.append(f"  周额度最近已用 {r['last_week_used_pct']:g}%")
            if r.get("recent"):
                row = r["recent"][0]
                lines.append(
                    f"  最近一轮  {row['started_at'][11:19]}  {row['status']}    响应 {row['responses']}"
                )
            for route in r["reroutes"]:
                lines.append(f"  {route['at'][11:19]}  {route['from_model']} → {route['to_model']}")
            labels = {
                "transcription": "转写结果缺失",
                "audio_unsupported": "模型不支持音频",
                "tls": "TLS 连接失败",
            }
            for row in r["failures"]:
                when = (row["ended_at"] or row["started_at"])[11:19]
                delta = f"整轮 {row['duration_ms']} ms"
                if "since_steer_ms" in row:
                    delta = f"追加输入后 {row['since_steer_ms']} ms"
                lines.append(
                    f"  {when}  {labels.get(row['stage'], '其他失败')}  {delta}  {' '.join(row['signals'])}".rstrip()
                )
        elif "count" in r:
            lines.append(
                f"  账本  {_models(r['ledger_models'])}"
                if "ledger_models" in r
                else f"  记录 {r['count']}"
            )
        if (gw := r.get("gateway", {})).get("status") == "ok":
            lines.append(
                f"  网关  {gw.get('mode', '?')}    在途 {gw.get('inflight_streams', '?')}    "
                f"prod {gw.get('routed_prod', '?')}    daily {gw.get('routed_daily', '?')}    "
                f"连接复用 {gw.get('conn_reused', '?')}    回退重试 {gw.get('fallback_retries', '?')}"
            )
        if "cache" in r:
            lines.append(
                f"  上下文 {r['context_tokens']:,} tokens    缓存 {r['cache']['phase']}    命中率 {r['cache']['hit_rate']:.1%}"
            )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="自在法 · 本机模型运行记录")
    parser.add_argument("mode", nargs="?", choices=["snapshot", "mcp"], default="snapshot")
    parser.add_argument("--source", default="all", help="数据源，默认 all")
    parser.add_argument("--date", help="本地日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--limit", default=5, type=int, help="每类明细条数，1 到 50")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    parser.add_argument("--watch", type=int, metavar="SECONDS", help="持续查看，Ctrl+C 停止")
    args = parser.parse_args()
    obs = discover()
    if args.mode == "mcp":
        if len(sys.argv) != 2:
            parser.error("mcp 不接受额外参数")
        return serve(obs)
    if args.watch is not None and not 1 <= args.watch <= 3600:
        parser.error("监测间隔应在 1 到 3600 秒之间")
    if args.watch and args.date:
        parser.error("历史快照不需要持续监测")
    try:
        while True:
            data = obs.read(source=args.source, date=args.date, limit=args.limit)
            print(
                json.dumps(data, ensure_ascii=False) if args.json else format_report(data), flush=True
            )
            if not args.watch:
                return int(all(s["status"] == "unavailable" for s in data["sources"].values()))
            time.sleep(args.watch)
    except ValueError as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
