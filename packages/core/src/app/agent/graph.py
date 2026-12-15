"""Grafo LangGraph do SAP Integration Copilot.

Fluxo (DA-22 - multi-agente, supervisor + especialistas):
    supervisor -> connector -> retrieve -> [graph_enrich] -> {sap_diagnose | saas_diagnose | generic_diagnose} -> [graph_write] -> report

Busca web: realizada pelo tool do agente ReAct dentro de sap_diagnose/saas_diagnose
    quando web_search_enabled=True e o LLM decide chamar (nao e um node separado no grafo).

O supervisor (app/agent/supervisor.py) roda PRIMEIRO e decide
deterministicamente qual sub-agente especialista trata o diagnostico
(SAP ou multi-fornecedor/generico) - nunca os dois no mesmo incidente.
Ver docs/ARCHITECTURE.md para detalhamento por camada.
"""

import logging
import os
import threading
import time
from collections.abc import Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from typing import cast
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langfuse import get_client
from langgraph.types import Interrupt

from app.agent.domain_plugins import load_plugins, make_domain_tools_node, resolve_context
from app.agent.escalation import compute_escalation_signal
from app.agent.findings import build_findings
from app.agent.nodes import (
    _assemble_evidence,
    connector_node,
    generic_diagnosis_node,
    graph_enrich_node,
    graph_write_node,
    observe_span,
    ontology_enrich_node,
    report_node,
    retrieve_node,
    saas_diagnosis_node,
    sap_diagnosis_node,
)
from app.agent.state import CopilotState
from app.agent.supervisor import supervisor_node
from app.config import settings
from app.exceptions import DiagnosisOverloadedError, DiagnosisTimeoutError
from app.i18n.content import content_text
from app.models import (
    DEFAULT_DIAGNOSIS_LOCALE,
    DiagnosisResponse,
    Evidence,
    Finding,
    HumanReviewState,
    IncidentRequest,
)

_logger = logging.getLogger(__name__)
from app.llm.budget import close_task_budget, open_task_budget
from app.services.incident_recorder import record_incident

if settings.langfuse_configured:
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_host)
    os.environ.setdefault("LANGFUSE_BASE_URL", settings.langfuse_host)
else:
    # ver app/agent/nodes.py: sem as duas chaves, desligar o tracing
    # explicitamente evita o warning por span da SDK
    os.environ["LANGFUSE_TRACING_ENABLED"] = "false"

from langgraph.graph import END, StateGraph


def _route_to_specialist(state: CopilotState) -> str:
    """Roteamento condicional (DA-22): le `agent_domain`, ja decidido
    pelo supervisor_node no inicio do grafo, e direciona para o node
    especialista correspondente. "generic" (nenhum dominio identificado)
    cai no especialista multi-fornecedor - ver
    app/agent/supervisor.py::classify_domain para a logica completa."""
    domain = state.get("agent_domain")
    if domain == "sap":
        return "sap_diagnose"
    if domain == "generic":
        return "generic_diagnose"
    return "saas_diagnose"


