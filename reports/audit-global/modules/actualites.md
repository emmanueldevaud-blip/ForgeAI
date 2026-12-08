# Module Actualités

## Rôle
- Aucune implémentation dédiée "actualités/news" identifiée dans le code audité.

## Routes/API principales
- Aucune route `/actualites` ou `/news` trouvée dans `app/api/`.
- Fonctionnalités proches (non équivalentes) :
  - Publications/social: `app/api/community_manager.py`, `app/api/sport_publications.py`.
  - Photos/Souvenirs: `app/api/photos.py` (`GET /photos/souvenirs`) et `src/public/js/pages/SouvenirsPage.js`.

## Services / composants clés
- Aucun service/modèle dédié `actualites` trouvé.
- Composants proches: `app/services/community_manager/*`, `app/services/photo/*`, `app/models/photo.py`.

## Dépendances
- N/A (module absent). Les proxys éventuels dépendent des modules community manager / photos.

## Problèmes / risques / dettes
- **Module demandé mais non implémenté** (écart cadrage/attendu produit).
- **Risque de confusion**: "Souvenirs" ou "Publications" peuvent être pris pour des actualités sans répondre au besoin (workflow éditorial/news interne).

## Recommandations concrètes
1. Clarifier le besoin métier "Actualités" (flux interne, annonces, articles, lien avec publications sociales ?).
2. Si besoin réel: créer module dédié (`app/api/actualites.py`, service, modèle, page UI, permissions, migration).
3. Si non besoin: retirer du backlog module pour éviter la dette de cadrage.

## Priorité
- **P3** (absence de code, à arbitrer produit).

## Tests existants / manquants
- Existants: aucun.
- Manquants: tout (si module créé) : modèle, API CRUD, permissions, UI, audit.
