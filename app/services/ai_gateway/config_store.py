"""Persistance des paramètres de l'AI Gateway (table ``module_configs``).

Les paramètres LLM (activateurs, clés API, modèles, retries) sont stockés
côté serveur dans ``module_configs`` (module « administration »), sur la
même couche que la configuration SMTP. Les valeurs DB font foi sur les
variables d'environnement ; l'overlay est appliqué sur l'instance
``Settings`` partagée afin que l'AI Gateway (singleton) les voie à chaud.

Les clés API ne sont jamais renvoyées au frontend : seuls des booléens
``*_configured`` sortent via l'API.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.module import Module, ModuleConfig

# Champs Settings exposés dans la page « Assistant IA ».
AI_SETTINGS_FIELDS: tuple[str, ...] = (
    "AI_GATEWAY_ENABLED",
    "AI_DEFAULT_PROVIDER",
    "AI_DEFAULT_MODEL",
    "AI_PROVIDER_ORDER",
    "AI_TIMEOUT_SECONDS",
    "AI_MAX_RETRIES",
    "AI_RETRY_BACKOFF_SECONDS",
    "AI_ROUTER_ENABLED",
    "AI_ROUTER_PREFER_FREE",
    "AI_ROUTER_COOLDOWN_SECONDS",
    "WEB_SEARCH_ENABLED",
    "WEB_SEARCH_PROVIDER",
    "WEB_SEARCH_API_KEY",
    "WEB_SEARCH_MAX_RESULTS",
    "WEB_SEARCH_TIMEOUT_SECONDS",
    "WEB_SEARCH_FALLBACK_ENABLED",
    "WEB_SEARCH_CACHE_ENABLED",
    "WEB_SEARCH_CACHE_TTL_SECONDS",
    "GROQ_ENABLED",
    "GROQ_API_KEY",
    "GROQ_BASE_URL",
    "GROQ_MODEL",
    "GEMINI_ENABLED",
    "GEMINI_API_KEY",
    "GEMINI_BASE_URL",
    "GEMINI_MODEL",
    "OPENROUTER_ENABLED",
    "OPENROUTER_API_KEY",
    "OPENROUTER_BASE_URL",
    "OPENROUTER_MODEL",
)

SECRET_FIELDS = frozenset({
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "WEB_SEARCH_API_KEY",
})


def db_key(field: str) -> str:
    """Clé module_configs d'un champ Settings (ex. GROQ_API_KEY -> groq_api_key)."""
    return field.lower()


def convert_value(field: str, raw: str):
    """Convertit une valeur stockée (chaîne) vers le type du champ Settings."""
    annotation = Settings.model_fields[field].annotation
    if annotation is bool:
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}
    if annotation is int:
        return int(float(raw))
    if annotation is float:
        return float(raw)
    return str(raw)


async def load_overrides(
    db: AsyncSession,
    fields: tuple[str, ...] = AI_SETTINGS_FIELDS,
    module_code: str | None = None,
) -> dict[str, str]:
    """Valeurs stockées en DB (clé = db_key, valeur brute chaîne).

    ``module_code=None`` résout le module d'administration avec compatibilité
    entre l'ancien code ``administration`` et ``parametres_generaux``.
    """
    keys = tuple(db_key(field) for field in fields)
    if module_code is None:
        from app.services.config_modules import get_admin_configs

        configs = await get_admin_configs(db, keys)
    else:
        result = await db.execute(
            select(ModuleConfig)
            .join(Module)
            .where(Module.code == module_code, ModuleConfig.key.in_(keys))
        )
        configs = {config.key: config for config in result.scalars().all()}
    return {key: config.value for key, config in configs.items() if config.value is not None}


def effective_value(field: str, raw: str | None, current):
    """Valeur effective d'un champ après overlay DB.

    Une valeur vide (hors champs secrets) signifie « non renseignée » : elle
    ne doit pas écraser la valeur d'environnement ou le défaut du champ.
    """
    if raw is None:
        return current
    if raw == "" and field not in SECRET_FIELDS:
        return current
    try:
        return convert_value(field, raw)
    except (ValueError, TypeError):
        return current


def apply_overrides(
    settings: Settings,
    overrides: dict[str, str],
    fields: tuple[str, ...] = AI_SETTINGS_FIELDS,
) -> None:
    """Applique les valeurs DB sur l'instance Settings (overlay à chaud)."""
    by_key = {db_key(field): field for field in fields}
    for key, raw in overrides.items():
        field = by_key.get(key)
        if field is None:
            continue
        setattr(settings, field, effective_value(field, raw, getattr(settings, field)))


async def apply_from_db(
    db: AsyncSession,
    fields: tuple[str, ...] = AI_SETTINGS_FIELDS,
    module_code: str | None = None,
) -> None:
    """Recharge l'overlay DB sur l'instance Settings partagée (runtime)."""
    overrides = await load_overrides(db, fields=fields, module_code=module_code)
    apply_overrides(get_settings(), overrides, fields=fields)
    # Invalider le cache du gateway pour qu'il recrée l'instance avec les nouvelles settings
    from app.services.ai_gateway.gateway import get_ai_gateway
    get_ai_gateway.cache_clear()
