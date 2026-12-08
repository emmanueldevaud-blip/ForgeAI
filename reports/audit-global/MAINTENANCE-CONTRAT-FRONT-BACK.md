# Maintenance — mapping contrat frontend/backend (Lot 1B)

## Source de vérité
- Backend: `app/schemas/maintenance.py`, `app/services/maintenance.py`, `app/models/maintenance.py`
- Frontend: `src/public/js/pages/Maintenance*Page.js`, `src/public/js/utils/maintenanceMappings.js`

## Contrat cible (canonique)

| Domaine | Backend (canonique) | Frontend avant | Action |
|---|---|---|---|
| Statut demande | `nouvelle,a_qualifier,planifiee,en_cours,en_attente,terminee,cloturee,annulee` | EN (`open...completed/cancelled`) | Canonique + normalisation legacy affichage |
| Statut OT | `nouveau,planifie,en_cours,en_attente,termine,cloture,annule` | EN (`draft/open...`) | Canonique + normalisation legacy affichage |
| Priorité | `basse,normale,haute,urgente,critique` | `low,medium,high,critical` | Canonique + normalisation legacy |
| Type maintenance | `corrective,preventive,conditionnelle,predictive,ameliorative` | `improvement` divergent | Canonique + normalisation legacy |
| Fréquence plan | `quotidienne,hebdomadaire,mensuelle,trimestrielle,semestrielle,annuelle` | EN + `hours` | Canonique; `hours` legacy conservé en affichage brut (non proposé), décision métier requise |
| Identifiant | réponse `number` | `reference` | Front lit `number` fallback `reference` |
| Équipement | `equipment_summary.name` | `equipment.name` | Front lit summary fallback objet |
| Demandeur | `requested_by_summary.display_name` | `requested_by_user.full_name` | Front lit summary fallback |
| Responsable | `responsible_summary.display_name` | `responsible.full_name` | Front lit summary fallback |
| Contrats (champs) | `provider_id,reference,subject,start_date,end_date,renewal_date,cost,periodicity,notes,is_active` | `contract_type,annual_cost,auto_renew,description` (non backend) | Front réaligné sur champs backend réels; champs non supportés retirés du formulaire/payload |

## Contrats — analyse champ par champ
- `reference` : même sens (référence contrat). OK.
- `subject` : même sens (objet/libellé). OK.
- `provider_id/provider` : OK.
- `start_date/end_date` : OK.
- `renewal_date` : backend supporté, absent UI avant -> ajouté.
- `cost` : backend `cost` (Decimal). Frontend affichait "Coût annuel" et envoyait `annual_cost` -> corrigé vers `cost`.
- `periodicity` : backend supporté, absent UI avant -> ajouté.
- `notes` : backend supporté. Frontend utilisait `description` -> corrigé vers `notes`.
- `is_active` : OK.
- `contract_type` : **aucune colonne/champ backend** trouvé dans schema/model/API. Ancien UI l'exposait mais valeur non persistée par contrat backend. Retiré du formulaire/payload.
- `auto_renew` : **aucun champ backend** trouvé. Retiré du formulaire/payload.
- `annual_cost` : nom frontend erroné; backend attend `cost`. Corrigé.
- `description` : nom frontend erroné; backend attend `notes`. Corrigé.

## Corrections appliquées
- `src/public/js/utils/maintenanceMappings.js` : mapping canonique + legacy + helpers labels/summaries/closed.
- `MaintenanceRequestsPage.js` : statuts/priorités canoniques, number/summaries, permission création OT.
- `MaintenanceWorkOrdersPage.js` : statuts/priorités/types canoniques, number/summaries, normalisation formulaire.
- `MaintenancePreventivePage.js` : `title/frequency/frequency_value` + fréquences canoniques.
- `MaintenanceContractsPage.js` : réécriture ciblée (fichier complet) pour supprimer duplication formulaire/panneau, câbler onglets, mode lecture seule, aligner champs backend (`cost/periodicity/renewal_date/notes`), conserver pièces jointes upload/preview/suppression, corriger encodage.

## Fréquence legacy `hours`
- Présente dans l'ancien UI préventif (`Par heures`) mais absente du contrat backend (`quotidienne..annuelle`).
- Stratégie actuelle : non proposée en création; si une donnée legacy arrive, affichage brut (pas de crash). Aucune suppression de données.
- Décision métier requise : soit ajouter support backend `hours` + règle de calcul échéance, soit migrer/convertir les données existantes (hors périmètre sans autorisation).

## Tests
- `node --check` OK : mappings + Requests/WorkOrders/Preventive/Contracts.
- `node tests/frontend/maintenanceMappings.test.mjs` : **10/10 OK** (canoniques, legacy, inconnus, null/vides, labels, closed, helpers summary/number).
- `pytest tests/community_manager/test_lot0_creation.py tests/community_manager/test_lot1_formats.py tests/community_manager/test_v3_publish.py -q` : **95 passed, 7 warnings** (non-régression).

## Audit complémentaire (Lot 1C)
- **Providers** : frontend utilisait des champs non schéma backend (`code/company_name/specialties`) -> corrigé vers schéma réel (`name,contact_name,phone,email,address,contract_reference,notes,is_active`). Table/formulaire réalignés.
- **Calendar** : filtre `status=open,in_progress` invalide pour backend (enum FR) + champs `planned_start_date/name/equipment.name` non canoniques -> corrigé en lecture défensive (`planned_date`/`number`/`title`/`equipment_summary`) et mapping statuts couleurs étendu.
- **Refs** : page lecture seule, pas de contrat d'écriture; déjà fiabilisée (loading/erreur/double fetch). Non refactorée plus.
- **Endpoints/permissions** : vérifiés par inspection de code (pas de test navigateur authentifié). Permissions UI conservées (`maintenance.manage_*`/`maintenance.view`).

## Validation réelle
- **Tests automatisés backend existants Maintenance** : `pytest tests/test_maintenance_page_size.py tests/test_maintenance_providers.py tests/test_maintenance_contract_attachments.py tests/test_maintenance_writes.py tests/test_maintenance_ai_chat.py -q` => **17 passed, 1 failed**.
  - Échec: `tests/test_maintenance_ai_chat.py::test_ai_chat_sport_question_uses_sport_context` (`TypeError: fake_context() takes 2 positional arguments but 3 were given`) — semble préexistant / désaligné signature test vs code actuel, non lié aux corrections front/back contrat.
- **Tests frontend** : `node --check` OK sur pages/mapping Maintenance modifiés; `node tests/frontend/maintenanceMappings.test.mjs` => **10 OK**.
- **Non-régression CM** : **95 passed**.
- **Parcours navigateur/API authentifiés** : **NON exécutés** (pas de session de test authentifiée sûre disponible sans manipuler secrets/.env). Donc création/modification/changement statut/permissions/attachments ne sont pas validés bout-en-bout dans l'UI réelle.

## Limites / reste
- Pas de tests backend dédiés nouveaux sur endpoints maintenance (environnement DB/tests existants à cadrer). 
- Pas de validation navigateur réelle des parcours Maintenance (création/édition/filtre/changement statut) effectuée ici.
- Contracts: aligné sur schéma actuel; si métier exige `contract_type/auto_renew`, il faut évolution backend+modèle+migration (décision/autorisations requises).
- Autres pages Maintenance (Providers/Refs/Calendar) pas réalignées en profondeur sur tous champs.
