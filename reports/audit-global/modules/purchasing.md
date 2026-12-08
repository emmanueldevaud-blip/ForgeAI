# Module Achats (Purchasing)

## Rôle
- Aucun module "achats/purchasing" dédié identifié (pas de commandes fournisseurs, bons de commande, réceptions).

## Routes/API principales
- Aucune route `/purchasing` ou `/achats` dans `app/api/`.
- Fonctionnalités proches/partielles :
  - Dépenses/intendance: `app/api/intendance.py` (`/intendance/expenses/*`) = suivi comptable des dépenses, pas un workflow d'achat.
  - Maintenance: `app/api/maintenance.py` gère prestataires, contrats, pièces, coûts OT (approche maintenance, pas achats transverse).

## Services / composants clés
- Proches: `app/services/intendance_expense.py`, `app/services/maintenance.py`.
- Modèles proches: `app/models/intendance_expense.py`, `app/models/maintenance.py` (Provider/Part/Contract/WorkOrderCost).

## Dépendances
- N/A module dédié. Les domaines proches dépendent de RBAC, bâtiments/sites, équipement.

## Problèmes / risques / dettes
- **Écart fonctionnel**: le besoin "achats" n'est pas couvert par un workflow dédié (demande -> devis -> commande -> réception -> facture).
- **Risque de contournement**: les équipes peuvent utiliser dépenses/maintenance pour tracer des achats, avec perte de traçabilité.
- **Données achats éclatées** entre intendance (dépenses) et maintenance (pièces/coûts/contrats).

## Recommandations concrètes
1. Définir si le périmètre cible est "achats stock/prestations" ou seulement "dépenses".
2. Si achats requis: créer un module dédié avec statuts, fournisseurs, lignes, documents, lien facture/dépense.
3. À court terme: documenter la convention d'usage (dépense intendance vs coût OT maintenance).

## Priorité
- **P3** (absence module; P2 si besoin métier confirmé).

## Tests existants / manquants
- Existants: aucun test purchasing. Tests proches: `tests/test_intendance_expense.py`, `tests/test_maintenance_*.py`.
- Manquants: workflow achats complet (si créé).
