"""Small read-only MCP stdio adapter. No shell dispatch or caller-supplied flags."""
import json
import sys

import query

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LIMITS = {"budget": {"type": "integer", "minimum": 1}, "max_bytes": {"type": "integer", "minimum": 1}}
STRING = {"type": "string", "minLength": 1}
ADDRESSES = {"type": "array", "items": STRING, "minItems": 1}


def tool(name, description, required, **properties):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": {**properties, **LIMITS},
                            "required": [required], "additionalProperties": False}}


TOOLS = {
    obj["name"]: obj for obj in [
        tool("find", "Find ranked local record addresses.", "query", query=STRING,
             limit={"type": "integer", "minimum": 1}, offset={"type": "integer", "minimum": 0}),
        tool("get", "Read exact IDs, ID#section, ID@field or proof fragments.", "addresses", addresses=ADDRESSES),
        tool("outline", "List section keys of records or cited proofs.", "addresses",
             addresses=ADDRESSES, fields={"type": "boolean"}),
        tool("context", "Read a record with its assumptions, evidence and limits.", "id", id=STRING),
        tool("review", "Read proof and source limits or full reverse impact. Resume partial pages.", "id",
             id=STRING, reverse={"type": "boolean"}, details={"type": "boolean"},
             resume=STRING, limit={"type": "integer", "minimum": 1}),
        tool("trace", "Map supporting records and verification locations without prose.", "id", id=STRING,
             depth={"type": "integer", "minimum": 1}),
        tool("impact", "Review reverse dependencies and mentions.", "id", id=STRING,
             depth={"type": "integer", "minimum": 1})
    ]
}


def call(name, arguments):
    if not isinstance(name, str) or name not in TOOLS or not isinstance(arguments, dict):
        raise ValueError("invalid tool or arguments")
    schema = TOOLS[name]["inputSchema"]
    key = schema["required"][0]
    if (key not in arguments or arguments.keys() - schema["properties"].keys() or
            {"budget", "max_bytes"} <= arguments.keys()):
        raise ValueError("missing, unexpected or conflicting arguments")
    values = arguments[key] if key == "addresses" else [arguments[key]]
    if not isinstance(values, list) or not values or not all(isinstance(v, str) and v for v in values):
        raise ValueError("expected non-empty text")
    flags = []
    for option, n in arguments.items():
        if option != key:
            if option == "resume":
                if not isinstance(n, str) or not n:
                    raise ValueError("expected review cursor")
                flags.append("--resume=" + n)
                continue
            if option in ("fields", "reverse", "details"):
                if type(n) is not bool:
                    raise ValueError("expected boolean for " + option)
                if n:
                    flags.append("--" + option)
                continue
            if type(n) is not int or n < schema["properties"][option]["minimum"]:
                raise ValueError("invalid integer for " + option)
            flags.extend(["--" + option.replace("_", "-"), str(n)])
    if arguments.get("reverse") and arguments.get("details"):
        raise ValueError("choose reverse or details")
    return query.execute(name, [*flags, "--", *values])


def dispatch(message):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return error(None, -32600, "Invalid Request")
    if "id" not in message:
        return None
    ident, method, params = message["id"], message["method"], message.get("params", {})
    if not isinstance(params, dict):
        return error(ident, -32602, "Invalid params")
    if method == "initialize":
        version = params.get("protocolVersion")
        result = {"protocolVersion": version if version in VERSIONS else VERSIONS[0],
                  "serverInfo": {"name": "researchgraph", "version": "1"},
                  "capabilities": {"tools": {"listChanged": False}}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": list(TOOLS.values())}
    elif method == "tools/call":
        try:
            text = call(params.get("name"), params.get("arguments", {}))
            failed = False
        except (ValueError, OSError) as exc:
            text, failed = str(exc), True
        result = {"content": [{"type": "text", "text": text}], "isError": failed}
    else:
        return error(ident, -32601, "Method not found")
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def error(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def serve():
    for line in sys.stdin.buffer:
        try:
            response = dispatch(json.loads(line))
        except (ValueError, RecursionError):
            response = error(None, -32700, "Parse error")
        if response is not None:
            sys.stdout.buffer.write((json.dumps(response, separators=(",", ":")) + "\n").encode())
            sys.stdout.buffer.flush()
    return 0