def build_graph(checkpointer=None):
    """O grafo tem duas formas: linear (default) ou com enriquecimento
    de GraphRAG intercalado, dependendo de `settings.graph_rag_enabled`
    - decidido uma vez na construcao, nao a cada execucao. Com
    GraphRAG desligado (default), o grafo e IDENTICO ao de antes desta
    fase - zero custo/comportamento novo (alem do roteamento multi-
    agente DA-22, que roda sempre, com ou sem GraphRAG). Ver
    app/rag/graph_store.py para como ativar o GraphRAG de verdade.

    checkpointer: opcional. Quando fornecido (PostgresSaver), o grafo
    pode ser interrompido e retomado a partir do último nó concluído
    (DA-69). Requer thread_id no config ao invocar o grafo."""
    graph = StateGraph(CopilotState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("connector", connector_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("sap_diagnose", sap_diagnosis_node)
    graph.add_node("saas_diagnose", saas_diagnosis_node)
    graph.add_node("generic_diagnose", generic_diagnosis_node)
    graph.add_node("report", report_node)

    pre_report = "ontology_enrich" if settings.ontology_enrichment_enabled else "report"

    graph.set_entry_point("supervisor")
    graph.add_edge("supervisor", "connector")
    # DA-94: ferramentas deterministicas do produto de dominio rodam ANTES do
    # retrieval (resiliencia A7); sem plugin o grafo e' o do core.
    plugins = load_plugins(settings.domain_plugins)
    if plugins:
        graph.add_node("domain_tools", make_domain_tools_node(plugins))
        graph.add_edge("connector", "domain_tools")
        graph.add_edge("domain_tools", "retrieve")
    else:
        graph.add_edge("connector", "retrieve")

    if settings.graph_rag_enabled:
        graph.add_node("graph_enrich", graph_enrich_node)
        graph.add_node("graph_write", graph_write_node)
        graph.add_edge("retrieve", "graph_enrich")
        graph.add_conditional_edges(
            "graph_enrich",
            _route_to_specialist,
            {
                "sap_diagnose": "sap_diagnose",
                "saas_diagnose": "saas_diagnose",
                "generic_diagnose": "generic_diagnose",
            },
        )
        graph.add_edge("sap_diagnose", "graph_write")
        graph.add_edge("saas_diagnose", "graph_write")
        graph.add_edge("generic_diagnose", "graph_write")
        graph.add_edge("graph_write", pre_report)
    else:
        graph.add_conditional_edges(
            "retrieve",
            _route_to_specialist,
            {
                "sap_diagnose": "sap_diagnose",
                "saas_diagnose": "saas_diagnose",
                "generic_diagnose": "generic_diagnose",
            },
        )
        graph.add_edge("sap_diagnose", pre_report)
        graph.add_edge("saas_diagnose", pre_report)
        graph.add_edge("generic_diagnose", pre_report)

    # DA-64 (gap A4): o enriquecimento roda ENTRE o diagnostico (de onde le
    # rule_engine_category) e o report - antes ficava depois do report, em
    # paralelo ao END, e nunca chegava ao estado consumido pelo relatorio.
    if settings.ontology_enrichment_enabled:
        graph.add_node("ontology_enrich", ontology_enrich_node)
        graph.add_edge("ontology_enrich", "report")

    graph.add_edge("report", END)

    return graph.compile(checkpointer=checkpointer)


_compiled_graph = None
_checkpointer = None


def get_graph():
    global _compiled_graph, _checkpointer
    if _compiled_graph is None:
        # DA-69: criar checkpointer se checkpointing_enabled
        if settings.checkpointing_enabled:
            if not settings.database_url:
                raise RuntimeError("CHECKPOINTING_ENABLED=true exige DATABASE_URL configurada")
            # DA-69: import tardio (so quem liga a flag precisa de psycopg).
            # build_postgres_checkpointer normaliza a URL SQLAlchemy para
            # libpq, abre uma conexao de vida longa (from_conn_string e
            # context manager) e usa o RedactingSerializer - o checkpoint
            # nunca grava PII em claro.
            from app.agent.checkpointing import build_postgres_checkpointer

            _checkpointer = build_postgres_checkpointer(settings.database_url)
        _compiled_graph = build_graph(checkpointer=_checkpointer)
    return _compiled_graph


# Avaliacao externa (curto prazo, item 4): pool dedicado e pequeno (nao
# o threadpool default do FastAPI/Starlette, que ja roda o endpoint
# /diagnose sincrono em si) - so serve pra rodar get_graph().invoke()
# COM um watchdog (.result(timeout=...)) por cima, ja que o codigo
# sincrono do LangGraph nao tem nenhum ponto de cancelamento cooperativo
# (nao e async/await) para usar asyncio.wait_for diretamente. Criado uma
# vez, reaproveitado entre chamadas - abrir uma thread nova por request
# seria desperdicio.
_graph_invoke_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="diagnosis-invoke")

# DA-59: admission control para evitar escalar threads por timeout
# acumulado. Quatro chamadas presas no timeout (max_workers=4) deixariam
# todas as chamadas novas na fila do executor. O semaforo limita a
# quantidade de chamadas ativas simulando um admission control; quem
# espera no semaforo ja e rejectado com 429/503 para o caller.
_graph_invoke_semaphore = threading.Semaphore(4)


def _invoke_graph_with_timeout(
    initial_state: CopilotState,
    timeout_seconds: float | None = None,
    thread_id: RunnableConfig | None = None,
) -> CopilotState:
    """Roda get_graph().invoke(initial_state) com um teto de tempo
    (settings.diagnosis_timeout_seconds) para o pipeline INTEIRO -
    retrieval + GraphRAG + 1-2 chamadas LLM do ReAct + relatorio.

    IMPORTANTE: isso e um watchdog, nao um cancelamento real - ao
    estourar o timeout, a thread que roda o grafo CONTINUA executando
    em segundo plano (o LangGraph/LangChain nao expoe um ponto de
    cancelamento cooperativo no meio de uma chamada LLM sincrona); o
    que este timeout garante e que o CALLER (a requisicao HTTP) nunca
    fica esperando mais que o teto configurado, mesmo que a etapa
    interna trave. Mesma limitacao pratica que qualquer watchdog sobre
    codigo sincrono sem pontos de cancelamento - documentada aqui em
    vez de fingida como cancelamento de verdade."""

    if not _graph_invoke_semaphore.acquire(blocking=False):
        raise DiagnosisOverloadedError(
            "Service unavailable: too many concurrent diagnoses. "
            "Tente novamente em alguns segundos."
        )
    try:
        # DA-69: passar thread_id no config se checkpointing_enabled
        graph = get_graph()

        def invoke() -> CopilotState:
            # Resolve invoke's default (v1) overload before submitting to the pool.
            # StateGraph(CopilotState) returns state values plus interrupt metadata.
            if thread_id is None:
                return cast(CopilotState, graph.invoke(initial_state))
            return cast(CopilotState, graph.invoke(initial_state, thread_id))

        future: Future[CopilotState] = _graph_invoke_pool.submit(invoke)
    except BaseException:
        _graph_invoke_semaphore.release()
        raise
    # A vaga so volta quando a THREAD termina, nao quando o caller desiste.
    # Liberar no `finally` (versao anterior) devolvia a vaga com o grafo
    # ainda rodando apos o timeout: o semaforo deixava de limitar a
    # concorrencia real e as chamadas novas ficavam na fila do executor.
    future.add_done_callback(lambda _f: _graph_invoke_semaphore.release())
    # M-27: o chamador pode pedir um teto MENOR (ToolPolicy do MCP), nunca maior.
    limit = settings.diagnosis_timeout_seconds
    if timeout_seconds is not None:
        limit = min(limit, timeout_seconds)
    try:
        return future.result(timeout=limit)
    except FutureTimeoutError as exc:
        raise DiagnosisTimeoutError(
            f"Diagnostico excedeu o timeout de {limit}s - o pipeline de "
            "retrieval/GraphRAG/LLM nao terminou a tempo."
        ) from exc


@observe_span(name="sap_copilot_diagnosis")
def run_diagnosis(
    request: IncidentRequest,
    debug: bool = False,
    llm_model: str | None = None,
    timeout_seconds: float | None = None,
) -> DiagnosisResponse:
    """Executa o grafo completo para um incidente.

    llm_model: override opcional do modelo (ex: usado pelo
    promptfoo_provider.py para comparacao de modelos) - passado via
    parametro/state, nao mais via mutacao de global de modulo.
    """
    # DA-28: id gerado aqui (nao mais dentro de graph_write_node) para
    # poder ser devolvido em DiagnosisResponse.incident_id - sem isso,
    # nao havia como referenciar um incidente especifico depois pra
    # chamar verify_incident() (POST /incidents/{id}/verify).
    incident_id = str(uuid4())
    # DA-94: o plugin de dominio valida o contexto antes do grafo; contexto
    # recusado e' erro de entrada (DomainContextError -> 422 em /diagnose).
    domain_plugin, domain_context = resolve_context(
        load_plugins(settings.domain_plugins), request.domain_context
    )
    initial_state: CopilotState = {
        "description": request.description,
        "logs": request.logs,
        "payload": request.payload,
        "interface_type": request.interface_type,
        "identifier": request.identifier,
        # DA-79 (gap A5): o tenant informado precisa atravessar o grafo -
        # sem esta chave no estado inicial, o valor era descartado pelo
        # StateGraph e o incidente era persistido com tenant_id=NULL.
        "tenant_id": request.tenant_id,
        # DA-94: sem plugin configurado o contexto de dominio e' descartado
        # aqui, entao nenhum no a jusante muda de comportamento.
        "domain_plugin": domain_plugin,
        "domain_context": domain_context,
        # DA-50: propaga connector_source_system (system_key) do request para
        # o state - antes esse campo existia em IncidentRequest mas nunca
        # chegava ao pipeline, entao incidents.connector_source_system era
        # sempre o rotulo generico do conector ("OData", "SAP CAP"), nunca a
        # chave do catalogo. Ver app/services/incident_recorder.py.
        "connector_source_system": request.connector_source_system,
        # DA-43/GOV-01: classificacao declarada pelo cliente; so ELEVA a
        # heuristica (app/llm/gateway.py::classify_sensitivity).
        "sensitivity_level": request.sensitivity_level,
        "pii_detected": request.pii_detected,
        # DA-74: idioma do conteudo; ausente = pt-BR (prompt medido).
        "locale": request.locale or DEFAULT_DIAGNOSIS_LOCALE,
        "llm_model": llm_model or settings.llm_model,
        "debug": debug,
        "incident_id": incident_id,
        # DA-75: so usa interrupt() quando o grafo foi compilado com
        # checkpointer (settings.checkpointing_enabled). Sem isso, o node
        # devolve hitl_request no estado e o diagnostico fica pendente.
        "hitl_interrupt_enabled": settings.checkpointing_enabled,
    }
    started_at = time.monotonic()
    # DA-69: thread_id para checkpointing (usa incident_id para unicidade)
    thread_id: RunnableConfig | None = (
        {"configurable": {"thread_id": incident_id}} if settings.checkpointing_enabled else None
    )
    # DA-69 (correcao): thread_id por NOME. Antes era posicional e, com
    # timeout_seconds=None, caia no parametro timeout_seconds - o
    # checkpointer nunca recebia o thread_id e min(limit, dict) quebrava.
    # DA-67: orcamento do diagnostico, fechado mesmo em erro/timeout.
    # DA-72: DIAGNOSIS_BUDGET_USD editavel na Admin UI (override de runtime)
    from app.llm.registry_routing import effective_settings

    open_task_budget(incident_id, effective_settings(settings).diagnosis_budget_usd)
    spent = None
    try:
        final_state = _invoke_graph_with_timeout(
            initial_state, timeout_seconds=timeout_seconds, thread_id=thread_id
        )
    finally:
        spent = close_task_budget(incident_id)
        if spent is not None:
            _logger.info("[budget] %s", spent.as_log_fields())
    latency_ms = int((time.monotonic() - started_at) * 1000)

    # DA-75: quando o node de diagnostico chama interrupt(), o invoke
    # devolve os valores do checkpoint + __interrupt__ e o node NAO
    # retorna - portanto nao ha `diagnosis` nem `report_markdown` no
    # state. Monta a resposta pendente a partir do payload do interrupt
    # (nenhuma chamada ao LLM aconteceu).
    # __interrupt__ is LangGraph output metadata, not a state channel.
    interrupts = cast(Sequence[Interrupt], dict(final_state).get("__interrupt__") or ())
    if interrupts:
        payload = getattr(interrupts[0], "value", None) or {}
        locale = final_state.get("locale") or DEFAULT_DIAGNOSIS_LOCALE
        pending_diagnosis = {
            "probable_root_cause": payload.get("probable_root_cause")
            or content_text(
                locale,
                "diagnosis.hitlPendingCause",
                source=payload.get("matched_source")
                or content_text(locale, "report.noMatchedSource"),
            ),
            "model_confidence": 0.0,
            "diagnosis_confidence": 0.0,
            "next_steps": [content_text(locale, "diagnosis.hitlPendingStep")],
            "matched_source": payload.get("matched_source"),
            "evidence_strength": payload.get("evidence_strength", 0.0),
            "prompt_digest": None,
            "prompt_version": None,
            "llm_model": final_state.get("llm_model"),
        }
        final_state["diagnosis"] = pending_diagnosis
        final_state["report_markdown"] = content_text(locale, "report.hitlPending")
    diagnosis = final_state.get("diagnosis", {})
    review_pending = bool(interrupts) or (
        bool(final_state.get("hitl_request")) and not bool(final_state.get("hitl_response"))
    )
    review_state = None
    if review_pending:
        review_state = HumanReviewState(
            status="pending",
            incident_id=incident_id if settings.checkpointing_enabled else None,
            can_resume=bool(settings.checkpointing_enabled and incident_id),
            actions=["approve", "edit", "reject"]
            if settings.checkpointing_enabled and incident_id
            else [],
        )
    elif final_state.get("hitl_reviewed"):
        review_state = HumanReviewState(
            status="reviewed",
            incident_id=incident_id if settings.checkpointing_enabled else None,
            can_resume=False,
            reviewed_by=(final_state.get("hitl_response") or {}).get("reviewed_by"),
            reviewed_at=(final_state.get("hitl_response") or {}).get("reviewed_at"),
        )

    # Avaliacao externa (medio prazo, item 5): captura o trace_id do
    # Langfuse ENQUANTO ainda estamos dentro do span de
    # "sap_copilot_diagnosis" (este @observe, ver decorator acima) -
    # get_current_trace_id() resolve pelo contexto da execucao atual,
    # entao so funciona chamado daqui de dentro, nao depois. None se o
    # Langfuse nao estiver configurado/ativo (tracing desabilitado) -
    # graceful, mesmo padrao de qualquer outra integracao opcional
    # deste projeto.
    # Guard: get_client() CRIA um client mesmo com tracing desabilitado, e
    # o SDK v4 loga "initialized without public_key" + "No active span"
    # nesse caminho. So chamamos quando ha chave configurada.
    trace_id = get_client().get_current_trace_id() if settings.langfuse_configured else None

    # M-26: sinal DA-44 calculado sobre o estado final (deterministico, sem
    # LLM). Vai para a resposta e para o log de auditoria.
    escalation = compute_escalation_signal(final_state).as_log_fields()
    _logger.info("[escalation] incident_id=%s %s", incident_id, escalation)

    # DA-93: fatos de ferramentas + causa proposta como hipotese (nunca fato).
    findings, cause_status = build_findings(diagnosis, final_state.get("domain_findings"))

    response = DiagnosisResponse(
        findings=[Finding.model_validate(finding) for finding in findings],
        cause_status=cause_status,
        probable_root_cause=diagnosis.get("probable_root_cause", "N/A"),
        model_confidence=float(diagnosis.get("model_confidence", diagnosis.get("confidence", 0.0))),
        diagnosis_confidence=float(diagnosis.get("diagnosis_confidence", 0.0)),
        next_steps=diagnosis.get("next_steps", []),
        report_markdown=final_state.get("report_markdown", ""),
        matched_source=diagnosis.get("matched_source"),
        evidence_strength=diagnosis.get("evidence_strength"),
        llm_provider_used=diagnosis.get("llm_provider_used"),
        agent_domain=final_state.get("agent_domain"),
        # DA-53: proveniencia do prompt. Sai do `diagnosis` (e nao do
        # `final_state`) porque quem grava e' `_run_diagnosis_agent`, e so'
        # depois de passar pelo rule engine. O return antecipado do rule
        # engine nao escreve estas chaves -> None, que e' a resposta correta
        # ("nenhum prompt produziu isto") em vez de um default inventado.
        prompt_version=diagnosis.get("prompt_version"),
        prompt_digest=diagnosis.get("prompt_digest"),
        # O modelo e' lido do state e nao do `diagnosis`: `llm_model` e'
        # definido no state inicial e nao muda durante o grafo, e fica
        # gravado mesmo quando o rule engine encerra.
        # DA-72: o modelo efetivo (registro) quando houve LLM; senao o do state.
        llm_model=diagnosis.get("llm_model") or final_state.get("llm_model"),
        # DA-25: mesma montagem deterministica usada no report_markdown
        # (ver report_node) - chamada de novo aqui sobre final_state
        # (nao guardada no state) porque e uma funcao pura e barata, e
        # evita adicionar mais uma chave ao CopilotState so pra passar
        # o mesmo dado adiante.
        evidence=[Evidence.model_validate(item) for item in _assemble_evidence(final_state)],
        # DA-28: so tem sentido consultar/verificar depois se o
        # GraphRAG estiver ligado E o incidente tiver sido de fato
        # gravado (graph_write_node e no-op sem interface/identifier -
        # ver upsert_incident_graph) - devolver o id de qualquer jeito
        # seria enganoso (sugeriria que da pra verificar algo que nunca
        # foi persistido).
        incident_id=(
            incident_id
            if (
                settings.checkpointing_enabled
                or (settings.graph_rag_enabled and request.interface_type and request.identifier)
            )
            else None
        ),
        trace_id=trace_id,
        escalation=escalation,
        locale=final_state.get("locale") or DEFAULT_DIAGNOSIS_LOCALE,
        # DA-83: report_node grava a explicacao XAI no state; sem isso o
        # campo existia no modelo mas nunca era preenchido na resposta.
        explanation=final_state.get("explanation"),
        human_review=review_state,
        # DA-76: aviso obrigatorio em todo diagnostico, no idioma do
        # conteudo (pt-BR/en). Antes vivia em VerifyIncidentRequest, onde
        # nunca era lido.
        ai_warning=content_text(
            final_state.get("locale") or DEFAULT_DIAGNOSIS_LOCALE, "ai_warning"
        ),
    )
    # M-14: metricas de negocio (antes nunca incrementadas).
    from app.llm.gateway import classify_sensitivity
    from app.metrics import observe_diagnosis
    from app.redaction import redact_pii_text

    observe_diagnosis(
        agent_domain=response.agent_domain,
        llm_provider=response.llm_provider_used,
        evidence_strength=response.evidence_strength,
        latency_seconds=latency_ms / 1000,
        sensitivity_level=classify_sensitivity(dict(final_state)),
        pii_detected=redact_pii_text(request.description) != (request.description or ""),
    )
    # B-01: persistencia analitica no PostgreSQL (best-effort, no-op sem
    # DATABASE_URL) - ver app/services/incident_recorder.py.
    record_incident(
        incident_id=incident_id,
        request=request,
        response=response,
        final_state=final_state,
        latency_ms=latency_ms,
        budget=spent,
    )
    return response


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("description", nargs="*", default=[])
    parser.add_argument(
        "--interface",
        choices=[
            "odata",
            "rfc",
            "servicenow",
            "salesforce",
            "workday",
            "ariba",
            "successfactors",
            "po",
            "cap",
            "apim",
        ],
        default=None,
    )
    parser.add_argument("--id", dest="identifier", default=None)
    parser.add_argument("--model", dest="llm_model", default=None, help="Override do modelo LLM")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    description = (
        " ".join(args.description) or "iFlow falhando com HTTP 401 ao chamar endpoint externo"
    )
    request = IncidentRequest(
        description=description,
        interface_type=args.interface,
        identifier=args.identifier,
    )
    result = run_diagnosis(request, debug=args.debug, llm_model=args.llm_model)
    print(result.report_markdown)

    if settings.langfuse_configured:
        get_client().flush()
