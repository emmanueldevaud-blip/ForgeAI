# Rapport — Lot 9 (Exports & industrialisation) — livré fonctionnel

## Livré
- Exports CSV : lignes version, anomalies import, corrections import, comparaison versions, comparaison standard.
- Export XLSX : lignes version.
- Export PDF synthèse : version et projet (PDF texte simple, sans dépendance externe).
- Actions export UI : version (CSV/XLSX/PDF), projet (PDF + CSV comparaison), imports (CSV anomalies existant).
- Contrôle accès module/permissions conservé sur endpoints.

## Limites
- PDF simple (pas de mise en page avancée).
- Pas d'exports Excel multi-onglets dédiés comparaisons/standards (CSV fourni).
- Perf gros volumes non benchmarkée.
