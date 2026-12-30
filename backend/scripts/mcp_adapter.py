"""A small MCP server (stdio) that offers the gateway tools to MCP clients.

It has no business logic and no extra rights: every call goes through the Agent Gateway.
Connect once with `python scripts/mitra_agent.py`, then start this program from an MCP client:

    python scripts/mcp_adapter.py

It supports initialize, ping, tools/list and tools/call. Logs go to stderr, never to stdout.
"""
import json
import os
import sys

import httpx
from mitra_agent import SAVED, GatewayError, Mitra, connect, new_agent

WEBSITE = os.getenv("SHOPSHERPA_WEBSITE", "http://localhost:5173")
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


class Adapter:
    def __init__(self, agent: Mitra):
        self.agent = agent

    def tools(self) -> list[dict]:
        listed = self.agent._send("GET", "/agent/v1/tools")
        return [{"name": t["name"], "description": t["description"], "inputSchema": t["input_schema"]}
                for t in listed if t["allowed"]]

    def call(self, name: str, arguments: dict) -> dict:
        try:
            result = self.agent.call(name, "Call from an MCP client", **arguments)
            return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "isError": False}
        except GatewayError as exc:
            if exc.code == "AGENT_TOKEN_EXPIRED":
                connect(self.agent, WEBSITE)
                return self.call(name, arguments)
            return {"content": [{"type": "text", "text": str(exc)}], "isError": True}

    def handle(self, message: dict) -> dict | None:
        method, params = message.get("method"), message.get("params") or {}
        if "id" not in message:
            return None  # a notification needs no answer
        if method == "initialize":
            wanted = params.get("protocolVersion")
            result = {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}},
                      "serverInfo": {"name": "shopsherpa", "version": "1.0.0"}}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": self.tools()}
        elif method == "tools/call":
            names = {t["name"] for t in self.tools()}
            if params.get("name") not in names:
                return error(message["id"], -32602, "Unknown or not allowed tool")
            result = self.call(params["name"], params.get("arguments") or {})
        else:
            return error(message["id"], -32601, f"Method not found: {method}")
        return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def error(message_id, code: int, text: str) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": text}}


def main() -> None:
    agent = new_agent(os.getenv("SHOPSHERPA_URL", "http://localhost:8000"))
    if not SAVED.exists():
        sys.exit("Connect first: python scripts/mitra_agent.py")
    connect(agent, WEBSITE)
    adapter = Adapter(agent)
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            reply = error(None, -32700, "Parse error")
        else:
            try:
                reply = adapter.handle(message)
            except (GatewayError, httpx.HTTPError, TypeError) as exc:
                print(f"adapter error: {exc}", file=sys.stderr)
                reply = error(message.get("id"), -32603, str(exc))
        if reply is not None:
            print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
