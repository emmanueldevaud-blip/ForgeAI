# Rapport — Lot 6 (Standards de coûts)

**Date** : 2026-12-11  
**Branche/HEAD** : `master` / `64c3e9e8` (inchangé)

## Périmètre livré
- Modèle additif : `chiffrage_standard_cost_sets` + `chiffrage_standard_cost_lines` (migration `20261211_0005`, non appliquée).
- API : `GET/POST /chiffrage/standards`, `GET /chiffrage/standards/{id}`, `GET /chiffrage/versions/{version_id}/compare-standard/{standard_id}?level=`.
- Comparaison version vs standard (L4 par défaut) : attendu = montant standard * dénominateur projet (unité), écart €, écart %, sévérité 5/15%.
- Unités supportées : `m2_batiment`, `m2_plancher`, `m2_habitable`, `logement`, `place`, `forfait`, `unite`.
- UI : page `#/chiffrage/standards` (liste, création standard + lignes, détail, comparaison à une version).

## Règles / garde-fous
- Typologie standard doit correspondre au projet ; devise doit correspondre ; unité/périmètre/dénominateur doivent être disponibles.
- Incompatibilité/manque => comparaison non comparable + raison explicite (pas de 0 inventé).
- Seuils 5/15% appliqués à la sévérité, sans modifier les montants.
- Historique préservé par versions de standard (`version_label`, dates, actif).

## Fichiers
- `app/models/chiffrage.py` (modèles standards/références)
- `app/services/chiffrage_standards.py`
- `app/api/chiffrage.py`
- `src/public/js/services/chiffrageApi.js`
- `src/public/js/pages/ChiffrageStandardsPage.js`
- `src/public/js/app-erp.js`
- `app/modules/__init__.py`
- `alembic/versions/20261211_0005_chiffrage_standards_refs.py`
- `tests/test_chiffrage_lot6.py`

## Tests
- `pytest tests/test_chiffrage_lot6.py -q` => **3 passed, 6 warnings**.
- Non-régression chiffrage 0-6 => **29 passed, 10 warnings**.

## Limites
- Pas de workflow d’édition/suppression standard avancé (création + consultation + comparaison livrées).
- Pas d’historisation fine des “références utilisées” par version au-delà des métadonnées standard (à compléter si besoin).
- Pas d’export PDF/XLSX dédié standards.
