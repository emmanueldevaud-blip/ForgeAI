# Q8 - Idempotence publication (étude / proposition)

## Contexte
- Risque: double clic / retry / multi-instance peut enfiler plusieurs jobs `community_publish` pour la même publication.
- Contraintes: pas de migration exécutée sans autorisation explicite; pas de modif destructive; compat MySQL (prod cible) + SQLite (tests) souhaitable.

## État actuel (code)
- `app/api/community_manager.py` `publish_draft`: dédup applicative sur jobs `pending/running` même `publication_id` + verrou best-effort `SELECT ... FOR UPDATE` (fallback rollback si non supporté/mock).
- `app/api/community_manager.py` `publish_story_draft`: dédup applicative sur jobs actifs même `draft_id/kind` + verrou best-effort.
- `app/core/background_tasks.py` `_cm_publish_loop`: claim atomique `UPDATE ... WHERE status IN ('validated','scheduled') AND shared_at IS NULL` avant enqueue; puis dédup applicative jobs actifs par `publication_id`.
- `app/services/photo/jobs.py`: `enqueue_job_unique` existe mais uniquement pour `(type, photo_id)`.

## Limite restante
- Fenêtre de course entre check et insert job (process distincts) tant qu'il n'y a pas de contrainte DB.
- Verrou `FOR UPDATE` aide sur moteurs le supportant, mais pas une garantie cross-db complète.

## Options comparées

### Option A (recommandée, MySQL+SQLite)
Ajouter une contrainte logique via colonnes générées sur `photo_jobs`:
- `publication_id_ref` INT GENERATED ALWAYS AS (JSON_UNQUOTE(JSON_EXTRACT(payload_json, '$.publication_id'))) STORED NULL
- `is_active` TINYINT(1) GENERATED ALWAYS AS (CASE WHEN status IN ('pending','running') THEN 1 ELSE NULL END) STORED NULL
- index unique `(type, publication_id_ref, is_active)`

Pourquoi:
- MySQL/InnoDB autorise plusieurs NULL dans un index unique => seules les lignes actives (`is_active=1`) sont contraintes.
- SQLite supporte aussi colonnes générées STORED et index unique (à valider version test); alternative SQLite: partial unique index.

Migration prudente:
1. Ajouter colonnes nullable/générées.
2. Backfill/validation (aucune suppression).
3. Créer index unique.
4. Adapter `enqueue_job` pour intercepter l'erreur d'intégrité et retourner le job actif existant (idempotence propre).

### Option B (Postgres-like, non portable MySQL)
Partial unique index sur expression JSON.
- Bloquant: MySQL ne supporte pas les index partiels.

### Option C (table de verrou publication_jobs)
Table dédiée `publication_publish_locks(publication_id PK, job_id, status, created_at)`.
- Plus portable, mais ajoute complexité applicative et nettoyage.

## Tests à préparer (avant exécution migration)
- Test concurrence simulée: deux enqueue publication identique => 1 job actif créé, second retourne existant.
- Test Story multi-slides: doublon même `(draft_id, slide_index, platform, kind)` bloqué.
- Test retry après job `failed/done`: nouvel enqueue autorisé.
- Test compat SQLite/MySQL (au moins SQLAlchemy compile + intégration sur DB CI utilisée).

## Risques
- Migration sur JSON généré dépend du dialecte/versions.
- Payload non normalisé (publication_id string/int).
- Changement de statut job hors transaction applicative.
- Nécessite validation propriétaire avant toute migration.

## Décision technique proposée (à valider)
- Implémenter Option A avec migration Alembic **préparée mais non exécutée**.
- Ajouter gestion `IntegrityError` dans `enqueue_job`/service pour retourner job actif existant.
- Ne pas exécuter en prod sans autorisation explicite.
