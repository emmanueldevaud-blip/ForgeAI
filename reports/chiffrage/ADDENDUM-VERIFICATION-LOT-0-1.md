# Addendum — Vérification documentaire ciblée (Risques RBAC / Registre / Routage)

**Date** : 2026-12-11  
**Statut** : analyse documentaire uniquement. Aucune modification de code/migration/config/.env/DB. Aucun commit/push/deploy. Aucun développement démarré.

Références vérifiées (code lu) : `app/services/rbac.py`, `app/api/deps.py`, `app/core/module_registry.py`, `app/core/background_tasks.py`, `app/modules/__init__.py`, `app/models/module.py`, `src/public/js/router/router.js`, `src/public/js/app-erp.js`, `src/public/js/components/AppShell.js`, `src/public/js/components/UserForm.js`, `src/public/js/pages/ModulePlaceholder.js`.

---

## 1) Compatibilité RBAC (vérifié)

### 1.1 Mécanisme exact de création des permissions
- Seed : `seed_default_rbac(db)` dans `app/services/rbac.py`.
- Pour chaque tuple `(code, name, module)` de `default_permissions` : `get_permission_by_code(code)` puis **création seulement si absente** (`create_permission(..., is_system=True)`). => **idempotent, non destructif**.
- Aucune suppression de permission dans le seed. Aucune mise à jour/suppression de `quoting.view`.

