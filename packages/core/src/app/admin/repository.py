"""DA-46/48 — acesso ao registro de modelos, credenciais e metering.

Duas camadas com responsabilidades distintas:

  AdminRepository (async, por request — get_db_session)
      CRUD usado pelas rotas /admin/* (modelo/catalogo + credencial +
      summary de uso). Instanciado por request, igual IncidentRepository.

  record_usage (sync, best-effort, por status no runtime)
      Escrito pelo metering (app/admin/metering.py) dentro do gateway
      (app/llm/gateway.py::invoke_via_gateway, que e sincrono). Mesmo
      padrao de app/services/incident_recorder.py: sem DATABASE_URL ou
      com erro de banco, registra e NUNCA quebra o diagnostico.

  resolve_runtime_model (sync, best-effort) — ver app/admin/runtime.py:
      usado pelo factory (get_chat_model) quando LLM_REGISTRY_DB=true.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin import crypto
from app.admin.models import (
    IntegrationSystem,
    LlmCallLatency,
    LlmCredential,
    LlmModel,
    LlmRuntimeConfig,
    LlmUsage,
    WebSearchSource,
    percent_consumed,
)
from app.config import settings
from app.db import get_sync_session_factory
from app.llm.origins import canonical_origin

logger = logging.getLogger(__name__)

# DA-72: colunas de llm_models que o Policy Engine usa para decidir.
MODEL_ROUTING_KEYS: tuple[str, ...] = (
    "transport",
    "context_window_tokens",
    "supports_tools",
    "supports_response_format",
    "supports_seed",
    "domains",
    "tier",
    "priority",
)


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Async: rotas /admin (per request)
# ---------------------------------------------------------------------------


class AdminRepository:
    """CRUD do registro de modelos + credenciais + metering (async)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- modelos -----------------------------------------------------------

    async def list_models(self, include_disabled: bool = True) -> list[LlmModel]:
        stmt = select(LlmModel).order_by(LlmModel.provider_origin, LlmModel.model_id)
        result = await self._session.execute(stmt)
        models = list(result.scalars())
        if include_disabled:
            return models
        return [m for m in models if m.enabled]

    async def get_model(self, model_id: uuid.UUID | str) -> LlmModel | None:
        if isinstance(model_id, str):
            try:
                model_id = uuid.UUID(model_id)
            except ValueError:
                return None
        result = await self._session.execute(select(LlmModel).where(LlmModel.id == model_id))
        return result.scalar_one_or_none()

    async def create_model(
        self,
        *,
        provider_origin: str,
        model_id: str,
        base_url: str | None = None,
        price_in_per_1m: float | None = None,
        price_out_per_1m: float | None = None,
        monthly_limit_tokens: int | None = None,
        enabled: bool = True,
        is_default: bool = False,
        notes: str | None = None,
        **routing: Any,
    ) -> LlmModel:
        row = LlmModel(
            provider_origin=canonical_origin(provider_origin) or provider_origin.strip(),
            model_id=model_id.strip(),
            base_url=(base_url or "").strip() or None,
            price_in_per_1m=price_in_per_1m,
            price_out_per_1m=price_out_per_1m,
            monthly_limit_tokens=monthly_limit_tokens,
            enabled=enabled,
            is_default=is_default,
            notes=notes or None,
            # DA-72: parametros de roteamento (so as chaves conhecidas)
            **{k: v for k, v in routing.items() if k in MODEL_ROUTING_KEYS and v is not None},
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def update_model(
        self, model_id: uuid.UUID | str, fields: dict[str, Any]
    ) -> LlmModel | None:
        model = await self.get_model(model_id)
        if model is None:
            return None
        allow = {
            "base_url",
            "price_in_per_1m",
            "price_out_per_1m",
            "monthly_limit_tokens",
            "enabled",
            "is_default",
            "notes",
            *MODEL_ROUTING_KEYS,
        }
        for key, value in fields.items():
            if key not in allow:
                continue
            if key == "priority" and value is None:
                continue  # NOT NULL: null no PATCH nao apaga a prioridade
            if key == "base_url":
                value = (value or "").strip() or None
            setattr(model, key, value)
        model.updated_at = _now()
        await self._session.flush()
        return model

    async def delete_model(self, model_id: uuid.UUID | str) -> bool:
        model = await self.get_model(model_id)
        if model is None:
            return False
        await self._session.delete(model)
        await self._session.flush()
        return True

    # -- credenciais (DA-47) ------------------------------------------------

    async def set_credential(
        self, provider_origin: str, plaintext_key: str, *, tenant_id: str | None = None
    ) -> LlmCredential:
        """Grava (ou rotaciona) a credencial cifrada de uma origem.

        `plaintext_key` existe apenas aqui, em memoria, na request — o
        banco guarda o token Fernet e a mascara. Nunca retornamos o
        plaintext para o chamador.

        DA-79: tenant_id opcional. Quando fornecido, a credencial é
        isolada por tenant (tenant_id + provider_origin é a chave única).
        Quando None, a credencial é global (comportamento original)."""
        origin = canonical_origin(provider_origin) or provider_origin.strip()
        encrypted = crypto.encrypt_secret(plaintext_key)
        masked = crypto.mask_secret(plaintext_key)
        existing = await self.get_credential(origin, tenant_id=tenant_id)
        if existing is not None:
            existing.encrypted_key = encrypted
            existing.masked = masked
            existing.key_version += 1
            existing.last_test_status = None
            existing.last_tested_at = None
            existing.updated_at = _now()
            await self._session.flush()
            return existing

        # DA-79: incluir tenant_id na criação
        row = LlmCredential(
            provider_origin=origin,
            encrypted_key=encrypted,
            key_version=1,
            masked=masked,
            tenant_id=tenant_id,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def get_credential(
        self, provider_origin: str, *, tenant_id: str | None = None
    ) -> LlmCredential | None:
        """Busca credencial por origin e tenant_id (ou sem tenant_id)."""
        origin = canonical_origin(provider_origin) or provider_origin.strip()

        # DA-79: construir query com ou sem tenant_id
        stmt = select(LlmCredential).where(LlmCredential.provider_origin == origin)
        if tenant_id is not None:
            stmt = stmt.where(LlmCredential.tenant_id == tenant_id)
        else:
            # Quando tenant_id=None, buscar apenas credentials globais (tenant_id IS NULL)
            stmt = stmt.where(LlmCredential.tenant_id.is_(None))

        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def delete_credential(
        self, provider_origin: str, *, tenant_id: str | None = None
    ) -> bool:
        """Deleta credencial por origin e tenant_id (ou sem tenant_id)."""
        row = await self.get_credential(provider_origin, tenant_id=tenant_id)
        if row is None:
            return False
        await self._session.delete(row)
        await self._session.flush()
        return True

    async def decrypt_credential(
        self, provider_origin: str, *, tenant_id: str | None = None
    ) -> str | None:
        """Plaintext da credencial de uma origem (uso exclusivo do
        runtime, DA-46 — factory managed mode). None se nao existir.

        DA-79: tenant_id opcional para isolamento por tenant."""
        row = await self.get_credential(provider_origin, tenant_id=tenant_id)
        if row is None:
            return None
        return crypto.decrypt_secret(row.encrypted_key)

    # -- metering (DA-48) ---------------------------------------------------

    async def get_open_usage(self, provider_origin: str, model_id: str) -> LlmUsage | None:
        result = await self._session.execute(
            select(LlmUsage).where(
                LlmUsage.provider_origin == (canonical_origin(provider_origin) or provider_origin),
                LlmUsage.model_id == model_id,
                LlmUsage.period_end.is_(None),
            )
        )
        return result.scalar_one_or_none()

    async def reset_usage_period(self, provider_origin: str, model_id: str) -> LlmUsage | None:
        """Fecha o periodo aberto (period_end=agora) e abre um novo vazio."""
        open_row = await self.get_open_usage(provider_origin, model_id)
        if open_row is None:
            return None
        open_row.period_end = _now()
        await self._session.flush()
        new_row = LlmUsage(provider_origin=open_row.provider_origin, model_id=model_id)
        self._session.add(new_row)
        await self._session.flush()
        return new_row

    async def usage_summary(self, include_disabled: bool = True) -> list[dict[str, Any]]:
        """Linhas de metering enriquecidas com modelo, precos e percentual.

        percent: percent_consumed(tokens, limite) — null sem limite."""
        models = await self.list_models(include_disabled=include_disabled)
        rows: list[dict[str, Any]] = []
        for model in models:
            usage = await self.get_open_usage(model.provider_origin, model.model_id)
            tokens_in = usage.tokens_in if usage else 0
            tokens_out = usage.tokens_out if usage else 0
            rows.append(
                {
                    "provider_origin": model.provider_origin,
                    "model_id": model.model_id,
                    "enabled": model.enabled,
                    "is_default": model.is_default,
                    "base_url": model.base_url,
                    "price_in_per_1m": model.price_in_per_1m,
                    "price_out_per_1m": model.price_out_per_1m,
                    "monthly_limit_tokens": model.monthly_limit_tokens,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "tokens_total": tokens_in + tokens_out,
                    "requests": usage.requests if usage else 0,
                    "failures": usage.failures if usage else 0,
                    "cost_usd": round(usage.cost_usd, 4) if usage else 0.0,
                    "percent": percent_consumed(
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        monthly_limit_tokens=model.monthly_limit_tokens,
                    ),
                    "period_start": usage.period_start.isoformat() if usage else None,
                }
            )
        return rows

    # -- sistemas integrados (DA-49, Fase B) -------------------------------

    async def list_systems(self) -> list[IntegrationSystem]:
        stmt = select(IntegrationSystem).order_by(
            IntegrationSystem.vendor, IntegrationSystem.system_key
        )
        result = await self._session.execute(stmt)
        return list(result.scalars())

    async def get_system(
        self, system_id: uuid.UUID | str | None = None, *, key: str | None = None
    ) -> IntegrationSystem | None:
        """Busca por id OU por system_key. Sem argumento: None."""
        if system_id is not None:
            if isinstance(system_id, str):
                try:
                    system_id = uuid.UUID(system_id)
                except ValueError:
                    system_id = None
            if system_id is not None:
                result = await self._session.execute(
                    select(IntegrationSystem).where(IntegrationSystem.id == system_id)
                )
                return result.scalar_one_or_none()
        if key is not None:
            result = await self._session.execute(
                select(IntegrationSystem).where(IntegrationSystem.system_key == key.strip())
            )
            return result.scalar_one_or_none()
        return None

    async def create_system(
        self,
        *,
        system_key: str,
        name: str,
        vendor: str,
        connector_type: str,
        base_url: str | None = None,
        environment: str = "prod",
        status: str = "active",
        notes: str | None = None,
    ) -> IntegrationSystem:
        row = IntegrationSystem(
            system_key=system_key.strip(),
            name=name.strip(),
            vendor=vendor.strip(),
            connector_type=connector_type.strip(),
            base_url=(base_url or "").strip() or None,
            environment=environment.strip(),
            status=status.strip(),
            notes=notes or None,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def update_system(
        self, system_id: uuid.UUID | str, fields: dict[str, Any]
    ) -> IntegrationSystem | None:
        system = await self.get_system(system_id)
        if system is None:
            return None
        allow = {"name", "vendor", "connector_type", "base_url", "environment", "status", "notes"}
        for key, value in fields.items():
            if key not in allow:
                continue
            if key == "base_url":
                value = (value or "").strip() or None
            setattr(system, key, value)
        system.updated_at = _now()
        await self._session.flush()
        return system

    async def delete_system(self, system_id: uuid.UUID | str) -> bool:
        system = await self.get_system(system_id)
        if system is None:
            return False
        await self._session.delete(system)
        await self._session.flush()
        return True

    # -- web_search_sources (DA-57) -------------------------------------

    async def list_web_search_sources(self) -> list[WebSearchSource]:
        stmt = select(WebSearchSource).order_by(WebSearchSource.interface_type)
        result = await self._session.execute(stmt)
        return list(result.scalars())

    async def get_web_search_source(
        self,
        source_id: uuid.UUID | str | None = None,
        *,
        interface_type: str | None = None,
    ) -> WebSearchSource | None:
        """Busca por id OU por interface_type. Sem argumento: None."""
        if source_id is not None:
            if isinstance(source_id, str):
                try:
                    source_id = uuid.UUID(source_id)
                except ValueError:
                    source_id = None
            if source_id is not None:
                result = await self._session.execute(
                    select(WebSearchSource).where(WebSearchSource.id == source_id)
                )
                return result.scalar_one_or_none()
        if interface_type is not None:
            result = await self._session.execute(
                select(WebSearchSource).where(
                    WebSearchSource.interface_type == interface_type.strip()
                )
            )
            return result.scalar_one_or_none()
        return None

    async def create_web_search_source(
        self,
        *,
        interface_type: str,
        site_filter: str,
        tech_term: str,
        enabled: bool = True,
        notes: str | None = None,
    ) -> WebSearchSource:
        row = WebSearchSource(
            interface_type=interface_type.strip(),
            site_filter=site_filter.strip(),
            tech_term=tech_term.strip(),
            enabled=enabled,
            notes=notes or None,
        )
        self._session.add(row)
        await self._session.flush()
        return row

    async def update_web_search_source(
        self, source_id: uuid.UUID | str, fields: dict[str, Any]
    ) -> WebSearchSource | None:
        source = await self.get_web_search_source(source_id)
        if source is None:
            return None
        allow = {"site_filter", "tech_term", "enabled", "notes"}
        for key, value in fields.items():
            if key not in allow:
                continue
            if key in {"site_filter", "tech_term"}:
                value = (value or "").strip()
            setattr(source, key, value)
        source.updated_at = _now()
        await self._session.flush()
        return source

    async def delete_web_search_source(self, source_id: uuid.UUID | str) -> bool:
        source = await self.get_web_search_source(source_id)
        if source is None:
            return False
        await self._session.delete(source)
        await self._session.flush()
        return True


# ---------------------------------------------------------------------------
# Sync best-effort: escritor do metering (via status no runtime, DA-48)
# ---------------------------------------------------------------------------


def _get_sync_session_factory():
    """Sessionmaker sync compartilhado (DA-52 consolidou em app/db.py)."""
    return cast(Any, get_sync_session_factory())


def record_usage(
    origin: str,
    model_id: str,
    *,
    tokens_in: int = 0,
    tokens_out: int = 0,
    requests: int = 1,
    failures: int = 0,
    cost_usd: float = 0.0,
) -> bool:
    """Acumula uso no periodo aberto de (origin, model_id) — best-effort.

    Retorna False (sem excecao) quando DATABASE_URL nao esta configurada
    ou o banco falha: o metering observa, o diagnostico e o produto
    (mesma filosofia de record_incident). Cria o periodo aberto na
    primeira chamada da tupla."""
    if not settings.database_url or not settings.metering_enabled:
        return False
    origin = canonical_origin(origin) or origin
    deltas = {
        "tokens_in": int(tokens_in or 0),
        "tokens_out": int(tokens_out or 0),
        "requests": int(requests or 0),
        "failures": int(failures or 0),
        "cost_usd": float(cost_usd or 0.0),
    }
    try:
        from app.admin.models import LlmUsage

        with _get_sync_session_factory()() as session:
            if session.get_bind().dialect.name == "postgresql":
                # Validacao 2026-10-07 (M-11): ler-somar-gravar perdia
                # incrementos com dois diagnosticos simultaneos (e a primeira
                # chamada concorrente estourava o indice unico uq_llm_usage_open).
                # Um INSERT ... ON CONFLICT soma no proprio banco, atomico.
                from sqlalchemy import text
                from sqlalchemy.dialects.postgresql import insert as pg_insert

                table = cast(Any, LlmUsage.__table__)
                stmt = pg_insert(table).values(
                    id=uuid.uuid4(), provider_origin=origin, model_id=model_id, **deltas
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=["provider_origin", "model_id"],
                    index_where=text("period_end IS NULL"),
                    set_={
                        **{k: table.c[k] + stmt.excluded[k] for k in deltas},
                        "updated_at": _now(),
                    },
                )
                session.execute(stmt)
                session.commit()
                return True

            # Outros bancos (SQLite nos testes): caminho antigo, nao atomico.
            from sqlalchemy import select

            existing = session.execute(
                select(LlmUsage).where(
                    LlmUsage.provider_origin == origin,
                    LlmUsage.model_id == model_id,
                    LlmUsage.period_end.is_(None),
                )
            ).scalar_one_or_none()
            if existing is None:
                session.add(LlmUsage(provider_origin=origin, model_id=model_id, **deltas))
            else:
                for key, value in deltas.items():
                    setattr(existing, key, getattr(existing, key) + value)
                existing.updated_at = _now()
            session.commit()
        return True
    except Exception:
        logger.exception(
            "[metering] Falha ao gravar uso em llm_usage (%s/%s) — diagnostico nao afetado",
            origin,
            model_id,
        )
        return False


def registry_prices(origin: str, model_id: str) -> tuple[float | None, float | None] | None:
    """M-11: (preco_in, preco_out) por 1M do modelo registrado, ou None.

    Best-effort como record_usage: sem banco ou com erro, None (o metering
    cai na tabela interna)."""
    if not settings.database_url or not origin:
        return None
    try:
        from sqlalchemy import select

        with _get_sync_session_factory()() as session:
            row = session.execute(
                select(LlmModel.price_in_per_1m, LlmModel.price_out_per_1m).where(
                    LlmModel.provider_origin == (canonical_origin(origin) or origin),
                    LlmModel.model_id == model_id,
                )
            ).first()
            return (row[0], row[1]) if row else None
    except Exception:
        logger.exception("[metering] Falha ao ler preco do registro (%s/%s)", origin, model_id)
        return None


def registry_default_prices(origin: str) -> tuple[float | None, float | None] | None:
    """Preco do modelo default HABILITADO da origem - o que o modo gerenciado
    (app/admin/runtime.py) usa quando o modelo pedido nao esta registrado.
    Best-effort como registry_prices: sem banco ou com erro, None."""
    if not settings.database_url or not origin:
        return None
    try:
        from sqlalchemy import select

        with _get_sync_session_factory()() as session:
            row = session.execute(
                select(LlmModel.price_in_per_1m, LlmModel.price_out_per_1m).where(
                    LlmModel.provider_origin == (canonical_origin(origin) or origin),
                    LlmModel.enabled.is_(True),
                    LlmModel.is_default.is_(True),
                )
            ).first()
            return (row[0], row[1]) if row else None
    except Exception:
        logger.exception("[routing] Falha ao ler preco default do registro (%s)", origin)
        return None


# ---------------------------------------------------------------------------
# llm_runtime_config (DA-XX: overrides de runtime via admin UI)
# ---------------------------------------------------------------------------

_RUNTIME_CONFIG_ID = 1

# Colunas de llm_runtime_config que a Admin UI le e grava. DA-72 acrescentou
# orcamento (DA-67) e pesos de roteamento.
RUNTIME_CONFIG_KEYS: tuple[str, ...] = (
    "llm_registry_db",
    "llm_provider",
    "llm_route",
    "llm_fallback_provider",
    "llm_credentials_master_key",
    "data_sovereignty_mode",
    "confidential_allowed_origins",
    "require_auth",
    "rule_engine_enabled",
    "diagnosis_timeout_seconds",
    "llm_request_timeout_seconds",
    "diagnosis_budget_usd",
    "llm_budget_reserve_ratio",
    "llm_gateway_max_cost_usd",
    "llm_routing_cost_weight",
    "llm_routing_latency_weight",
)


def _runtime_row_dict(row: Any) -> dict[str, Any]:
    return {key: getattr(row, key, None) for key in RUNTIME_CONFIG_KEYS}


def get_runtime_config() -> dict[str, Any] | None:
    """Lê a linha de overrides de runtime. Best-effort: sem banco → None."""
    if not settings.database_url:
        return None
    try:
        from sqlalchemy import select

        with _get_sync_session_factory()() as session:
            row = session.execute(
                select(LlmRuntimeConfig).where(LlmRuntimeConfig.id == _RUNTIME_CONFIG_ID)
            ).scalar_one_or_none()
            if row is None:
                return None
            return _runtime_row_dict(row)
    except Exception:
        logger.exception("[runtime_config] Falha ao ler overrides de runtime")
        return None


def update_runtime_config(fields: dict[str, Any]) -> dict[str, Any] | None:
    """Atualiza a linha de overrides de runtime. Best-effort: sem banco → None."""
    if not settings.database_url:
        return None
    try:
        from sqlalchemy import select

        with _get_sync_session_factory()() as session:
            row = session.execute(
                select(LlmRuntimeConfig).where(LlmRuntimeConfig.id == _RUNTIME_CONFIG_ID)
            ).scalar_one_or_none()
            if row is None:
                return None
            for key, value in fields.items():
                if key in RUNTIME_CONFIG_KEYS:
                    setattr(row, key, value)
            session.commit()
            return _runtime_row_dict(row)
    except Exception:
        logger.exception("[runtime_config] Falha ao atualizar overrides de runtime")
        return None


# ---------------------------------------------------------------------------
# llm_budget_ledger (DA-67: estimado × real por diagnóstico)
# ---------------------------------------------------------------------------


def record_budget_ledger(
    incident_id: str | None,
    origin: str,
    model_id: str,
    estimated_cost_usd: float,
    actual_cost_usd: float,
    tokens_estimated: int,
    tokens_actual_in: int,
    tokens_actual_out: int,
) -> bool:
    """Grava ledger de orçamento estimado × real por diagnóstico (DA-67).

    Best-effort: sem DATABASE_URL ou erro de DB, devolve False (não bloqueia
    o diagnóstico).

    Devolve True se gravou com sucesso.
    """
    if not settings.database_url:
        return False
    try:
        from app.admin.models import LlmBudgetLedger

        deviation_ratio = None
        if estimated_cost_usd > 0:
            deviation_ratio = (actual_cost_usd - estimated_cost_usd) / estimated_cost_usd

        with _get_sync_session_factory()() as session:
            ledger = LlmBudgetLedger(
                incident_id=incident_id,
                provider_origin=origin,
                model_id=model_id,
                estimated_cost_usd=estimated_cost_usd,
                actual_cost_usd=actual_cost_usd,
                deviation_ratio=deviation_ratio,
                tokens_estimated=tokens_estimated,
                tokens_actual_in=tokens_actual_in,
                tokens_actual_out=tokens_actual_out,
            )
            session.add(ledger)
            session.commit()
            return True
    except Exception:
        logger.exception(
            "[budget_ledger] Falha ao gravar ledger (%s/%s) — diagnostico nao afetado",
            origin,
            model_id,
        )
        return False


# ---------------------------------------------------------------------------
# llm_metrics (DA-70: FinOps metrics para dashboards Grafana)
# ---------------------------------------------------------------------------


def record_llm_request(provider: str, model: str) -> bool:
    """Grava chamada LLM no banco para dashboards Grafana (DA-70).

    Usa upsert para evitar duplicatas em caso de concorrência.
    Best-effort: sem DATABASE_URL ou erro de DB, devolve False (não bloqueia
    o diagnóstico).

    Devolve True se gravou com sucesso.
    """
    if not settings.database_url:
        return False
    try:
        from sqlalchemy import text

        with _get_sync_session_factory()() as session:
            session.execute(
                text(
                    """
                    INSERT INTO llm_requests (created_at, provider, model, count)
                    VALUES (:created_at, :provider, :model, 1)
                    ON CONFLICT (created_at, provider, model) DO UPDATE
                    SET count = llm_requests.count + 1
                    """
                ),
                {
                    "created_at": _now(),
                    "provider": provider,
                    "model": model,
                },
            )
            session.commit()
            return True
    except Exception:
        logger.exception(
            "[llm_metrics] Falha ao gravar llm_requests (%s/%s) — diagnostico nao afetado",
            provider,
            model,
        )
        return False


def record_llm_tokens(provider: str, model: str, input_tokens: int, output_tokens: int) -> bool:
    """Grava tokens LLM no banco para dashboards Grafana (DA-70).

    Usa upsert para evitar duplicatas em caso de concorrência.
    Best-effort: sem DATABASE_URL ou erro de DB, devolve False (não bloqueia
    o diagnóstico).

    Devolve True se gravou com sucesso.
    """
    if not settings.database_url:
        return False
    try:
        from sqlalchemy import text

        with _get_sync_session_factory()() as session:
            # Grava tokens de input
            session.execute(
                text(
                    """
                    INSERT INTO llm_tokens (created_at, provider, model, token_type, count)
                    VALUES (:created_at, :provider, :model, 'input', :input_tokens)
                    ON CONFLICT (created_at, provider, model, 'input') DO UPDATE
                    SET count = llm_tokens.count + :input_tokens
                    """
                ),
                {
                    "created_at": _now(),
                    "provider": provider,
                    "model": model,
                    "input_tokens": input_tokens,
                },
            )
            # Grava tokens de output
            session.execute(
                text(
                    """
                    INSERT INTO llm_tokens (created_at, provider, model, token_type, count)
                    VALUES (:created_at, :provider, :model, 'output', :output_tokens)
                    ON CONFLICT (created_at, provider, model, 'output') DO UPDATE
                    SET count = llm_tokens.count + :output_tokens
                    """
                ),
                {
                    "created_at": _now(),
                    "provider": provider,
                    "model": model,
                    "output_tokens": output_tokens,
                },
            )
            session.commit()
            return True
    except Exception:
        logger.exception(
            "[llm_metrics] Falha ao gravar llm_tokens (%s/%s) — diagnostico nao afetado",
            provider,
            model,
        )
        return False


def record_llm_cost(provider: str, model: str, cost_usd: float) -> bool:
    """Grava custo LLM no banco para dashboards Grafana (DA-70).

    Usa upsert para evitar duplicatas em caso de concorrência.
    Best-effort: sem DATABASE_URL ou erro de DB, devolve False (não bloqueia
    o diagnóstico).

    Devolve True se gravou com sucesso.
    """
    if not settings.database_url:
        return False
    try:
        from sqlalchemy import text

        with _get_sync_session_factory()() as session:
            session.execute(
                text(
                    """
                    INSERT INTO llm_cost (created_at, provider, model, cost_usd)
                    VALUES (:created_at, :provider, :model, :cost_usd)
                    ON CONFLICT (created_at, provider, model) DO UPDATE
                    SET cost_usd = llm_cost.cost_usd + :cost_usd
                    """
                ),
                {
                    "created_at": _now(),
                    "provider": provider,
                    "model": model,
                    "cost_usd": cost_usd,
                },
            )
            session.commit()
            return True
    except Exception:
        logger.exception(
            "[llm_metrics] Falha ao gravar llm_cost (%s/%s) — diagnostico nao afetado",
            provider,
            model,
        )
        return False


# ---------------------------------------------------------------------------
# DA-72: leituras sync para o roteamento por registro
# ---------------------------------------------------------------------------


def load_registry_models() -> list[dict[str, Any]] | None:
    """Modelos HABILITADOS do registro, com os parametros de roteamento.

    None (e nao lista vazia) quando nao ha banco ou a leitura falha: o
    chamador trata como "registro indisponivel" e falha fechado."""
    if not settings.database_url:
        return None
    try:
        with _get_sync_session_factory()() as session:
            rows = session.execute(select(LlmModel).where(LlmModel.enabled.is_(True))).scalars()
            return [
                {
                    "id": str(r.id),
                    "provider_origin": r.provider_origin,
                    "model_id": r.model_id,
                    "base_url": r.base_url,
                    "price_in_per_1m": r.price_in_per_1m,
                    "price_out_per_1m": r.price_out_per_1m,
                    "monthly_limit_tokens": r.monthly_limit_tokens,
                    "is_default": r.is_default,
                    **{k: getattr(r, k) for k in MODEL_ROUTING_KEYS},
                }
                for r in rows
            ]
    except Exception:
        logger.exception("[routing/DA-72] Falha ao ler o registro de modelos")
        return None


def credentialed_origins() -> set[str]:
    """Origens com credencial cifrada gravada (sem decifrar nada)."""
    if not settings.database_url:
        return set()
    try:
        with _get_sync_session_factory()() as session:
            return set(session.execute(select(LlmCredential.provider_origin)).scalars())
    except Exception:
        logger.exception("[routing/DA-72] Falha ao listar credenciais")
        return set()


def registry_credential(origin: str) -> str | None:
    """Chave decifrada da origem (DA-47). None sem credencial ou em erro."""
    if not settings.database_url or not origin:
        return None
    try:
        with _get_sync_session_factory()() as session:
            cred = session.execute(
                select(LlmCredential).where(
                    LlmCredential.provider_origin == (canonical_origin(origin) or origin)
                )
            ).scalar_one_or_none()
            return crypto.decrypt_secret(cred.encrypted_key) if cred else None
    except Exception:
        logger.exception("[routing/DA-72] Falha ao ler credencial (%s)", origin)
        return None


def open_usage_tokens() -> dict[tuple[str, str], int]:
    """Tokens (in+out) do periodo aberto por (origem, modelo) - base do
    bloqueio por limite mensal."""
    if not settings.database_url:
        return {}
    try:
        with _get_sync_session_factory()() as session:
            rows = session.execute(
                select(
                    LlmUsage.provider_origin,
                    LlmUsage.model_id,
                    LlmUsage.tokens_in,
                    LlmUsage.tokens_out,
                ).where(LlmUsage.period_end.is_(None))
            ).all()
            return {(o, m): int(ti or 0) + int(to or 0) for o, m, ti, to in rows}
    except Exception:
        logger.exception("[routing/DA-72] Falha ao ler consumo aberto")
        return {}


def latency_medians(days: int = 7, per_model: int = 200) -> dict[tuple[str, str], float]:
    """Mediana da latencia (ms) das chamadas recentes por (origem, modelo).

    Calculada em Python sobre as `per_model` mais recentes dos ultimos `days`
    dias - portavel (SQLite nos testes) e limitado em memoria."""
    if not settings.database_url:
        return {}
    try:
        from datetime import timedelta
        from statistics import median

        since = _now() - timedelta(days=days)
        with _get_sync_session_factory()() as session:
            rows = session.execute(
                select(
                    LlmCallLatency.provider_origin,
                    LlmCallLatency.model_id,
                    LlmCallLatency.latency_ms,
                )
                .where(LlmCallLatency.created_at >= since)
                .order_by(LlmCallLatency.created_at.desc())
            ).all()
        samples: dict[tuple[str, str], list[int]] = {}
        for origin, model_id, ms in rows:
            bucket = samples.setdefault((origin, model_id), [])
            if len(bucket) < per_model:
                bucket.append(int(ms))
        return {key: float(median(vals)) for key, vals in samples.items() if vals}
    except Exception:
        logger.exception("[routing/DA-72] Falha ao ler latencias")
        return {}


def record_call_latency(origin: str, model_id: str, latency_ms: int) -> bool:
    """Grava a latencia de uma chamada bem-sucedida. Best-effort."""
    if not settings.database_url or not origin or not model_id:
        return False
    try:
        with _get_sync_session_factory()() as session:
            session.add(
                LlmCallLatency(
                    provider_origin=canonical_origin(origin) or origin,
                    model_id=model_id,
                    latency_ms=max(0, int(latency_ms)),
                )
            )
            session.commit()
            return True
    except Exception:
        logger.exception("[routing/DA-72] Falha ao gravar latencia (%s/%s)", origin, model_id)
        return False
