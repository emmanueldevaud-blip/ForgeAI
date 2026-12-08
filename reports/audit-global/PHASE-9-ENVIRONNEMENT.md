# Phase 9 — Environnement de recette isolé (étude)

## Objectif
Permettre une recette fonctionnelle réaliste sans toucher aux données réelles, au NAS réel, à Meta réel, ni aux secrets/prod.

## Contraintes respectées
- Aucune modification de `.env` existant.
- Aucune création de base/infra en prod.
- Aucune connexion NAS réel / Meta réel / publication réelle.

## Option recommandée (la plus sûre)
**Stack Docker isolée "recette"** avec DB dédiée + volume média dédié + config de test dédiée.

### Fichiers à créer (nouveaux, isolés, non utilisés par prod)
- `docker-compose.recette.yml` (nouveau, séparé) : services `app-recette` + `db-recette` + volume `photos-recette`.
- `.env.recette.example` (sans secrets réels) : variables minimales, `APP_ENV=recette`, DB dédiée, `PHOTO_STORAGE_BACKEND=local`, dossier média temporaire.
- `scripts/seed_recette.py` (optionnel) : insère données synthétiques via API/DB de recette.

> À ne pas appliquer/brancher sur la prod. À valider avant création.

## Base de données
- Nom dédié: `forgeai_recette` (ou sqlite fichier dédié pour smoke local).
- Jamais la base prod/dev réelle.
- Migrations: `alembic upgrade head` uniquement sur DB recette après backup/snapshot de cette DB.
- Reset recette uniquement sur DB recette.

## Comptes / rôles (fictifs)
- `recette_admin` (admin + tous modules)
- `recette_housing_manager` (housing.view/manage/manage_occupancies/manage_email_templates)
- `recette_maintenance_manager` (maintenance.*)
- `recette_photos_user` (photos.view/access)
- `recette_cm_user` (community manager)
- `recette_readonly` (view only)
- `recette_no_access` (aucun module sensible) pour tests 403.

Mots de passe: générés localement au moment de la recette, non stockés en clair dans le dépôt.

## Données synthétiques
- Housing: 3 logements, 5 occupants, 6 occupations (passée/en cours/future), 2 templates email.
- Maintenance: 3 demandes, 3 OT (nouveau/en cours/clôturé), 2 plans préventifs, 2 prestataires, 2 contrats, 1 PJ PDF factice.
- Intendance: 5 dépenses.
- Agenda: 5 événements, 1 import CSV fictif.
- Story Studio/CM: 2 brouillons story, 1 publication planifiée simulée.
- Photos: 20 fichiers test (jpg/png/webp + 1 HEIC + 1 MOV si disponibles) dans stockage temporaire; pas de NAS réel.

## Stockage fichiers
- Dossier local temporaire dédié (ex: volume docker `forgeai_recette_photos` ou `D:\ForgeAI\data\recette-photos` hors prod).
- Aucun accès au NAS réel.

## Paramètres d'exécution
- `PHOTO_STORAGE_BACKEND=local`
- Désactiver envois réels Meta/mail (mock/sandbox ou flags)
- Logs dans dossier recette

## Prérequis / limites
- Nécessite autorisation pour créer les fichiers docker/env de recette (nouveaux, isolés).
- Nécessite Docker Desktop fonctionnel.
- Sans ces fichiers, la recette authentifiée complète reste bloquée.
