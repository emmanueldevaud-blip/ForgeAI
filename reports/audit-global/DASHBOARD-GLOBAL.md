# Dashboard global — audit & cible

Date: 2026-12-07  
Statut: **audit initial / cible définie — refonte code non réalisée dans ce lot**.

## Existant observé
- Page: `src/public/js/pages/DashboardPage.js`
- Route: `/dashboard` (module `dashboard`, auth) dans `src/public/js/app-erp.js`.
- Backend: `app/api/dashboard.py` (`GET /dashboard/widgets`, `GET /dashboard/widgets/{widget_id}`), `app/services/dashboard.py`, `app/services/dashboard_widgets.py`, modèles/config modules liés.
- Frontend service: `src/public/js/services/dashboardApi.js`.

## Constats (à valider par exécution UI)
- Le dashboard doit être vérifié pour: données réelles, états vide/erreur/chargement, pertinence KPI, actions rapides.
- Les widgets doivent être mutualisés (StatCard/ChartCard/AlertList) pour éviter duplication avec dashboards modules.

## Cible (centre de pilotage)
### Blocs obligatoires (données réelles uniquement)
1. **Synthèse globale**: utilisateurs actifs, modules actifs, alertes ouvertes, jobs/tâches en échec (si sources existent).
2. **Santé système/intégrations**: Meta/IG/FB, Garmin, NAS/stockage, OpenCode/IA, DB/jobs — état + dernière synchro + erreur.
3. **Activité récente**: dernières publications, imports médias, activités sport, opérations admin (selon audit logs disponibles).
4. **À traiter**: brouillons à valider, publications échouées, demandes maintenance, alertes IT/surveillance.
5. **Accès rapides**: Publisher, Calendrier CM, Photos, Sport, Maintenance, Admin.

## Règles
- Aucune valeur fictive.
- Chaque KPI trace sa source API.
- États `loading/empty/error` uniformes.
- Responsive: PC (grille multi-colonnes), tablette (2 colonnes), iPhone (pile verticale, actions prioritaires).