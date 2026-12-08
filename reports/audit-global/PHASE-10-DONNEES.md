# Phase 10 — Données de recette

## Principes
- Données fictives uniquement. Aucun secret réel. Aucune donnée NAS/prod.

## Comptes créés (exécuté)
| Compte | Rôle app | RBAC demandé | Mot de passe (fictif recette) | Statut |
|---|---|---|---|---|
| recette_admin | admin | admin | Recette!Admin2026 | créé |
| recette_housing | user | housing_manager | Recette!Housing2026 | créé |
| recette_maintenance | user | maintenance_manager | Recette!Maint2026 | créé |
| recette_readonly | user | (aucun) | Recette!Read2026 | créé |
| recette_noaccess | user | (aucun) | Recette!NoAccess2026 | créé |

## Données métier synthétiques (réelles, créées via API)
- Buildings: site "Site Recette" (id 1), bâtiment "Bâtiment Recette" (id 1), room "Bureau 101" (id 1), room type "Bureau" (id 1).
- Housing: logement (id 1, room 101), occupant Alice Recette (id 1), template email "Template Recette" (id 1). Occupation: tentative 422 (payload à ajuster).
- Maintenance: prestataire "Prestataire Recette" (id 1), demande "Fuite robinet recette" (id 1), OT (id 1), contrat "CTR-RECETTE-001" (id 1).
- Intendance: site "Site Recette" (id 1), catégorie "Alimentation Recette" (id 1).
- Agenda: présence non créée (409 règle métier "Local requis pour une présence sur site").
- Photos/Story/CM: aucun média/brouillon créé (pas de fichier média synthétique injecté).

## Limites
- Dataset minimal (1 enregistrement par entité principale). Suffisant pour smoke, insuffisant pour recette fonctionnelle complète.
- Pas de photos HEIC/MOV, pas d'import agenda CSV, pas de brouillon Story/CM.
