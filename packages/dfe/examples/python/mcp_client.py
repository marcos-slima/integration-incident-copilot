"""MCP Streamable HTTP: initialize e tools/call diagnose_incident."""

import json

import httpx
from _common import API_URL, headers, incident, key, show


def result(response: httpx.Response) -> dict:
    if response.is_error:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:400]}")
    if "text/event-stream" not in response.headers.get("content-type", ""):
        return response.json()
    for line in response.text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    raise RuntimeError("resposta MCP SSE sem evento data")


try:
    token = key("FISC_API_KEY")
    common = headers(token) | {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    with httpx.Client(base_url=f"{API_URL}/mcp/", timeout=180) as client:
        init = client.post(
            "",
            headers=common,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "fisc-example", "version": "1.0.0"},
                },
            },
        )
        initialized = result(init)
        session = init.headers.get("mcp-session-id")
        session_headers = common | ({"mcp-session-id": session} if session else {})
        client.post(
            "",
            headers=session_headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        )
        data = incident()
        call = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "diagnose_incident",
                "arguments": {
                    "description": data["description"],
                    "payload": data["payload"],
                    "locale": "pt-BR",
                },
            },
        }
        response = client.post("", headers=session_headers, json=call)
        show("MCP initialize", initialized)
        show("MCP diagnose_incident", result(response))
except (httpx.RequestError, ValueError, RuntimeError) as exc:
    raise SystemExit(f"Falha no MCP: {exc}")
