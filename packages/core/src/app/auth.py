"""DA-54 — login de sessao para a UI web (POST /auth/login).

O problema: DA-18 exige X-API-Key em /diagnose — credencial de BORDA,
pensada para maquina-a-maquina (curl, MCP, A2A, outro agente). Mas a UI
web reusava essa chave de infra, jogando um segredo do servidor na mao
do usuario final, que precisaria abrir o .env do servidor para copiar
o valor. O comentario de frontend/src/api/diagnose.ts ja previa esta
evolucao: "autenticacao via cookie de sessao obtido atraves de um
endpoint /auth/login dedicado".

A solucao: duas vias de auth em /diagnose, cada uma certa para a sua
camada —

  - maquina: header X-API-Key, exatamente como antes (DA-18 intacto);
  - humano: POST /auth/login (usuario+senha) → cookie de sessao
    HttpOnly, SameSite=Strict, assinado com HMAC-SHA256.

Superficies so-de-maquina (MCP /mcp, A2A /a2a, Event Mesh, /admin) NAO
aceitam cookie de sessao: continuam exigindo as suas chaves dedicadas
(DA-18/DA-27/DA-46). Um cookie de browser nao abre nenhum delas.

Fail-closed, no espirito DA-18: sem WEB_UI_USERS configurado, /auth/login
responde 401 SEMPRE (nao ha "modo aberto"); SESSION_SECRET vazio gera um
segredo efemero no startup com WARNING no log. Todas as comparacoes de
segredo usam secrets.compare_digest; senha e verificada com PBKDF2-SHA256
(hashlib, stdlib — nenhuma dependencia nova).

Formato de WEB_UI_USERS (uma ou mais entradas, separadas por virgula):

    WEB_UI_USERS="marcos:pbkdf2_sha256.600000.<salt_hex>.<hash_hex>"

O separador e PONTO, nao `$`, por causa do docker compose: valores com `$`
passam pela interpolacao de ${VAR:-} no compose.yaml e o pedaco entre `$`
vira variavel-inexistente — o salt SUMIA do WEB_UI_USERS no container
(achado real na homologacao: login sempre 401, env truncado no meio).

Gerar o hash de uma senha (o mesmo esquema do Fernet em app/admin/crypto.py,
DA-47 — one-liner documentada em vez de ferramenta propria):

    uv run python -c "from app.auth import hash_password; print(hash_password('sua senha'))"
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import time
from typing import Annotated, Literal, TypedDict

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api_errors import api_error
from app.config import settings
from app.db import get_db_session
from app.rate_limit import limiter, request_client_identity_for_auth_endpoints
from app.webusers import verify_login_db

# Padrao da casa (padrao do admin desde DA-46): Annotated evita B008 de
# Depends em default de argumento e deixa a assinatura legivel.
DbDep = Annotated[AsyncSession | None, Depends(get_db_session)]

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

# Nome histórico, preservado para consumidores legados. O runtime usa settings.
SESSION_COOKIE = "iic_session"
PBKDF2_ITERATIONS = 600_000  # OWASP 2023 para PBKDF2-SHA256
HASH_SCHEME = "pbkdf2_sha256"

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


# ---------------------------------------------------------------------------
# Senha: parse e verificacao PBKDF2 (stdlib)
# ---------------------------------------------------------------------------


class WebUser:
    """Um usuario de UI: salt + hash PBKDF2-SHA256 + iteracoes."""

    __slots__ = ("hash_hex", "iterations", "salt")

    def __init__(self, salt: bytes, iterations: int, hash_hex: str) -> None:
        self.salt = salt
        self.iterations = iterations
        self.hash_hex = hash_hex


def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Gera a string `pbkdf2_sha256$iter$salt_hex$hash_hex` para o .env."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"{HASH_SCHEME}.{iterations}.{salt.hex()}.{digest.hex()}"


def parse_web_users(raw: str) -> dict[str, WebUser]:
    """`user:hash,user:hash` → dict. Entrada malformada e' PULADA com
    WARNING (nao derruba o startup), mas nunca vira auth aberta: o
    usuario so entra se a entrada dele estiver bem formada."""
    users: dict[str, WebUser] = {}
    for entrada in raw.split(","):
        entrada = entrada.strip()
        if not entrada:
            continue
        nome, sep, cred = entrada.partition(":")
        if not sep:
            logger.warning("WEB_UI_USERS: entrada sem ':' — pulada: %r", entrada[:30])
            continue
        partes = cred.strip().split(".")
        if len(partes) != 4 or partes[0] != HASH_SCHEME:
            logger.warning(
                "WEB_UI_USERS: entrada do usuario %r fora do formato "
                "pbkdf2_sha256$iter$salt$hash — pulada",
                nome,
            )
            continue
        try:
            iterations = int(partes[1])
            salt = bytes.fromhex(partes[2])
            expected = partes[3]
            if iterations < 100_000 or len(salt) < 8:
                logger.warning(
                    "WEB_UI_USERS: entrada do usuario %r com sal/iteracoes "
                    "fracos — pulada (use hash_password)",
                    nome,
                )
                continue
        except ValueError:
            logger.warning("WEB_UI_USERS: entrada do usuario %r ilegivel — pulada", nome)
            continue
        users[nome.strip()] = WebUser(salt, iterations, expected)
    return users


def verify_password(users: dict[str, WebUser], username: str, password: str) -> bool:
    """PBKDF2 recomputa o hash e compara com compare_digest. Sem timing
    que vaze tamanho/prefixo. Usuario inexistente cai no mesmo 401 —
    nao revela quais logins existem."""
    user = users.get(username)
    if user is None:
        # SEC-03 (R16): sem isto, usuario inexistente respondia em ~0 ms e o
        # existente em ~170 ms - o tempo revelava quais logins existem.
        burn_password_check(password)
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), user.salt, user.iterations)
    return secrets.compare_digest(digest.hex(), user.hash_hex)


_DUMMY_SALT = secrets.token_bytes(16)


def burn_password_check(password: str) -> None:
    """Mesmo custo de um PBKDF2 real, contra um sal descartavel."""
    hashlib.pbkdf2_hmac("sha256", password.encode(), _DUMMY_SALT, PBKDF2_ITERATIONS)


# ---------------------------------------------------------------------------
# Sessao: cookie assinado HMAC-SHA256, stateless
# ---------------------------------------------------------------------------


def ensure_session_secret_configured() -> None:
    """Chamado no startup (app/main.py). SESSION_SECRET vazia = segredo
    efemero aleatorio por processo (WARNING no log), mesmo padrao de
    _ensure_api_keys_configured (DA-18): nunca deixa o cookie sem
    assinatura, e o aviso diz como estabilizar."""
    if settings.session_secret:
        return
    settings.session_secret = secrets.token_urlsafe(32)
    logger.warning(
        "SESSION_SECRET não configurada no .env - gerada automaticamente "
        "para esta execução (cookies de sessão da UI expiram a cada restart)"
    )


def sign_session(username: str, ttl_seconds: int, secret: str) -> str:
    """`usuario:emitido_hex:expira_hex:sid:assinatura`. A assinatura cobre
    todos os campos. `sid` permite revogar ESTA sessao no logout e
    `emitido` permite revogar todas as sessoes de um usuario desativado
    (app/auth_guard.py, SEC-03)."""
    agora = int(time.time())
    sid = secrets.token_urlsafe(12)
    payload = f"{username}:{agora:x}:{agora + int(ttl_seconds):x}:{sid}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def _parse_session(token: str | None, secret: str) -> tuple[str, int, int, str] | None:
    """(usuario, emitido, expira, sid) se forma e assinatura conferem."""
    if not token or not secret:
        return None
    partes = token.rsplit(":", 4)
    if len(partes) != 5:
        return None
    nome, emitido_hex, expira_hex, sid, sig = partes
    payload = f"{nome}:{emitido_hex}:{expira_hex}:{sid}"
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    if not nome or not sid or not secrets.compare_digest(sig, expected):
        return None
    try:
        return nome, int(emitido_hex, 16), int(expira_hex, 16), sid
    except ValueError:
        return None


def verify_session(token: str | None, secret: str) -> str | None:
    """Valida forma, assinatura (compare_digest), expiracao e revogacao.
    Retorna o username, ou None para qualquer coisa errada."""
    from app import auth_guard

    sessao = _parse_session(token, secret)
    if sessao is None:
        return None
    nome, emitido, expira, sid = sessao
    if time.time() > expira:
        return None
    if auth_guard.is_session_revoked(sid):
        return None
    revogado_em = auth_guard.user_revoked_at(nome)
    if revogado_em is not None and emitido <= revogado_em:
        return None
    return nome


class SessionCookieOptions(TypedDict):
    key: str
    max_age: int
    httponly: bool
    samesite: Literal["lax", "strict", "none"]
    secure: bool
    path: str


def session_cookie_kwargs() -> SessionCookieOptions:
    max_age = settings.session_ttl_hours * 3600
    return {
        "key": settings.session_cookie_name,
        "max_age": max_age,
        "httponly": True,
        "samesite": "strict",
        "secure": settings.session_cookie_secure,
        "path": "/",
    }


# ---------------------------------------------------------------------------
# Request/response e rotas
# ---------------------------------------------------------------------------


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class VerifyEmailRequest(BaseModel):
    """Etapa 1 da ativacao (DA-55): token recebido por e-mail."""

    username: str = Field(min_length=1, max_length=64)
    token: str = Field(min_length=1, max_length=256)


class VerifyPhoneRequest(BaseModel):
    """Etapa 2 da ativacao (DA-55): codigo de 6 digitos recebido por telefone."""

    username: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


def _users() -> dict[str, WebUser]:
    return parse_web_users(settings.web_ui_users)


@router.post("/login")
@limiter.limit("5/minute", key_func=request_client_identity_for_auth_endpoints)
async def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    db: DbDep,
) -> dict[str, str | bool | int]:
    """Troca usuario+senha por cookie de sessao HttpOnly.

    DA-55: duas fontes de usuario, em ordem —
    1. .env (WEB_UI_USERS, DA-54): bootstrap do operador, nunca desliga;
    2. banco (web_users, status=active): mantido pelo admin, com ativacao
       por e-mail+telefone concluida (DA-55).
    Mesma resposta para usuario inexistente e senha errada (enumeracao);
    fail-closed: sem nenhuma fonte configurada, 401 sempre. Rate limit
    5/min por IP — mais apertado que o 10/min de /diagnose, porque aqui
    se testa senha.
    """
    users = _users()
    senha_ok = bool(users) and verify_password(users, body.username, body.password)
    if not senha_ok:
        senha_ok = await verify_login_db(db, username=body.username, password=body.password)
    if not senha_ok:
        logger.warning(
            "login de UI recusado (usuario=%r, ip=%s)",
            body.username[:64],
            request.client.host if request.client else "?",
        )
        raise api_error(401, "invalid_credentials", "usuario ou senha invalidos")
    ttl = settings.session_ttl_hours * 3600
    token = sign_session(body.username, ttl, settings.session_secret)
    response.set_cookie(value=token, **session_cookie_kwargs())
    logger.info(
        "login de UI aceito (usuario=%s, ip=%s)",
        body.username,
        request.client.host if request.client else "?",
    )
    # MESMO shape de GET /auth/session: authenticated/username/ttl_hours.
    # O App da UI guarda esta resposta direto como estado da sessao e
    # decide renderizar pelo campo `authenticated` — uma resposta sem
    # ele deixava o app preso na tela de login com login BEM-sucedido
    # (bug real da homologacao: {"ok": true} sem `authenticated`).
    return {
        "authenticated": True,
        "username": body.username,
        "ttl_hours": settings.session_ttl_hours,
    }


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    """Revoga a sessao no servidor e limpa o cookie. Idempotente.

    Antes so apagava o cookie: uma copia do cookie continuava valida ate
    expirar (SEC-03 / R22)."""
    from app import auth_guard

    sessao = _parse_session(
        request.cookies.get(settings.session_cookie_name), settings.session_secret
    )
    if sessao is not None:
        _nome, _emitido, expira, sid = sessao
        auth_guard.revoke_session(sid, max(1, expira - int(time.time())))
    response.delete_cookie(settings.session_cookie_name, path="/")
    return {"ok": True}


@router.get("/session")
def whoami(request: Request) -> dict[str, str | bool | int]:
    """Estado da sessao — e' o que a UI consulta para saber se pede login."""
    username = verify_session(
        request.cookies.get(settings.session_cookie_name), settings.session_secret
    )
    if username is None:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "username": username,
        # a UI mostra o prazo da sessao sem hardcode — vem da mesma fonte
        # que assina o cookie (settings.session_ttl_hours)
        "ttl_hours": settings.session_ttl_hours,
    }


