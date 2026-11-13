"""REST assíncrono: POST /diagnose/async e polling do job."""

import os
import time

import httpx
from _common import API_URL, fail_response, headers, incident, key, show

interval = float(os.getenv("FISC_POLL_INTERVAL_SECONDS", "1"))
deadline = time.monotonic() + float(os.getenv("FISC_POLL_TIMEOUT_SECONDS", "30"))
try:
    auth = key("FISC_API_KEY")
    response = httpx.post(
        f"{API_URL}/diagnose/async", json=incident(), headers=headers(auth), timeout=30
    )
    fail_response(response)
    job = response.json()
    show("job criado", job)
    while time.monotonic() < deadline:
        current = httpx.get(
            f"{API_URL}/diagnose/async/{job['job_id']}", headers=headers(auth), timeout=30
        )
        fail_response(current)
        status = current.json()
        if status.get("status") in {"finished", "failed", "stopped"}:
            show("resultado do job", status)
            break
        time.sleep(interval)
    else:
        raise RuntimeError("timeout aguardando o job; Redis/worker podem não estar ativos")
except (httpx.RequestError, ValueError, RuntimeError, KeyError) as exc:
    raise SystemExit(f"Falha no REST assíncrono: {exc}")
