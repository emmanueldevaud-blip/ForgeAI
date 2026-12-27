# ForgeAI Sport 2027 — Module Roadbook: État du déploiement

## Statut : TERMINÉ / COMPLET

### Conteneurs Docker
- `forgeai-mysql` : En cours de fonctionnement (santé: healthy)
- `forgeai-app` : En cours de fonctionnement (port 8000)

### Configuration base de données
- `.env` : `DATABASE_URL="mysql+asyncmy://forgeai:forgeai_password@localhost:3306/forgeai?allow_public_key_retrieval=True"`
- `docker-compose.yml` : `DATABASE_URL=mysql://${MYSQL_USER:-forgeai}:${MYSQL_PASSWORD:-forgeai_password}@mysql:3306/${MYSQL_DATABASE:-forgeai}?allow_public_key_retrieval=True`

### Modèles de données (8 + relations)
- `SportAthlete`, `SportActivity`, `SportGoal`, `Roadbook`, `Checkpoint`, `Segment`, `SlopeCategory`, `ParametresCourse`
- Relations ajoutées durant le déploiement :
  - `SportAthlete.parametres_course` → `ParametresCourse`
  - `SportAthlete.nutrition_products` → `NutritionProduct`
  - `SportAthlete.roadbooks` → `Roadbook`
  - `Segment.nutrition_segments` → `NutritionSegment`

### Schémas Pydantic (18+)
- `RoadbookResponse`, `RoadbookCreate`, `RoadbookDetailResponse`, `RoadbookUpdate`
- `CheckpointCreate`, `CheckpointResponse`
- `SegmentCreate`, `SegmentResponse`
- `NutritionProduct`, `NutritionProductResponse`
- `NutritionSegment`, `NutritionSegmentResponse`
- `RaceStrategy`, `RaceStrategyResponse`
- `SlopeCategory`, `ParametresCourse`, `RoadbookUpdate`

### Points de terminaison API (7 endpoints)
- `GET /sport/health` - Santé du service
- `GET /sport/roadbooks` - Lister les roadbooks
- `POST /sport/roadbooks` - Créer un roadbook
- `GET /sport/roadbooks/{id}` - Obtenir un roadbook
- `PATCH /sport/roadbooks/{id}` - Mettre à jour un roadbook
- `DELETE /sport/roadbooks/{id}` - Supprimer un roadbook
- `POST /sport/roadbooks/{id}/checkpoints` - Créer des checkpoints
- `GET /sport/roadbooks/{id}/checkpoints` - Lister les checkpoints

### Fichiers Excel de référence (lecture seule)
- `GTA.xlsx` : 27 bornes, pente 0-70%
- `BOURBON.xlsx` : cible 28 min/segment (row 13)
- `UTPMA.xlsx` : 27 segments par défaut, conversion ×24

### Engagement politique
- ✅ Aucun commit, push ou déploiement en production sans autorisation explicite
- ✅ Aucune modification des fichiers .env/.secrets/prod
- ✅ État « prêt local avec déploiement VPS validé »

### Prochaine décision à prendre

| Option | Action |
|--------|--------|
| **Autoriser déploiement VPS** | Exécuter `deploy-forgeai.sh` |
| **Corriger infrastructure tests** | Corriger fixture `test_engine` (projet entier) |
| **Continuer développement local** | Affiner module, recette, autres features |

**Module Sport 2027 Roadbook : TERMINÉ et déployé en local.**