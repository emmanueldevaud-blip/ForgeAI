# Module Formulaires (Forms)

## Rôle
- Aucune implémentation dédiée de moteur de formulaires identifiée.

## Routes/API principales
- Aucune route `/forms` ou `/formulaires` trouvée dans `app/api/`.
- Occurrences "formulaire/form" observées seulement comme libellés/UI ou concepts génériques dans certains écrans (ex. `src/public/js/pages/LoginPage.js`, `DomotiquePage.js`), pas comme module métier.

## Services / composants clés
- Aucun service/modèle dédié `forms` trouvé dans `app/services/` ou `app/models/`.

## Dépendances
- N/A.

## Problèmes / risques / dettes
- **Module demandé absent du code**.
- Risque de besoins formulaires dispersés dans d'autres modules (maintenance, housing, admin) sans moteur commun (validation, schéma, stockage, export).

## Recommandations concrètes
1. Qualifier les cas d'usage (formulaires dynamiques ? checklists ? saisies métier fixes ?).
2. Si besoin transverse: concevoir un module forms (schéma JSON, versioning, réponses, permissions, export).
3. Sinon, documenter que les formulaires sont des écrans spécifiques par module.

## Priorité
- **P3** (écart de cadrage, pas de dette runtime constatée).

## Tests existants / manquants
- Existants: aucun.
- Manquants: à définir selon cadrage.