# ---------------------------------------------------------------------------
# DA-55: ativacao de conta em duas etapas (rotas PUBLICAS, rate-limited)
# ---------------------------------------------------------------------------


@router.post("/verify/email")
@limiter.limit("5/minute", key_func=request_client_identity_for_auth_endpoints)
async def verify_email(
    request: Request, body: VerifyEmailRequest, db: DbDep
) -> dict[str, str | bool | int]:
    """Etapa 1: token por e-mail. Resposta GENERICA para tudo que nao
    fecha (usuario inexistente == token errado — enumeracao); 503 se o
    banco nao esta configurado (ativacao e' do banco, nao do .env)."""
    from app.webusers import confirm_email  # lazy: ciclo com app.auth

    if db is None:
        raise api_error(
            503, "activation_requires_db", "ativacao de conta exige persistencia configurada"
        )
    try:
        tokens = await confirm_email(db, username=body.username, token=body.token)
    except LookupError:
        raise api_error(401, "invalid_token", "token invalido ou usuario inexistente") from None
    # out-of-band: o codigo da etapa 2 volta SÓ na resposta de ADMIN
    # (regeneracao), nunca aqui — rota publica
    return {
        "ok": True,
        "next_step": "phone",
        "phone_code_delivered": tokens.phone_delivered,
    }


