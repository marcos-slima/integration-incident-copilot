"""Consultas de saúde e descoberta: /health, /ready e /domain-plugins."""

import os

import httpx
from _common import API_URL, headers, show

try:
    auth = os.getenv("FISC_API_KEY", "").strip() or None
    with httpx.Client(timeout=30) as client:
        for path in ("/health", "/ready", "/domain-plugins"):
            response = client.get(f"{API_URL}{path}", headers=headers(auth))
            if path == "/ready" and response.status_code == 503:
                show(path, {"status_code": response.status_code, "body": response.json()})
                continue
            if path == "/domain-plugins" and response.status_code == 401:
                show(
                    path,
                    {
                        "status_code": 401,
                        "body": "Configure FISC_API_KEY para consultar o catálogo",
                    },
                )
                continue
            if response.is_error:
                raise RuntimeError(f"{path}: HTTP {response.status_code}: {response.text[:300]}")
            show(path, response.json())
except (httpx.RequestError, ValueError, RuntimeError) as exc:
    raise SystemExit(f"Falha na descoberta: {exc}")
