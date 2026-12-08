# Dashboards modules — audit & cible

Date: 2026-12-07  
Statut: **inventaire initial / cible — implémentation non réalisée dans ce lot**.

## Inventaire (pages dashboard existantes détectées)
- Global: `DashboardPage.js`
- Sport: `SportDashboardPage.js`
- Intendance: `IntendanceDashboardPage.js`
- Analytics/Community: `AnalyticsIntelligencePage.js` (à qualifier: dashboard analytique)

## Modules devant disposer d'un dashboard (cible)
> À créer/adapter selon données réellement disponibles. Ne pas afficher de KPI fictifs.

| Module | KPIs/sections cibles (si données disponibles) | Sources probables |
|---|---|---|
| Photos/Médias | nb photos/vidéos, stockage utilisé, imports/scans en cours, albums/souvenirs, erreurs scan/job, doublons | `photos` API/services, `photo/jobs` |
| Community Manager | brouillons, planifiées, publiées, échecs, calendrier proche, performances Meta | `community-manager`, `meta_analytics` |
| Publisher/Studio | brouillons par format, rendus en cours/échoués, prêts à publier | studio/story/publish jobs |
| Sport/Garmin | activités récentes, sync Garmin, santé, objectifs, publications sportives | `sport*`, `garmin` |
| Hébergement | occupations, arrivées/départs, nettoyage, indisponibilités, alertes | `housing*` |
| Maintenance | demandes ouvertes, OT en cours, préventif, contrats à échéance | `maintenance*` |
| Intendance | dépenses période, catégories, anomalies import, comptes/cartes | `intendance*` (existant) |
| IT/Parc | actifs, alertes, disponibilité, dernières découvertes/scans | `it-assets` |
| Domotique/Surveillance | appareils en ligne, capteurs, événements/captures, alertes mouvement | `domotique`, `surveillance` |
| Agenda | prochains créneaux, présences, conflits/imports | `agenda` |
| Administration | utilisateurs/groupes/rôles, modules actifs, audit récent, intégrations | `admin`, `modules`, `audit` |

## Architecture mutualisée
- Composants communs: `StatCard`, `ChartCard`, `DataTable`, `FilterBar`, `PeriodSelector`, `RefreshButton`, `Loading/Empty/Error`.
- Contrat endpoint dashboard module: résumé + séries temporelles + alertes + actions rapides.
- Chaque module garde ses requêtes/agrégats spécifiques derrière le contrat commun.

## Prochain lot recommandé
1. Définir contrat `dashboard widget` commun.
2. Refonte `DashboardPage` (global).
3. Pilote module: Community Manager (données déjà riches) puis Photos/Sport.