# Module Nettoyage (Cleaning)

## Rôle
- Planification et suivi des nettoyages liés aux hébergements.
- Sollicitation/confirmation de bénévoles pour les sessions de nettoyage.

## Routes/API principales
- `app/api/housing.py` (section cleanings, prefix `/housing`, module `hebergement`):
  - `GET/POST /housing/cleanings`, `GET/PATCH/DELETE /housing/cleanings/{cleaning_id}`
  - `POST /housing/cleanings/{cleaning_id}/cancel`
  - `POST /housing/cleanings/{cleaning_id}/volunteer-request`
  - `POST /housing/cleanings/{cleaning_id}/confirm-volunteers`
  - Public: `GET /housing/public/cleaning-invitations/{response_token}`
- Liens connexes: gestion bénévoles (`/volunteers/*` dans `app/api/volunteer.py`), disponibilités admin dans `app/api/administrative.py`.

## Services / composants clés
- Backend: `app/services/housing.py` (logique cleaning incluse), `app/services/volunteer.py`, `app/services/notification.py` (envoi sollicitations/emails).
- Modèles: `app/models/housing.py` (cleaning), `app/models/volunteer.py`.
- Frontend: `src/public/js/pages/HousingCleaningPage.js`, `src/public/js/pages/CleaningVolunteersPage.js`.

## Dépendances
- Module hébergement/bâtiments (logement, planning).
- Bénévoles (modèle volunteer) et emails/templates/SMTP.
- Endpoint public tokenisé pour réponse invitation (sécurité par token).

## Problèmes / risques / dettes
- **Module non isolé**: cleaning est embarqué dans `housing` API/service (frontière floue, difficile à tester/sécuriser séparément).
- **Lien public tokenisé**: endpoint public de réponse invitation -> dépend de la robustesse du token (expiration, usage unique, fuite logs).
- **Pas de tests dédiés visibles** pour workflow cleaning/volunteer.
- **Orchestration email + statut**: risque d'incohérence si envoi partiel / confirmation concurrente.

## Recommandations concrètes
1. Extraire un sous-domaine `cleaning` (service/routeur) ou au minimum des tests ciblés.
2. Vérifier propriétés du token invitation (TTL, signature, invalidation après réponse).
3. Ajouter tests de workflow: création -> demande bénévoles -> réponse publique -> confirmation.
4. Journaliser les changements de statut cleaning et envois de sollicitation.

## Priorité
- **P2** (opérationnel, exposition publique limitée mais réelle).

## Tests existants / manquants
- Existants: aucun test dédié cleaning identifié.
- Manquants: tests API/service cleaning, tests token public, tests concurrence confirmation, tests emails.
