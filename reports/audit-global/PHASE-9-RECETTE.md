# Phase 9 — Plan de recette fonctionnelle exécutable

## Statut
Plan prêt. **Exécution UI non réalisée** (pas de session authentifiée sûre / pas d'env recette isolé créé).

## Règles
- Données fictives uniquement.
- Pas d'appel Meta réel, pas de NAS réel, pas de prod.
- Noter pour chaque cas: résultat réel + preuve (capture/log) sans secrets.

## Scénarios prioritaires

### Housing
| ID | Rôle | Prérequis | Étapes | Résultat attendu |
|---|---|---|---|---|
| H1 | housing_manager | logement/occupant fictifs | Ouvrir dashboard Housing | KPIs cohérents, pas d'erreur UI |
| H2 | housing_manager | — | Créer/modifier/supprimer logement | CRUD OK, liste rafraîchie |
| H3 | housing_manager | logement existant | Créer/modifier occupant | Données persistées |
| H4 | housing_manager | fichier import test | Importer > analyser > valider | stays détectés, validation OK/erreurs claires |
| H5 | housing_manager | occupants/logements | Créer/modifier/supprimer occupation planning + filtres | Planning à jour, pas d'erreur silencieuse |
| H6 | admin | — | Créer/modifier template email + aperçu + PJ | Sauvegarde/preview/PJ OK |

### Maintenance
| ID | Rôle | Étapes | Résultat attendu |
|---|---|---|---|
| M1 | maintenance_manager | Créer demande | Demande visible, statut/priorité corrects |
| M2 | maintenance_manager | Créer OT depuis demande, changer statut | Transition valide, résumé cohérent |
| M3 | maintenance_manager | Créer plan préventif | Fréquence canonique, échéance calculée |
| M4 | maintenance_manager | CRUD prestataire | Champs backend réels persistés |
| M5 | maintenance_manager | CRUD contrat + upload/preview/delete PJ | PJ et contrat cohérents |
| M6 | readonly | Accès pages maintenance | Lecture seule/403 selon permission |

### Photos
| ID | Rôle | Étapes | Résultat attendu |
|---|---|---|---|
| P1 | photos_user | Importer 10 médias test | Miniatures/listing OK |
| P2 | photos_user | Albums/personnes/doublons | Compteurs cohérents |
| P3 | photos_user | Ouvrir HEIC/MOV | Aperçu/lecture selon support navigateur |
| P4 | photos_user | Pagination + scroll long | Pas de requêtes massives inutiles, pas de freeze |
| P5 | photos_user | Volume 136k (si dataset autorisé) | Mesure mémoire/DOM/réseau; pas d'OOM |

### Agenda / Story Studio
| ID | Rôle | Étapes | Résultat attendu |
|---|---|---|---|
| A1 | agenda_user | Import CSV fictif | Lignes importées, erreurs explicites |
| A2 | agenda_user | Modifier paramètres + synthèse | Sauvegarde/rechargement OK |
| S1 | cm_user | Créer/modifier story, recharger | Brouillon repris |
| S2 | cm_user | Aperçu média manquant | Erreur visible (toast), pas console-only |

### Community Manager
| ID | Rôle | Étapes | Résultat attendu |
|---|---|---|---|
| C1 | cm_user | Créer publication brouillon | Brouillon créé |
| C2 | cm_user | Préparer/aperçu/planifier | Statut scheduled cohérent |
| C3 | cm_user | Simuler publication (mock) | Idempotence: pas de doublon |
| C4 | cm_user | Relance/état job | Statuts cohérents |

### Dashboards
| ID | Rôle | Étapes | Résultat attendu |
|---|---|---|---|
| D1 | housing/maintenance/photos/intendance users | Ouvrir dashboards | Données réelles, loading/empty/error OK |
| D2 | no_access | Accès direct URL | 403/redirect propre |
| D3 | mobile viewport | Navigation + retour arrière | Layout utilisable |

## Contrôles de non-régression à exécuter
- CM ciblé: `test_lot0_creation`, `test_lot1_formats`, `test_v3_publish`, `test_studio_caption_sync`.
- Maintenance: `test_maintenance_page_size/providers/contract_attachments/writes` + `test_maintenance_ai_chat.py`.
- Auth: `test_auth.py`.
- Front: `node --check` fichiers modifiés + `tests/frontend/maintenanceMappings.test.mjs`.
