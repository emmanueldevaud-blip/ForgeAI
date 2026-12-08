# Revue modules ForgeAI (progression)

Mise à jour: 2026-12-07 (session autonome locale, sans commit/push/deploy/migration/.env)

| Module | Pages examinées | Pages corrigées | Améliorations réalisées | Doublons supprimés | Tests exécutés | Points restant à traiter |
|---|---:|---:|---|---|---|---|
| Housing | 7 | 5 | Audit read-only réalisé; bug import bloquant corrigé (`stays` alimentés après analyse + input désactivé pendant analyse); loading/erreur visibles sur HousingListPage et HousingOccupantsPage; labels shell corrigés (Ménage/Modèles d'e-mails/Paramètres); dead code backend supprimé | 2 (import dupliqué + 2 méthodes mortes service) | `py_compile` app/api/housing.py app/services/housing.py OK; `node --check` HousingPage/List/Occupants/Import OK | PlanningPage (gros/critique) à refactorer par lots; CleaningPage couplage PlanningPage; EmailTemplates init sans gestion erreur; encodage mojibake résiduel pages profondes; dashboard Housing à implémenter |
| Maintenance | 7 | 6 | Audit read-only réalisé; erreurs silencieuses -> notifyError (Calendar/Requests/WorkOrders/Providers/Preventive/Contracts); Refs: loading/erreur, double fetch supprimé, import inutilisé retiré | 0 | `node --check` pages Maintenance modifiées OK | Désalignement enums/champs front-backend (statuts/priorités/types/fréquences/références summary) à mapper avec validation; Contracts modal dupliqué/onglets/close-attachments à corriger en lot dédié; DataState non généralisé; dashboard Maintenance à implémenter |
| Intendance | 3 | 2 | IntendanceExpensesPage: try/catch + notifyError + état vide sur échec load; IntendanceDashboardPage: try/catch + notifyError | 0 | `node --check` IntendanceExpensesPage/IntendanceDashboardPage OK | IntendanceSitesPage non revue en profondeur; états loading/error visuels uniformes; dashboard existant à enrichir (données réelles) |
| Photos | 1 (scan + audit partiel) | 1 | Scan réalisé; dashboard Photos réel créé (`PhotosDashboardPage`, données listPhotos/albums/people/duplicates) + route `/photos/dashboard` ajoutée dans app-erp.js (additif) | 0 | node --check PhotosDashboardPage/app-erp.js OK | Revue UX/erreurs/empty states complète PhotosPage (fichier complexe), albums/personnes/stockage; intégration menu |
| Agenda | 4 | 1 | AgendaPage: console.error -> notifyError sur erreurs clés; scan des 4 pages | 0 | `node --check` AgendaPage OK | AgendaImportPage/Settings/Synthesis: uniformiser loading/empty/error/DataState; Settings garde erreur interne mais UX à harmoniser; dashboard Agenda à créer |
| Calendar | 2 | 2 | MaintenanceCalendarPage corrigée (notifyError); CommunityManagerCalendarPage déjà traité dans lots précédents (statuts scheduled/validated) | 0 | `node --check` MaintenanceCalendarPage OK | Harmonisation visuelle/états entre calendriers; filtres/feedback cohérents |
| Story Studio | 1 | 0 | Scan réalisé (peu de console.error, toast présent) | 0 | - | Revue UX complète (états loading/error/success), simplification flux, responsive; pas de refactor risqué sans tests ciblés |
| Community Manager | 4+ | 4+ | Q2 normalisation scheduled; Q8 idempotence/claim/lock best-effort; DataState sur Dashboard/Audit/Domotique/Sport; extraction util Publisher (`publisherUtils.js`); CommunityManagerPage erreurs silencieuses -> notifyError | 1 extraction util | `py_compile` CM backend OK; `pytest` CM 29+66+16 passés; suite CM 187 pass/1 fail (audio catalogue local); `node --check` pages CM modifiées OK; `publisherStore.test.js` 26 pass | Refactor CommunityPublisherPage par extractions supplémentaires; CommunityManagerCalendar/Publisher/StoryStudio états UI homogènes; dashboard CM à implémenter (données réelles) |

## Validation transversale exécutée
- `pytest tests/community_manager/test_lot0_creation.py tests/community_manager/test_lot1_formats.py -q` => 29 passed
- `pytest tests/community_manager/test_v3_publish.py -q` => 66 passed
- `pytest tests/community_manager/test_studio_caption_sync.py -q` => 16 passed
- `pytest tests/community_manager -q` => 187 passed, 1 failed (`test_audio_selection::test_select_track_returns_unavailable_when_no_french_eligible`, environnement catalogue/NAS local)
- `pytest tests/test_auth.py -q` => 64 passed (session précédente)
- `pytest tests/test_lifespan_shutdown.py tests/test_security_fixes.py -q` => 16 passed (session précédente)
- `node --check` sur tous fichiers JS modifiés dans cette phase

## Blocages / sujets à décision (non exécutés)
- Migration Q8 (contrainte unique jobs actifs publication) : étude/proposition prête (`reports/audit-global/Q8-IDEMPOTENCE-PUBLICATION.md`), **non exécutée**.
- Retest publication 2633 post-déploiement : nécessite environnement/prod autorisé.
- Permission Meta vidéo Facebook (`#100`) : externe Meta.
- Test audio catalogue/NAS : dépend environnement local/NAS.
