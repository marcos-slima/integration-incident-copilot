"""A2A JSON-RPC: message/send e tasks/get."""

import httpx
from _common import API_URL, incident, key, show

data = incident()
message = {
    "role": "user",
    "parts": [
        {"kind": "text", "text": data["description"]},
        {"kind": "data", "data": {"payload": data["payload"], "locale": "pt-BR"}},
    ],
}
send = {"jsonrpc": "2.0", "id": 1, "method": "message/send", "params": {"message": message}}
try:
    auth = {"X-A2A-Api-Key": key("FISC_A2A_API_KEY"), "Content-Type": "application/json"}
    response = httpx.post(f"{API_URL}/a2a", headers=auth, json=send, timeout=180)
    if response.is_error:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:400]}")
    result = response.json()
    show("A2A message/send", result)
    task_id = result.get("result", {}).get("id")
    if task_id:
        check = httpx.post(
            f"{API_URL}/a2a",
            headers=auth,
            json={"jsonrpc": "2.0", "id": 2, "method": "tasks/get", "params": {"id": task_id}},
            timeout=30,
        )
        if check.is_error:
            raise RuntimeError(f"HTTP {check.status_code}: {check.text[:400]}")
        show("A2A tasks/get", check.json())
except (httpx.RequestError, ValueError, RuntimeError) as exc:
    raise SystemExit(f"Falha no A2A: {exc}")
