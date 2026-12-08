# Doublons fonctionnels — ForgeAI

Date: 2026-12-07 (audit statique initial)

## Confirmés / très probables (à valider métier)

| ID | Constat | Preuves | Risque | Action recommandée |
|---|---|---|---|---|
| F1 | Deux surfaces "publication sport" | `app/api/sport_publications.py` (`/sport/publications`, 18 routes) et `app/api/community_manager.py` expose aussi `sport_router` sur `/sport/publications` (3 routes) | P1 | Cartographier contrat API, fusionner routes sport/CM sous responsabilités claires. |
| F2 | Studio/Publisher/Story multiples parcours de création | Pages `CommunityPublisherPage.js`, `CommunityManagerStudioPage.js`, `StoryStudioPage.js`; services `publisherDraftService.js`, `storyPublishPipeline.js`, store `publisherStore.js`; backend `community_manager/studio.py`, `story_orchestrator.py`, `studio_render.py` | P1 | Définir parcours canonique (brouillon->édition->validation->planif/publication) et adapters par format. |
| F3 | Dashboards multiples non harmonisés | `DashboardPage.js` global + `SportDashboardPage.js`, `IntendanceDashboardPage.js`, `AnalyticsIntelligencePage.js`, sections dashboard dans domotique/surveillance/maintenance/etc. (à inventorier finement) | P2 | Design dashboard commun + KPI spécifiques module, données réelles uniquement. |
| F4 | Notifications/alertes dispersées | `NotificationBell` + `notificationsApi` + toasts locaux pages (`UsersPage.showToast`, `AgendaPage._toast`) + alertes métier (IT/surveillance) | P2 | Un canal toast/UI commun + centre notifications métier existant. |
| F5 | Upload/gestion médias dispersée | `PhotosPage.js`, `PublisherMediaPicker.js`, CommunityPublisherPage, `photo/*` backend, `sport_media_publish.py`, `studio_render.py` | P1 | Service média unifié (sélection/upload/preview/métadonnées/permissions). |
| F6 | Navigation modules double source | registre modules mémoire (`app/core/module_registry.py`, `app/modules/*`) + table DB `modules` + endpoint `/modules/navigation` + routes explicites `app-erp.js` + routes génériques placeholder | P1 | Source de vérité unique (DB+registre) et générateur nav/route cohérent. |
| F7 | Gestion utilisateurs/profil/admin paramètres éclatée | `UsersPage`, `UserSettingsPage`, `ProfilePage`, `admin.py`, `auth.py` | P2 | Clarifier parcours "mon compte" vs "admin utilisateurs". |
| F8 | "Modules génériques" placeholder possiblement obsolètes | `app-erp.js` `moduleRoutes` inclut `cleaning, people, studies, surveys, quoting, inventory, purchasing, suppliers, documents, reports...` pointant vers placeholder | P2 | Valider métier: conserver, masquer ou supprimer du menu/routes. |

## Hypothèses à confirmer (pas de suppression sans validation)
- Certains modules placeholder peuvent être prévus par feuille de route.
- Des endpoints "doublons" peuvent servir des clients/parcours différents (web, jobs, public tokens). Validation par usages/références avant fusion.