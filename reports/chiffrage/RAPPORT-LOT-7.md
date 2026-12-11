# Rapport — Lot 7 (Analyse analytique) — livré fonctionnel

## Livré
- Endpoint analytics projet enrichi : baseline/courante, indicateurs, delta baseline, alertes, répartition phase/option, Area, Element, Subelement, top contributeurs, synthèse comparaison standards.
- Dashboard analytique dédié frontend (`/chiffrage/analyse`, `ChiffrageAnalyticsPage.js`).
- Résolution explicite anomalies import (conserve source, marque manuel) + audit dédié `chiffrage_import_correction_audits` (auteur, date, valeur source/corrigée, motif, anomalie, ligne).
- Endpoint listing corrections + export CSV corrections.

## Limites
- Heatmap visuelle = sévérité/couleurs et tableaux (pas de graphique canvas avancé).
- Ventilation phase/option basée sur lignes L5 matérialisées (pas table agrégat dédiée séparée).