@router.post("/verify/phone")
@limiter.limit("5/minute", key_func=request_client_identity_for_auth_endpoints)
async def verify_phone(
    request: Request, body: VerifyPhoneRequest, db: DbDep
) -> dict[str, str | bool | int]:
    """Etapa 2: codigo de 6 digitos. Unico-uso; sucesso ativa a conta
    (login vale dali em diante). Mesma resposta generica de /verify/email."""
    from app.webusers import confirm_phone  # lazy: ciclo com app.auth

    if db is None:
        raise api_error(
            503, "activation_requires_db", "ativacao de conta exige persistencia configurada"
        )
    try:
        user = await confirm_phone(db, username=body.username, code=body.code)
    except LookupError:
        raise api_error(401, "invalid_code", "codigo invalido ou usuario inexistente") from None
    return {"ok": True, "username": user.username, "status": user.status}


# ---------------------------------------------------------------------------
# Helper para a dependency de /diagnose (composta em app/main.py)
# ---------------------------------------------------------------------------


def verify_session_cookie(request: Request) -> str | None:
    """Valida o cookie de sessao (DA-54). Retorna o username ou None.

    A dependency COMPLETA (X-API-Key OU sessao) vive em app/main.py, junto
    de verify_api_key: a parte da chave le o settings DESTE modulo — o
    mesmo objeto que os testes monkeypatcham — e a parte da sessao le
    o settings daqui (cookie so existe se o operador configurou).
    MCP/A2A/Event Mesh/admin NAO usam nenhuma das duas: chaves dedicadas.
    """
    token = request.cookies.get(settings.session_cookie_name)
    return verify_session(token, settings.session_secret)
