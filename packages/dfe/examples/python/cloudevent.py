"""CloudEvents 1.0 estruturado: POST /events/incident."""

import uuid

import httpx
from _common import API_URL, headers, incident, key, show

data = incident()
data.pop("domain_context", None)  # não faz parte de IncidentEventData público
event = {
    "specversion": "1.0",
    "type": "com.sap.integration.incident.detected.v1",
    "source": "/fisc/examples",
    "id": f"example-{uuid.uuid4()}",
    "datacontenttype": "application/json",
    "data": data,
}
try:
    token = key("FISC_EVENT_MESH_API_KEY")
    response = httpx.post(
        f"{API_URL}/events/incident",
        headers=headers()
        | {"X-Event-Mesh-Api-Key": token, "Content-Type": "application/cloudevents+json"},
        json=event,
        timeout=30,
    )
    if response.is_error:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:400]}")
    show("CloudEvent aceito", response.json())
except (httpx.RequestError, ValueError, RuntimeError) as exc:
    raise SystemExit(f"Falha no CloudEvents: {exc}")
