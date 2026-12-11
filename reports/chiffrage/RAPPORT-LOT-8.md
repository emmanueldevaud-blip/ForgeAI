# Rapport — Lot 8 (Ratios & Articles) — livré fonctionnel avec garde-fous

## Livré
- Tables `chiffrage_ratio_references` / `chiffrage_article_references` (migration 0005) + `chiffrage_reference_matches` (migration 0006).
- Import XLSX références adapté aux structures réelles observées (`Ratios`, `Articles`, en-têtes réelles, colonnes territoire PU-*) avec contrôles best-effort, avertissements, remplacement source optionnel.
- API consultation/recherche ratios/articles.
- UI Références (`/chiffrage/references`) : import + recherche/listing.
- Rapprochement L5 : suggestions déterministes (code exact prioritaire, fallback libellé prudent), raisons, confiance, signalement ambiguïté, confirmation explicite, rejet, annulation/réversion contrôlée.
- Aucune application automatique ; aucune modification des valeurs sources importées ; traçabilité statuts/auteur/dates.

## Limites
- Heuristique déterministe (pas IA) ; cas ambigus nécessitent validation utilisateur.
- Validation sur classeur FRA10143 réel par test automatisé d'import + tests workflow ; pas de validation GUI navigateur.
