"""DA-61: Carregador de taxonomia SKOS para regras de erro.

Fase 1 da DA-61: substitui KNOWN_ERROR_RULES hardcoded por carregamento dinâmico.
Carrega `app/ontology/error_codes.ttl` e retorna ErrorRule structs compatíveis
com a interface existente — zero breaking changes.

Uso:
    from app.agent.ontology_loader import load_error_rules
    rules = load_error_rules()
    for rule in rules:
        if rule.matches(text):
            return rule_to_diagnosis(rule)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.agent.rules import ErrorRule as FallbackErrorRule

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

# Instalação via `uv add rdflib` no DA-61 (Fase 1)
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import SKOS

# RDF.member doesn't exist; skos:member is the correct predicate
RDF_MEMBER = SKOS.member

# ---------------------------------------------------------------------------
# Mapeamento TTL → ErrorRule (camada de adaptação)
# ---------------------------------------------------------------------------


@dataclass
class ErrorRule:
    """Estrutura idêntica à do rules.py hardcode — mantém compatibilidade."""

    patterns: list[str]
    probable_root_cause: str
    next_steps: list[str]
    category: str
    confidence: float = 0.00
    _compiled: list[re.Pattern] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        self._compiled = [re.compile(_bounded(p), re.IGNORECASE) for p in self.patterns]

    def matches(self, text: str) -> bool:
        for pattern in self._compiled:
            for match in pattern.finditer(text):
                if not _negated(text, match.start()):
                    return True
        return False


def _bounded(pattern: str) -> str:
    """Regex gap curto entre termos (ida do rules.py:55-56)."""
    _GAP = r"[^.;!?\n]{0,60}"
    return pattern.replace(".*", _GAP)


def _negated(text: str, start: int) -> bool:
    """Lógica de negação (ida do rules.py:72-73)."""
    _NEGATION_BEFORE = re.compile(
        r"\b(?:n[aã]o|nao|not|never|nunca|isn'?t|wasn'?t)\s+"
        r"(?:(?:[eé]|eh|foi|era|seria|is|was|be)\s+)?"
        r"(?:(?:um|uma|o|a|the|an?)\s+)?"
        r"(?:(?:problema|erro|caso|falha|issue|problem|error|case)\s+(?:de|do|da|of|with)\s+)?$",
        re.IGNORECASE,
    )
    return bool(_NEGATION_BEFORE.search(text[max(0, start - 60) : start]))


def _extract_patterns(g: Graph, concept: URIRef) -> list[str]:
    """Extrai regex patterns do campo skos:note (formato: "Patterns: regex1, regex2")."""
    notes = list(g.objects(concept, SKOS.note))
    patterns = []
    for note in notes:
        note_str = str(note)
        if note_str.startswith("Patterns:"):
            raw = note_str.replace("Patterns:", "").strip()
            for p in raw.split(","):
                patterns.append(p.strip())
    return patterns


def _extract_next_steps(g: Graph, concept: URIRef) -> list[str]:
    """Extrai next_steps do campo skos:note (formato: "next_steps: ação1; ação2").

    DA-74: o separador e' `;`. Com `,` um passo como "Validar credenciais
    (token, API key, Basic Auth)" virava tres passos quebrados."""
    notes = list(g.objects(concept, SKOS.note))
    steps = []
    for note in notes:
        note_str = str(note)
        if note_str.startswith("next_steps:"):
            raw = note_str.replace("next_steps:", "").strip()
            steps.extend(s.strip() for s in raw.split(";") if s.strip())
    return steps


def _extract_category(g: Graph, concept: URIRef) -> str:
    """Derive category from concept name (ex: ex:OAuthTokenExpired → oauth_token_expired).

    Aplica mapeamento para compatibilidade com KNOWN_ERROR_RULES quando necessário.
    """
    local = concept.split("#")[-1] if "#" in concept else concept.split("/")[-1]
    base = local.replace(":", "_").lower()
    # Mapeamento para compatibilidade com rules.py KNOWN_ERROR_RULES
    category_map = {
        "oauthtokenexpired": "auth_oauth_expired",
        "http401unauthorized": "auth_unauthorized",
        "httptimeout": "http_timeout",
        "http403forbidden": "auth_forbidden",
        "connectionrefused": "network_connection_refused",
        "http429toomanyrequests": "rate_limit_exceeded",
        "sapmateriallock": "sap_material_lock",
        "sappricingconditionmissing": "sap_pricing_condition_missing",
        "sapidocstatus51": "sap_idoc_status_51",
        "sapidocstatus26": "sap_idoc_status_26",
        "http503unavailable": "http_503_unavailable",
        "cpi_mapping_error": "cpi_mapping_error",
        "ssl_certificate_expired": "ssl_certificate_expired",
        "rfc_destination_error": "rfc_destination_error",
        "duplicate_document": "duplicate_document",
        "sap_idoc_multiple_objects": "sap_idoc_multiple_objects",
        "sap_idoc_port_partner": "sap_idoc_port_partner",
        "sap_badi_exception": "sap_badi_exception",
        "sap_bapi_failure": "sap_bapi_failure",
        "sap_serial_number_duplicate": "sap_serial_number_duplicate",
        "sap_sd_credit_block": "sap_sd_credit_block",
        "sapmdgmdilock": "sap_mdg_mdi_lock",
    }
    return category_map.get(base) or base