### 1.2 Affectation aux rôles existants
- Rôles par défaut : `admin`, `user` (créés si absents).
- Pour le rôle `admin` : le seed récupère **toutes** les permissions (`select(PermissionModel)`) et fait `assign_permission_to_role(role.id, perm.id)` pour chacune. => **un nouveau `chiffrage.*` ajouté au seed sera automatiquement assigné à `admin` au prochain run**.
- Pour le rôle `user` : aucune assignation de permissions par défaut dans le seed (pas de boucle d'assignation spécifique visible, hors admin).
- Les rôles personnalisés ne sont pas modifiés par le seed.

### 1.3 Contrôle d'accès effectif
- `get_user_permissions` agrège permissions des rôles utilisateur + rôles des groupes actifs. `user_has_permission` accepte `*` ou le code exact.
- `require_permission("chiffrage.view")` (API) échoue 403 si la permission n'est pas détenue.

### 1.4 Transition compatible `quoting.view` -> `chiffrage.*` (plan corrigé)
**Constat de risque** : des rôles non-admin (ou utilisateurs) peuvent posséder `quoting.view` aujourd'hui. Si le module passe à `required_permissions=["chiffrage.view"]` et que les routes exigent `chiffrage.view` sans mapping, ces utilisateurs perdent l'accès.

**Transition obligatoire (non destructive)** :
1. **Ajouter** les permissions `chiffrage.view`, `chiffrage.project.create`, `chiffrage.project.update`, `chiffrage.project.archive` (et futures) dans le seed RBAC. Ne pas retirer `quoting.view`.
2. **Mapper en seed (idempotent)** : pour tout rôle possédant `quoting.view`, assigner aussi `chiffrage.view` (et éventuellement `chiffrage.project.create/update/archive` selon politique admin ; minimum : `chiffrage.view` pour préserver l'accès lecture). Ce mapping doit être additif (pas de retrait).
3. **Admin** : couvert automatiquement par l'assignation "toutes permissions".
4. **Module `required_permissions`** : passer à `["chiffrage.view"]` (nouveau standard). L'accès existant est préservé par le mapping étape 2.
5. **Frontend `UserForm.js`** : ajouter `chiffrage.*` ; conserver `quoting.view` visible (marqué legacy) ou le conserver dans la liste pour ne pas masquer un droit existant.
6. **Ne jamais supprimer** `quoting.view` du seed/DB tant que des rôles l'ont potentiellement assigné. Suppression seulement lors d'une migration de nettoyage dédiée, validée séparément (hors Lots 0-1).

**Garantie "aucune perte de droits"** : respectée si (1) `quoting.view` conservé, (2) mapping `quoting.view` -> `chiffrage.view` appliqué en seed, (3) admin reçoit tout, (4) aucune suppression de permission/rôle.

### 1.5 Point à confirmer au dev (mineur)
- Le seed est appelé au démarrage (pattern à confirmer dans le bootstrap réel ; le code seed existe). Le mapping doit s'exécuter dans ce même chemin idempotent.

---

## 2) Registre et activation du module (vérifié)

### 2.1 Sync démarrage (`_sync_module_statuses`)
Comportement vérifié (`app/core/background_tasks.py`) :
- Charge les modules DB ; itère sur les modules du registre en mémoire.
- **Si module DB existe** : met à jour `db_mod.name = reg_module.info.name` et `db_mod.description = reg_module.info.description` ; puis `reg_module.info.status = db_mod.status` (DB = source de vérité pour le status). **Ne touche pas** à `db_mod.status`.
- **Si module DB absent** : crée la ligne DB avec les infos du registre, **incluant `status=reg_module.info.status`** (pour `quoting` c'est `INACTIVE` dans le code).
- Commit.

### 2.2 Champs traités / non traités par la sync (écart important)
- **Mis à jour en DB par sync** : `name`, `description` uniquement.
- **Non mis à jour en DB par sync** : `icon`, `order`, `status`, `version`, `route_path`, `component_path`, `required_permissions`, `is_core`.
- **Conséquence** : changer `route_path`/`required_permissions`/`component_path`/`icon`/`order` dans `QuotingModule` mettra à jour le registre en mémoire (utilisé par la nav) **mais pas** la ligne DB existante. L'UI admin/modules qui lit la DB pourra afficher d'anciennes valeurs.

**Correction du plan** :
- Au Lot 0/1, prévoir une mise à jour explicite (migration additive de données ou patch de sync) pour aligner les champs DB `route_path`, `component_path`, `required_permissions`, `icon` (et éventuellement `name/description` déjà gérés) pour le code `quoting`. 
- Option recommandée : étendre `_sync_module_statuses` pour mettre aussi à jour `route_path`, `component_path`, `required_permissions`, `icon`, `order`, `is_core`, `version` **sans jamais toucher `status`**. C'est additif, idempotent, et évite la dérive. (Changement de code futur, hors scope actuel.)
- Alternative : migration Alembic data ciblée `UPDATE modules SET route_path='/chiffrage', ... WHERE code='quoting'` (additive), sans toucher status.

### 2.3 Conservation de l'état d'activation
- **Garanti** : la sync ne modifie jamais `db_mod.status`. Elle copie le status DB -> registre mémoire.
- Le module `quoting` est actuellement déclaré `INACTIVE` dans le code ; en DB il peut être inactif aussi. Le Lot 1 ne doit **pas** activer le module automatiquement. L'activation reste un acte admin explicite.
- **Risque de bord** : si la ligne DB n'existe pas (cas improbable en prod déjà seedée), la sync la crée avec le status du registre (`INACTIVE`) => sûr.

### 2.4 Effets de bord d'adaptation de `QuotingModule`
- `code="quoting"` conservé : aucun impact clé/FK/lookup.
- `required_permissions` changé vers `chiffrage.view` : la nav (registre mémoire) masquera le module aux utilisateurs sans `chiffrage.view` (d'où nécessité du mapping RBAC §1.4).
- `route_path` changé vers `/chiffrage` : nav pointe vers la bonne route ; l'ancien `/quoting` n'était qu'un placeholder, module inactif.
- `require_module_enabled("quoting")` côté API reste inchangé (le code module reste `quoting`). **Ne pas utiliser `"chiffrage"` dans le garde module.**
- `component_path` : valeur registre ; à aligner avec le front réel (composant/page) — usage principalement informatif selon implémentation actuelle.

---

## 3) Routage frontend (vérifié)

### 3.1 Mécanisme routeur (`src/public/js/router/router.js`)
- Routes déclarées via `addRoute(path, handler, meta)`. Matching par regex `:param` -> `([^/]+)`, exact (`^...$`).
- `start()` écoute `popstate`, intercepte les liens `a[data-link]`, puis appelle `_handleRouteChange()` (gère le **rechargement direct** / arrivée initiale).
- `navigate()` pousse l'historique puis `_handleRouteChange()`.
- Guard `beforeEach` (ex. `createAuthGuard`) peut retourner `RouterError(401/403, redirectTo)` ; le routeur redirige.

### 3.2 Auth/permissions/module guard
- `createAuthGuard` : recharge l'utilisateur (`loadCurrentUser`) ; vérifie auth ; vérifie permissions (`hasAnyPermission(route.meta.permissions)`) ; vérifie rôles ; vérifie module actif via `modulesStore.areModulesActive` après `ensureLoaded()`.
- 401 -> `/login`, 403 permission/rôle/module -> `/403`.

### 3.3 Constat sur les routes paramétrées existantes
- Le routeur **supporte** `:id` (regex confirmée).
- Les routes actuelles sont majoritairement statiques. Les pages utilisent souvent `route.query`/état plutôt que `route.params` (à confirmer par page). Pour `/chiffrage/projects/:id`, le handler devra lire `route.params.id` (ou équivalent fourni par le routeur) — **point d'attention d'implémentation**.

### 3.4 Plan de routage Lot 1 (corrigé)
- Ajouter : `/chiffrage` (redirect vers `/chiffrage/projects`, garde `requiresAuth`, `permissions:['chiffrage.view']`, `module:'quoting'`).
- Ajouter : `/chiffrage/projects` (liste).
- Ajouter : `/chiffrage/projects/:id` (détail) — handler lit `route.params.id`, charge projet par API ; gère 404 API proprement.
- **Rechargement direct** : OK par design (router.start() traite `window.location.pathname`). Le garde recharge user+modules avant rendu.
- **Contrôle d'accès** : double garde (front guard permissions+module actif ; API `require_module_enabled('quoting')` + `require_permission('chiffrage.*')`).
- **Navigation** : entrée registre -> route `/chiffrage`/`/chiffrage/projects` visible seulement si permission `chiffrage.view` et module actif.

### 3.5 Risques de régression routes existantes
- Faible : ajout de routes spécifiques, pas de modification des routes existantes.
- Risque principal : collision de préfixe avec `'/chiffrage'` / `'/chiffrage/projects/:id'` (aucune route existante en `/chiffrage` constatée). `/modules/:code` reste distinct.
- Risque nav : `AppShell` mappe les icônes/labels par code module ; ajouter clé `quoting`/`chiffrage` sans retirer l'existant.
- Risque cache : imports JS versionnés (`?v=`) à bumper dans `app-erp.js` lors du dev futur.

### 3.6 Critères de validation routage (dev futur)
- Accès `/chiffrage` connecté+autorisé => liste projets.
- Accès direct `/chiffrage/projects/123` (rechargement/F5) => fiche chargée.
- Sans `chiffrage.view` => 403.
- Module `quoting` inactif => 403 (garde front) + 403 API.
- `/quoting` (ancien placeholder) : soit redirect vers `/chiffrage`, soit placeholder conservé sans régression ; décision mineure, recommandé redirect simple.

---

## 4) Corrections à apporter au plan (synthèse)

1. **RBAC** : ajouter mapping additif `quoting.view` -> `chiffrage.view` dans le seed ; conserver `quoting.view` ; ne jamais supprimer.
2. **Sync registre** : prévoir alignement DB des champs `route_path/component_path/required_permissions/icon/order/version/is_core` pour `code='quoting'` **sans toucher status** (extension sync ou migration data additive). Sinon DB restera stale.
3. **Garde module** : garder strictement `require_module_enabled("quoting")`.
4. **Frontend** : ajouter routes `/chiffrage`, `/chiffrage/projects`, `/chiffrage/projects/:id` + handler param `route.params.id` + gestion 404.
5. **Tests ajoutés** : test seed mapping quoting->chiffrage ; test sync ne modifie pas status ; test accès direct `/chiffrage/projects/:id` ; test utilisateur avec ancien `quoting.view` conserve l'accès.

## 5) Verdict
- **RBAC** : compatible moyennant mapping additif explicite. Pas de suppression.
- **Registre/activation** : status DB préservé (vérifié). Dérive métadonnées DB à traiter explicitement.
- **Routage** : support `:id`/rechargement direct confirmé par routeur ; garde permissions+module en place. Régression faible si ajout isolé.

**Aucun développement autorisé par ce document. Attente d'autorisation explicite.**
