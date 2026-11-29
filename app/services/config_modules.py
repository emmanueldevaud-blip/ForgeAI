"""Résolution du module qui porte la configuration d'administration.

Le commit 1c8a961 a renommé le code du module ``administration`` en
``parametres_generaux``. Les bases déjà déployées conservent l'ancien code
(et les jetons Meta qui y sont stockés) alors que les installations neuves
n'ont que le nouveau. Toutes les lectures/écritures de configuration
d'administration passent par ce helper : l'ancien code reste prioritaire
pour ne pas déplacer les secrets en production.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.module import Module, ModuleConfig

LEGACY_MODULE_CODE = "administration"
CURRENT_MODULE_CODE = "parametres_generaux"
CONFIG_MODULE_CODES = (LEGACY_MODULE_CODE, CURRENT_MODULE_CODE)


async def get_admin_module(db: AsyncSession) -> Module | None:
    """Module de configuration existant, ancien code prioritaire."""
    result = await db.execute(select(Module).where(Module.code.in_(CONFIG_MODULE_CODES)))
    modules = {module.code: module for module in result.scalars().all()}
    return modules.get(LEGACY_MODULE_CODE) or modules.get(CURRENT_MODULE_CODE)


async def get_admin_configs(
    db: AsyncSession,
    keys: tuple[str, ...] | list[str] | None = None,
) -> dict[str, ModuleConfig]:
    """Configurations du module d'administration, ancien code prioritaire."""
    query = (
        select(ModuleConfig, Module.code)
        .join(Module)
        .where(Module.code.in_(CONFIG_MODULE_CODES))
    )
    if keys is not None:
        query = query.where(ModuleConfig.key.in_(tuple(keys)))
    result = await db.execute(query)
    legacy: dict[str, ModuleConfig] = {}
    current: dict[str, ModuleConfig] = {}
    for config, module_code in result.all():
        target = legacy if module_code == LEGACY_MODULE_CODE else current
        target[config.key] = config
    return {**current, **legacy}
