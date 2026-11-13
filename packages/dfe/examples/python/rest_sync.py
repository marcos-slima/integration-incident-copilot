"""REST síncrono: POST /diagnose."""

import httpx
from _common import API_URL, fail_response, headers, incident, key, show

try:
    response = httpx.post(
        f"{API_URL}/diagnose", json=incident(), headers=headers(key("FISC_API_KEY")), timeout=180
    )
    fail_response(response)
    show("diagnóstico síncrono", response.json())
except (httpx.RequestError, ValueError, RuntimeError) as exc:
    raise SystemExit(f"Falha no REST síncrono: {exc}")