def _extract_confidence(g: Graph, concept: URIRef) -> float:
    """Read confidence from ex:confidence property, default 0.90."""
    confs = list(g.objects(concept, URIRef("http://example.org/iic/error_codes#confidence")))
    if confs:
        return float(Literal(confs[0]))
    return 0.90


#: Ultimo recurso quando nem o TTL nem a regra em codigo tem causa raiz.
GENERIC_ROOT_CAUSE = "Erro conhecido detectado via taxonomia SKOS."


def _extract_probable_root_cause(g: Graph, concept: URIRef) -> str:
    """Read probableRootCause from concept; vazio quando ausente.

    DA-74: antes o ausente virava GENERIC_ROOT_CAUSE aqui - e como a regra
    do TTL tem precedencia sobre a regra em codigo de mesma categoria, a
    causa curada de `rules.py` (ex.: IDoc status 51) nunca chegava ao
    usuario. O preenchimento agora e' feito em `_fill_from_hardcoded`."""
    causes = list(
        g.objects(concept, URIRef("http://example.org/iic/error_codes#probableRootCause"))
    )
    if causes:
        return str(Literal(causes[0]))
    return ""


def _fill_from_hardcoded(rules: list[ErrorRule]) -> list[ErrorRule]:
    """Causa raiz e passos ausentes no TTL vem da regra em codigo de mesma
    categoria (`rules.py::KNOWN_ERROR_RULES`); sem ela, GENERIC_ROOT_CAUSE."""
    try:
        from app.agent.rules import KNOWN_ERROR_RULES
    except ImportError:  # pragma: no cover - modulo do proprio pacote
        KNOWN_ERROR_RULES = []
    by_category = {r.category: r for r in KNOWN_ERROR_RULES}
    for rule in rules:
        hard = by_category.get(rule.category)
        if not rule.probable_root_cause:
            rule.probable_root_cause = hard.probable_root_cause if hard else GENERIC_ROOT_CAUSE
        if not rule.next_steps and hard:
            rule.next_steps = list(hard.next_steps)
    return rules


def load_error_rules(ontology_path: Path | None = None) -> list[ErrorRule]:
    """Carrega error_rules.ttl e transforma em lista de ErrorRule.

    Args:
        ontology_path: Caminho para o TTL. Se None, usa `app/ontology/error_codes.ttl`.

    Returns:
        Lista de ErrorRule (zerobraking, compatível com rules.py).

    Raises:
        FileNotFoundError: Se o TTL não for encontrado.
        RuntimeError: Se o TTL não for parseável (SHACL não aplicado ainda, DA-61 Fase 1).
    """
    if ontology_path is None:
        ontology_path = Path(__file__).parent.parent / "ontology" / "error_codes.ttl"

    _logger = logging.getLogger(__name__)

    if not ontology_path.exists():
        raise FileNotFoundError(f"ontology not found: {ontology_path}")

    g = Graph()
    try:
        g.parse(str(ontology_path), format="turtle")
    except (FileNotFoundError, RuntimeError) as e:
        raise RuntimeError(f" ontology parse failed: {e}") from None

    # Coletar todos os conceitos de erro (filtrar por skos:inPolicy=KnownErrorRules)
    known_rules = URIRef("http://example.org/iic/error_codes#KnownErrorRules")
    error_concepts = [
        member for member in g.objects(known_rules, RDF_MEMBER) if isinstance(member, URIRef)
    ]

    rules = []
    for concept in error_concepts:
        patterns = _extract_patterns(g, concept)
        next_steps = _extract_next_steps(g, concept)
        category = _extract_category(g, concept)
        confidence = _extract_confidence(g, concept)
        root_cause = _extract_probable_root_cause(g, concept)

        if not patterns:
            _logger.warning(f"skipping concept without patterns: {concept}")
            continue

        rule = ErrorRule(
            patterns=patterns,
            next_steps=next_steps,
            category=category,
            confidence=confidence,
            probable_root_cause=root_cause,
        )
        rules.append(rule)

    _logger.info("loaded %d error rules from ontology", len(rules))
    return _fill_from_hardcoded(rules)


def load_error_rules_combined() -> list[ErrorRule | FallbackErrorRule]:
    """Carrega SKOS (+ hardcoded como complemento) para cobertura completa."""
    try:
        ontology_rules: list[ErrorRule | FallbackErrorRule] = list(load_error_rules())
    except (FileNotFoundError, RuntimeError, ImportError):
        _logger = logging.getLogger(__name__)
        _logger.warning("ontology loader failed, using hardcoded rules only")
        from app.agent.rules import KNOWN_ERROR_RULES

        return list(KNOWN_ERROR_RULES)

    _logger = logging.getLogger(__name__)

    # Mesclar hardcoded para cobrir regras não presentes na ontologia
    try:
        from app.agent.rules import KNOWN_ERROR_RULES

        # Criar set de categorias já presentes na ontologia
        ontology_categories = {r.category for r in ontology_rules}

        # Adicionar hardcoded que não estão na ontologia
        for rule in KNOWN_ERROR_RULES:
            if rule.category not in ontology_categories:
                ontology_rules.append(rule)

        _logger.info(
            "loaded %d rules from ontology, %d from hardcoded (combined: %d)",
            len(ontology_rules),
            len(KNOWN_ERROR_RULES) - len(ontology_categories),
            len(ontology_rules),
        )
    except ImportError:
        pass

    return ontology_rules
