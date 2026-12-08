# Module Inventaire (IT Assets)

## Rôle
- Inventaire du parc informatique (assets, types, statuts, attributs réseau).
- Découverte/réseau, supervision, alertes, historique, actions (wake/shutdown/RDP), détection URL de management.

## Routes/API principales
- `app/api/it_asset.py` (prefix `/it-assets`, module `it`):
  - Assets: `GET/POST/PATCH/DELETE /it-assets*`, import (`POST /it-assets/import`)
  - Alertes/observations/historique: `/it-assets/{asset_id}/observations|alerts|history`, acknowledge/resolve alert
  - Réseau: `GET/POST/PATCH/DELETE /it-assets/network-ranges*`, scan/discover/logs
  - Supervision/actions: `POST /it-assets/{asset_id}/check`, `POST /it-assets/monitor`, management URL detect/check/set, `wake`, `shutdown`, `GET /{asset_id}/rdp`

## Services / composants clés
- Backend: `app/services/it_asset.py` (CRUD, scan, monitoring, alerting, actions), `app/models/it_asset.py`.
- Frontend: `src/public/js/pages/ITAssetPage.js`.

## Dépendances
- Auth/RBAC (`it_view`, `it_update`).
- Intégrations réseau/système (scan, ping/check, Wake-on-LAN, RDP file, détection web management).
- DB pour assets, alertes, historiques, logs de découverte.

## Problèmes / risques / dettes
- **Surface à risque opérationnel**: actions `wake/shutdown/scan/discover` ont impact réel réseau/machines; nécessite contrôles stricts et audit.
- **Sécurité**: génération fichier RDP / URL management / scan réseau -> valider entrées (IP/host/URL) pour éviter SSRF/command injection selon implémentation.
- **Volume de logique** dans un seul service (`it_asset.py`) + API large.
- **Dette tests**: bons tests ciblés existants, mais couverture partielle sur actions sensibles (shutdown/wake/RDP) non visible.

## Recommandations concrètes
1. Ajouter journalisation d'audit pour actions sensibles (scan, wake, shutdown, detect management URL).
2. Tests sécurité sur validation IP/URL/hostname et permissions.
3. Rate-limit/guard sur scans/discover/monitor pour éviter surcharge réseau.
4. Séparer service en sous-composants (inventory, discovery, monitoring, remote-actions).

## Priorité
- **P1** (actions réseau/système sensibles).

## Tests existants / manquants
- Existants: `tests/test_it_asset.py`, `tests/test_it_asset_supervision.py`, `tests/test_it_web_management.py`, `tests/test_it_arp_resolver.py`, `tests/test_it_dhcp_dns_resolver.py`.
- Manquants: tests permissions API, tests wake/shutdown/RDP, tests SSRF/validation URL, tests charge scan.
