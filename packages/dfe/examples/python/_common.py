"""Helpers externos: somente contratos HTTP públicos do FISC."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

EXAMPLES = Path(__file__).resolve().parents[1]
FIXTURES = EXAMPLES / "fixtures"
API_URL = os.getenv("FISC_API_URL", "http://127.0.0.1:8003").rstrip("/")
CONTRACT = os.getenv("FISC_CONTRACT_VERSION", "1.0")


def key(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Configure {name}; nenhum segredo está no código.")
    return value


def headers(auth: str | None = None) -> dict[str, str]:
    result = {"Accept": "application/json", "X-Core-Contract-Version": CONTRACT}
    if auth:
        result["X-API-Key"] = auth
    return result


def incident() -> dict[str, Any]:
    value = json.loads((FIXTURES / "incidente.json").read_text(encoding="utf-8"))
    value["payload"] = (FIXTURES / value.pop("payload_file")).read_text(encoding="utf-8")
    return value


def fail_response(response: httpx.Response) -> None:
    if response.is_error:
        raise RuntimeError(
            f"HTTP {response.status_code}: {response.text[:500].replace(chr(10), ' ')}"
        )


def show(label: str, value: Any) -> None:
    print(f"\n== {label} ==")
    print(json.dumps(value, ensure_ascii=False, indent=2))
