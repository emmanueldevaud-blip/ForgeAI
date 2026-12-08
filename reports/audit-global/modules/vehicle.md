# Module Véhicules

## Rôle
- Aucun module véhicule implémenté dans le code source audité.

## Routes/API principales
- Aucune route `/vehicle`, `/vehicles`, `/vehicule` trouvée dans `app/api/`.

## Services / composants clés
- Aucun service/modèle dédié véhicule trouvé dans `app/services/`, `app/models/`.
- Recherche code (termes `vehicule/vehicle/voiture`) sur `app/api`, `app/services`, `app/models`, `src/public/js/pages` : aucune occurrence pertinente.

## Dépendances
- N/A.

## Problèmes / risques / dettes
- **Module demandé absent**. Si un besoin existe (flotte, réservations, entretien, kilométrage), il n'est pas couvert.
- Risque potentiel de suivi véhicules dans Excel/outils externes sans traçabilité applicative.

## Recommandations concrètes
1. Confirmer le besoin métier (inventaire véhicules, planning, maintenance, assurances, coûts).
2. Si besoin confirmé: créer module dédié (modèle véhicule, contrats/assurances, affectations, maintenance, coûts) avec RBAC.
3. Réutiliser les patterns existants (maintenance/equipment/intendance) pour accélérer.

## Priorité
- **P3** (absent; devient P2 si besoin métier avéré).

## Tests existants / manquants
- Existants: aucun.
- Manquants: tout (si module créé).
