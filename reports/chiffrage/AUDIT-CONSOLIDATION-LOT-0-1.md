# Audit consolidation ciblée — Lots 0-1 (Chiffrage)

**Date** : 2026-12-11  
**Périmètre** : vérification ciblée des 5 risques demandés (pas d'audit général).  
**Contrainte** : aucune modification AD, aucune migration appliquée, aucun changement .env/secrets, aucun commit/push/deploy.

## 1. Synchronisation du registre des modules
- **Constat vérifié** : `_sync_module_statuses` (`app/core/background_tasks.py`) aligne les métadonnées DB depuis le registre (`name, description, icon, order, version, route_path, component_path, required_permissions, is_core`) mais **ne modifie jamais `status`**. `reg_module.info.status = db_mod.status` (DB = source de vérité activation).
- **Configurations personnalisées** : `settings` et `dashboard_enabled` ne sont pas touchés par cette sync. Pas d'écrasement constaté.
- **Point de vigilance (non bloquant)** : `app/services/modules.py::sync_modules()` (sync manuelle/admin) écrase aussi `settings/required_permissions/route_path` selon le registre (comportement préexistant, hors périmètre). A ne pas confondre avec la sync startup.
- **Décision** : pas de correction nécessaire pour le risque demandé.

## 2. Migration Chiffrage
- Fichier : `alembic/versions/20261211_0001_chiffrage_lot1_projects_budgets_versions.py` (révise `20261208_0002`, additive).
- **Vérifié** : 5 tables `chiffrage_*` uniquement ; FK (`buildings/sites/users` SET NULL, projets/budgets CASCADE) ; uniques (`reference`, `budget_id+version_number`) ; index de lookup ; pas de DROP/ALTER destructif. Downgrade drop uniquement les tables créées.
- **Compatibilité** : ops SQLAlchemy portables (MySQL/SQLite). `server_default=sa.false()` / `func.now()` compatibles. Migration non appliquée.
- **Anomalie mineure non bloquante** : index explicite sur `reference` redondant avec unique (inoffensif).
- **Décision** : pas de correction.

## 3. RBAC
- **Constat vérifié** : `quoting.view` conservé. `chiffrage.view/create/update/archive` ajoutés en seed (création si absents, idempotent).
- **Mapping** : au seed, pour tout rôle ayant `quoting.view` sans `chiffrage.view`, ajout additif de `chiffrage.view` (idempotent, avec contrôle d'existence). Aucun retrait. Aucun autre changement des rôles personnalisés.
- **Admin** : reçoit toutes les permissions (comportement existant). Groupes non modifiés par le mapping.
- **Test** : `test_quoting_view_mapping_preserved` PASS (mapping idempotent confirmé).
- **Décision** : pas de correction.

## 4. Régression fonctionnelle
- Routes front ajoutées : `/chiffrage`, `/chiffrage/projects`, `/chiffrage/projects/:id`, alias `/quoting` -> `/chiffrage/projects` (garde `requiresAuth + permissions:['chiffrage.view'] + module:'quoting'`).
- API : garde `require_module_enabled("quoting")` + permissions `chiffrage.*`.
- **Tests** : `tests/test_chiffrage.py` 8 passed (CRUD, typologies, référence unique, archive, typologie verrouillée si budget, module inactif 403, permission 403, mapping, sync sans changement status).
- **Node check** : `app-erp.js`, pages/services chiffrage OK.
- **Limite** : rechargement direct navigateur non testé manuellement (env CLI).
- **Décision** : pas de correction.

## 5. Échec AD (qualification uniquement, sans modification AD)
- Échec observé : `tests/test_ad_config.py::test_mapping_link_removed_on_disable_and_delete`.
- **Cause qualifiée** : SQL MySQL `INSERT IGNORE INTO group_roles ...` exécuté sur SQLite de test => `sqlite3.OperationalError near "IGNORE"`. Incompatibilité syntaxe MySQL/SQLite dans le chemin testé (module AD), pas liée aux changements Chiffrage.
- **Impact** : test échoue en environnement SQLite local ; non bloquant pour Lots 0-1/2 Chiffrage. Aucun correctif appliqué au module AD (hors périmètre).

## Conclusion
- **Aucun défaut critique** bloquant sécurité/données/fonctionnement Lots 0-1 identifié.
- Défauts mineurs/non bloquants documentés (redondance index, sync manuelle préexistante, test AD MySQL-only syntaxe, validation navigateur manuelle non exécutée).
- Passage à l'Étape B (Lot 2) autorisé par le critère de la mission.
