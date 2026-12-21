"""One fixed read-only tool over stdio. No client-supplied paths or provider names."""

import json
import sys


def tool_spec(obs, name="jizai_model_snapshot", description=None, *, history=True, picker=True):
    tool = {
        "name": name,
        "description": description
        or "按本地日期查询模型记录、用量和故障。服务端声明与实际后端身份分开。仅返回诊断元数据。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "format": "date",
                    "description": "本地日期 YYYY-MM-DD，默认今天",
                },
                "source": {"type": "string", "enum": ["all", *obs.sources]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
    }

    props = tool["inputSchema"]["properties"]
    if not history:
        props.clear()
    elif not picker:
        del props["source"]
    return tool


def rpc(obs, req, spec=None):
    if spec is None:
        spec = tool_spec(obs)
    if not isinstance(req, dict):
        req = {}
    method = req.get("method")
    reply = {"jsonrpc": "2.0", "id": req.get("id")}
    if req.get("jsonrpc") != "2.0" or not isinstance(method, str):
        return dict(reply, error={"code": -32600, "message": "Invalid request"})
    if "id" not in req:
        return None
    params = req.get("params", {})
    if not isinstance(params, dict):
        return dict(reply, error={"code": -32602, "message": "Invalid params"})
    if method == "initialize":
        version = params.get("protocolVersion")
        if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
            version = "2025-11-25"
        result = dict(
            protocolVersion=version,
            capabilities={"tools": {}},
            serverInfo={"name": spec["name"], "version": "0.1.0"},
        )
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [spec]}
    elif method == "tools/call" and params.get("name") == spec["name"]:
        args = params.get("arguments", {})
        if (
            not isinstance(args, dict)
            or args.keys() - spec["inputSchema"]["properties"].keys()
            or ("date" in args and not isinstance(args["date"], str))
        ):
            return dict(reply, error={"code": -32602, "message": "Invalid arguments"})
        try:
            report = obs.read(**args)
        except ValueError:
            return dict(reply, error={"code": -32602, "message": "Invalid date, source or limit"})
        result = {"content": [{"type": "text", "text": json.dumps(report, ensure_ascii=False)}]}
    else:
        return dict(reply, error={"code": -32601, "message": "Unknown method or tool"})
    return dict(reply, result=result)


def serve(obs, spec=None):
    stream = sys.stdin.buffer
    while line := stream.readline(65537):
        if len(line) > 65536:
            while line and not line.endswith(b"\n"):
                line = stream.readline(65537)
            line = b""
        try:
            reply = rpc(obs, json.loads(line), spec)
        except (ValueError, RecursionError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            print(json.dumps(reply, ensure_ascii=True), flush=True)
