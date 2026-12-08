# Fonctionnalités obsolètes / à arbitrer

Date: 2026-12-07 (audit statique initial — aucune suppression effectuée)

## Candidats (validation propriétaire requise)

| ID | Élément | Preuve | Statut | Recommandation |
|---|---|---|---|---|
| O1 | Routes/modules placeholder génériques | `app-erp.js` `moduleRoutes` inclut `cleaning, people, studies, surveys, quoting, inventory, purchasing, suppliers, documents, reports` -> `ModulePlaceholder` | À confirmer | Si non utilisés: masquer du menu/routes; si roadmap: marquer "Bientôt" explicitement. |
| O2 | Recherche globale header non branchée | `AppShell._handleSearch()` fait `console.log` | Confirmé technique | Soit implémenter (recherche modules/pages/entités), soit retirer UI jusqu'à dispo. |
| O3 | Duplication nav `Sidebar`/`MobileSidebar`/`NavItem` | 3 implémentations/maps icônes | Confirmé dette | Obsolescence d'une implémentation après mutualisation. |
| O4 | Scripts E2E racine non standardisés | `e2e_music_workflow.mjs`, `e2e_step_restore.mjs` à la racine, hors npm scripts | À confirmer | Intégrer dans dossier e2e officiel ou archiver. |
| O5 | `app/test_volume_mount.txt` / artefacts locaux divers | observés en historique/notes précédentes (vérifier présence actuelle avant action) | À confirmer | Nettoyage seulement après inventaire et accord. |
| O6 | Endpoints/chemins legacy publication/story | coexistence studio/publisher/story/CM (à valider par références) | À confirmer | Déprécier via compatibilité puis retirer après fenêtre. |

## Règle
Aucune suppression de fonctionnalité métier sans validation explicite propriétaire et preuve de remplacement.