# Module RH (Ressources humaines / bénévoles)

## Rôle
- Gestion des bénévoles (profil, contact, disponibilité de base).
- Gestion des capacités, indisponibilités, types de programmes/rôles et sessions d'affectation (planning administratif).

## Routes/API principales
- `app/api/volunteer.py` (prefix `/volunteers`): CRUD bénévoles (`GET/POST/GET/{id}/PUT/DELETE`).
- `app/api/administrative.py` (prefix `/administration`, module `administration`):
  - Capacités: `/programs/capabilities*`, assignation capabilities aux bénévoles
  - Indisponibilités: `/programs/unavailabilities*`
  - Référentiels: `/programs/types`, `/programs/roles`
  - Sessions/affectations: `/programs/sessions*`, génération/validation, historique, création/màj assignments

## Services / composants clés
- Backend: `app/services/volunteer.py`, `app/services/administrative.py`.
- Modèles: `app/models/volunteer.py`, `app/models/administrative.py`.
- Frontend: `src/public/js/pages/CleaningVolunteersPage.js` (vue bénévoles), `AdministrativeProgramsPage.js`.

## Dépendances
- Auth/RBAC (`volunteer_view/manage`, `administration_view/manage`).
- Utilisé par le module cleaning (sollicitation bénévoles) et potentiellement agenda/planning.

## Problèmes / risques / dettes
- **Nom/module "RH" ambigu**: dans le code, il s'agit surtout de bénévoles + planification administrative, pas d'un module RH salarié complet.
- **Données personnelles** (nom, téléphone, email, notes) sans mention visible d'anonymisation/purge.
- **Logique de génération/validation de sessions** (administrative) complexe et peu testée visiblement.
- **Frontières dispersées**: bénévoles en `/volunteers`, planification admin en `/administration`.

## Recommandations concrètes
1. Clarifier le périmètre "RH" vs "Bénévoles/Administration" dans la doc produit.
2. Ajouter tests sur génération/validation de sessions et conflits d'indisponibilité/capacité.
3. Définir règles de conservation RGPD pour les données bénévoles.
4. Ajouter audit sur modifications d'affectations/indisponibilités.

## Priorité
- **P2**.

## Tests existants / manquants
- Existants: aucun test dédié `volunteer`/`administrative` identifié.
- Manquants: tests CRUD bénévoles, tests règles de génération planning, tests permissions, tests RGPD/suppression.
