# Module Assistant IA

## Rôle
- Assistant conversationnel IA côté utilisateur (chat, historique conversations).
- Routage/provider IA configurable (gateway) et exposition d'options de modèles.
- Inclut aussi des capacités IA connexes dans l'app (agents dev/sport) mais le module "assistant" est centré sur `/ai`.

## Routes/API principales
- `app/api/ai.py` (prefix `/ai`, permission `ai_chat_access` / `admin.access` selon endpoint):
  - `POST /ai/chat` -> chat
  - `GET /ai/conversations` / `GET /ai/conversations/{conversation_id}` / `DELETE /ai/conversations/{conversation_id}`
  - `GET /ai/options` -> options/modèles disponibles
- `app/api/admin.py` (`settings_router`, prefix `/admin/settings`) expose aussi la configuration IA/SMTP/Meta (imports `AiSettings*`, `ai_gateway`) pour administration.
- Routes IA connexes (hors assistant utilisateur): `app/api/development.py` (`/development/status|commit|deploy`), agent dev en `app/services/development_agent/*`, agent sport en `app/services/sport_agent/*`.

## Services / composants clés
- Backend: `app/services/ai_gateway/gateway.py` (+ `config_store.py`, `providers.py`, `model_router.py` via `app/services/ai/model_router.py`, `tool_protocol.py`, `stats.py`, `errors.py`).
- Agents/outillage: `app/services/development_agent/*` (orchestrateur, tools git/reading/production), `app/services/sport_agent/*`.
- Frontend: `src/public/js/pages/AIAssistantPage.js`, `AiSettingsPage.js`.

## Dépendances
- Auth/RBAC (`ai_chat_access`, `admin.access`).
- Configuration admin stockée en DB (ModuleConfig administration) + secrets.
- Providers LLM externes (selon config gateway/provider).

## Problèmes / risques / dettes
- **Périmètre IA dispersé**: gateway, assistant, agent dev, agent sport, réglages admin -> frontières fonctionnelles floues.
- **Configuration sensible**: clés/provider/modeles en settings admin; risques de mauvaise config ou fuite de secrets si logs trop verbeux.
- **Couplage fort au gateway**: erreurs provider/modèle (latence, quota, format) impactent directement l'UX chat.
- **Traçabilité limitée visible**: conversations/options exposées, mais pas de mention explicite de politique de rétention/PII côté module.

## Recommandations concrètes
1. Définir une politique de rétention des conversations IA et purge automatique.
2. Ajouter garde-fous de quota/timeout et messages d'erreur normalisés côté gateway.
3. Séparer clairement "Assistant utilisateur" vs "Agents système" dans la doc et les permissions.
4. Journaliser les appels IA sensibles (modèle, coût/latence, statut) sans stocker de secrets.

## Priorité
- **P1** (exposition à services externes + données potentiellement sensibles).

## Tests existants / manquants
- Existants: `tests/test_ai_gateway.py`, `tests/test_admin_ai_settings.py`, `tests/test_model_cascade.py`, `tests/test_opencode_provider.py`, `tests/test_development_agent.py`, `tests/test_development_api.py`.
- Manquants: tests API `/ai/chat` bout-en-bout (stream/erreurs provider), tests permissions conversations, tests de rétention/suppression données.
