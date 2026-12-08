# Phase 8 — Plan de recette (isolé, sans données réelles)

## Principe
Recette sur environnement isolé uniquement (DB dédiée / conteneur séparé / fixtures). Aucune recette sur données réelles, aucun secret exposé.

## Prérequis techniques (à préparer avant exécution)
- Instance ForgeAI locale isolée (copie config sans secrets prod, `.env` de test séparé non commité).
- Base MySQL/Postgres/SQLite de test vierge + migrations appliquées dans cet env uniquement.
- Comptes test par rôle: admin, gestionnaire housing, gestionnaire maintenance, utilisateur lecture seule, utilisateur sans permission.
- Jeux de données synthétiques: 3 logements, 5 occupants, 5 occupations, 2 contrats, 3 demandes, 3 OT, 2 plans préventifs, 10 photos test (dont 1 HEIC, 1 MOV), 2 événements agenda.
- Stockage média temporaire local.

## Matrice de recette

| Module | Parcours | Pré-requis | Étapes | Résultat attendu | Statut actuel |
|---|---|---|---|---|---|
| Housing | Tableau de bord | user housing.view | Ouvrir Housing > Vue d'ensemble | KPIs réels, pas d'erreur console bloquante | Partiellement testé (GET API 200) |
| Housing | Logements/occupants CRUD | housing.manage / housing.view | Créer/modifier/supprimer occupant/logement | Persistance + feedback UI | Non testé |
| Housing | Import | housing.manage_occupancies | Importer fichier valide/invalide | Analyse, preview, validation, erreurs claires | Non testé (code corrigé) |
| Housing | Planning | housing.view/manage_occupancies | Créer/modifier/supprimer occupation, filtrer | Grille à jour, pas d'erreur silencieuse | Non testé |
| Housing | Modèles e-mail | housing.manage_email_templates | Créer/modifier/preview/PJ | Sauvegarde, preview, PJ visibles | Non testé |
| Maintenance | Demandes | maintenance.view/create | Créer/éditer/filtrer | Statuts/priorités canoniques, liste OK | Partiellement testé (GET 200) |
| Maintenance | OT | maintenance.create_work_orders/manage | Créer OT depuis demande, changer statut | Transition valide, résumé cohérent | Non testé |
| Maintenance | Préventif | maintenance.manage | Créer/modifier plan | fréquence canonique, prochaine échéance | Partiellement testé (GET 200) |
| Maintenance | Prestataires | maintenance.manage_providers | CRUD prestataire | Champs backend réels sauvegardés | Partiellement testé (GET 200) |
| Maintenance | Contrats + PJ | maintenance.manage_contracts | Créer/modifier, upload/preview/delete PJ | Contrat + PJ cohérents | Partiellement testé (GET 200) |
| Photos | Import/albums/personnes/doublons | photos.access/view | Importer 10 médias, créer album, tag personne | Compteurs cohérents | Non testé |
| Photos | HEIC/MOV/pagination | photos.access | Ouvrir HEIC/MOV, scroller pages | Aperçu/lecture, pagination stable | Non testé |
| Photos | Volume 136k | dataset réel/nas test | Mesurer scroll/mémoire/réseau | Pas de freeze/OOM, requêtes paginées | Bloqué (env/dataset) |
| Agenda | Import/paramètres/synthèse | agenda.* | Importer fichier, modifier settings, consulter synthèse | Pas d'erreur silencieuse, données affichées | Non testé |
| Story Studio | Création/apercu/reprise | CM/story perms | Créer, éditer, recharger, aperçu | Brouillon repris, aperçu OK | Non testé |
| CM | Publication simulée | CM perms | Créer/préparer/planifier/simuler publish | Idempotence, aucun appel réel | Non testé |
| Dashboards | Housing/Maintenance/Photos/Intendance | perms module | Ouvrir, refresh, erreur API simulée, mobile | États loading/empty/error OK | Partiellement testé (GET 200) |

## Critères de sortie recette
- Tous parcours P0/P1 "Testé et réussi" sur env isolé.
- Aucun défaut bloquant permissions/données.
- Journal de test avec captures/logs sans secrets.
