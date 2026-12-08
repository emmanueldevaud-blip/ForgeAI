# UI Mutualisation - Plan (scan 2026-12-07)

## Base
- Scan lecture seule src/public/js (pages/components/editor/editors/services/app-erp.js).
- Comptages indicatifs: lert/confirm ~136, usages toast (	oast.*/_showToast/showToast) ~136, marqueurs modaux ~48, etch() directs ~15, formats date FR 	oLocale*('fr-FR') ~36, formats date/montant manuels ~49.

## Déjà mutualisé (à réutiliser)
- components/Toast.js (	oast.show) — adopté: Users/Roles/Permissions/Groups/Modules/Buildings/Agenda + migrations Lot A en cours (BuildingRefs, Equipment, EquipmentRefs, HousingOccupants, ITAsset).
- components/DataState.js (
enderLoadingState/Error/Empty) — créé, adoption encore limitée.
- components/Modal.js (openModal, confirmModal) — pilote CleaningVolunteersPage; ConfirmDialog.js déjà utilisé sur plusieurs CRUD.
- components/Table.js / Pagination.js / UserFilters.js.
- services/api.js (ApiClient/ApiError) = point central API.

## Duplications restantes (priorités)

### P1 - Toasts locaux restants
- CommunityPublisherPage.js (_showToast local dans 	his.element, classe publisher-toast + _showError ad hoc) — flux sensible, migrer avec prudence.
- PhotosPage.js (_toast DOM local).
- Vérifier autres variantes _toast/showToast non standard.

### P1 - confirm()/alert() natifs
- Forte concentration: HousingPlanningPage.js (37), HousingEmailTemplatesPage.js (9), PhotosPage.js (8), Maintenance* (23+ cumulés), Housing*, ITAsset, Equipment, StoryStudio, AgendaImport, AIAssistant, etc.
- Stratégie: remplacer par confirmModal/ConfirmDialog sur suppressions simples d'abord; HousingPlanningPage en dernier.

### P1 - Fetch direct hors ApiClient
- CommunityPublisherPage.js (10+ appels studio/draft/montage/analyze/render) — priorité haute mais sensible.
- AgendaPage.js (/agenda/users fetch direct).
- IntendanceExpensesPage.js export fetch direct.
- services/intendanceApi.js export raw fetch.
- editor/StudioEditorView.js fetch direct.

### P2 - États loading/empty/error manuels
- Loading manuel: Users/Roles/Groups/Permissions/Modules/Buildings/Dashboard/Login/Register/ITAsset/Equipment/CommunityManagerCalendar etc.
- Empty manuel: Table/UserTable/MainContent/Audit/Analytics/Domotique/Intendance/ITAsset.
- Erreur non uniformisée: beaucoup de catch { alert(...) } ou 	his.message = ....

### P2 - Modales ad hoc
- Modales DOM manuelles répétées: MaintenanceProviders/Requests/WorkOrders/Contracts/Preventive, HousingPlanning/Occupants/List/EmailTemplates, ITAsset, IntendanceExpenses, Equipment/EquipmentRefs, Buildings, Audit, Surveillance, Agenda (overlays custom), CommunityManager.
- Créer un helper FormModal basé sur Modal.js après stabilisation.

### P2 - Formatters dupliqués
- Dates: _formatDate/formatDateTime/formatDateShort/_formatDateFr multiples (Table/UserTable/Audit/ActiveDirectory/Photos/CM/Maintenance/Housing/Intendance...).
- Montants EUR: _money seulement IntendanceDashboard; ailleurs 	oFixed(2)+' €' / ${amount} €.
- Helpers DOM: _escape/_escapeHtml/_escapeAttr dupliqués.

## Ordre de migration sûr
1. Lot 0 (sans UI): utils/formatters.js, utils/dom.js, utils/uiError.js.
2. Lot 1: toasts locaux simples -> Toast.js (fait partiellement: admin+Equipment+EquipmentRefs+HousingOccupants+ITAsset; reste Photos/CommunityPublisher).
3. Lot 2: confirm/alert simples -> confirmModal/ConfirmDialog (hors HousingPlanningPage d'abord).
4. Lot 3: getErrorMessage/notifyError sur catches alert().
5. Lot 4: DataState sur pages admin/listes à pattern identique.
6. Lot 5: FormModal pour CRUD répétitifs Maintenance/Housing/Intendance.
7. Lot 6: fetch directs -> services ApiClient (CommunityPublisher en lot dédié sensible).
8. Lot 7: formatters dates/montants par domaine.
9. Lot 8: suppression helpers morts.

## Preuves / état Lot A
- Toast partagé ajouté (components/Toast.js) et migré sur pages admin + Agenda + Equipment/EquipmentRefs + HousingOccupants + ITAsset.
- Modal partagé ajouté (components/Modal.js) + pilote CleaningVolunteersPage.
- DataState partagé ajouté (components/DataState.js, texte FR corrigé).
- Tests backend ciblés passés; 	ests/test_auth.py 64 passed.
