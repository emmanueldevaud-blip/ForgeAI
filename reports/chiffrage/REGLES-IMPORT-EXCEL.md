# Règles d'import Excel — Module CHIFFRAGE (Version définitive)

## 1. Principes
- Import = **staging puis validation explicite**. Aucune intégration silencieuse.
- Le fichier source est une pièce de preuve : il est conservé.
- Les données importées ne remplacent jamais automatiquement une version existante.
- Les anomalies sont signalées, jamais masquées.

## 2. Périmètre de lecture (détection)
| Élément | Règle |
|---|---|
| Fichier accepté | `.xlsx` (MVP). |
| Feuille de chiffrage cible | `Budget Details` contenant la table Excel `Tab_Chiffrage` (plage attendue A1:AG865, structure variable tolérée si colonnes clés présentes). |
| Feuilles contexte lues | `Résumé` (projet/territoire/planning/options), `Informations` (paramètres calcul), `Data` (nomenclature), `Project Dimensions` (surfaces/projections) — lecture informative/paramètres. |
| Feuilles référentiels (MVP) | `Ratios`, `Articles` : **non importées en base au MVP** ; peuvent être lues en contrôle de cohérence uniquement (phase ultérieure Lot 8). |
| Feuilles exclues du budget | `Budget Summary`, `Budget Details - Explications`, `Informations - Explications` et toute feuille gabarit/explicative (`*-Explications`) : **jamais intégrées comme données budget**. |

**Contrôle bloquant** : si `Tab_Chiffrage` / feuille cible introuvable => import refusé avec diagnostic explicite.

## 3. Mapping colonnes (Tab_Chiffrage)
Colonnes attendues (noms réels) : `Lvl.`, `Ar.`, `El.`, `Aide`, `Se.`, `Position`, `Option`, `Mise à jour`, `Code ratio`, `Description de l'article`, `Code article`, `Quantité`, `UdM base`, `Coût unitaire`, `Total sans inflation`, `Inflation`, `Total avec inflation`, `Total matériaux (USD)`, `Heures/unité`, `Heures`, `Total MO`, `Coût unitaire Mat + MO`, `Total Mat + MO`, `Commentaires`, `Proj. Dimension`, `Séq.`, `Code fournis.`, `Branch Code`, `Ref Zone`, `Ref Element`, `Code zone`, `Code élément`, `Code sous-élément`.

Colonnes minimales obligatoires pour intégration : `Lvl.` (ou déductible), `Ar./El./Se.` (structure), `Code ratio` ou libellé sur lignes détail, `Quantité`/montants selon ligne. Les colonnes manquantes non critiques => avertissement.

## 4. Hiérarchie et lignes
- Niveau déduit/relu : L1 total, L2 Area (`Ar.`), L3 Element (`El.`), L4 Subelement (`Se.`), L5 détail (code ratio / ligne de saisie).
- **Lignes importées comme données source** : niveau 5.
- **Lignes L1-L4** : utilisées pour contrôle de cohérence (totaux) mais **recalculées côté serveur** ; les totaux Excel ne sont pas la vérité stockée.
- Reconstruction parent/enfant par parcours séquentiel des colonnes Ar/El/Se (hiérarchie implicite) ; toute ligne L5 orpheline = anomalie.

## 5. Traitement des cellules/formules (verrouillé)

Pour chaque champ numérique/formule pertinent (notamment `Quantité`, `Coût unitaire`, totaux, heures) :

| Élément conservé | Description |
|---|---|
| `formule_origine` | Formule Excel brute si la cellule contient une formule (ex. `=FTE`), sinon null. |
| `valeur_calculee_fichier` | Valeur mise en cache par Excel (cached value) si disponible. |
| `valeur_importee` | Valeur retenue par l'import (normalisée) selon règle ci-dessous. |
| `statut_resolution` | `resolved` / `unresolved_formula` / `missing` / `invalid_format`. |
| `anomalie` | Code/message d'anomalie associé si nécessaire. |

**Règles** :
1. Si valeur numérique directe : `valeur_importee` = valeur, `statut_resolution=resolved`.
2. Si formule + valeur cachée disponible : `valeur_importee` = valeur cachée, conserver la formule, `resolved` (avec trace "from cached formula").
3. Si formule + aucune valeur calculée disponible : **ne pas remplacer par zéro**. `valeur_importee` = null, `statut_resolution=unresolved_formula`, anomalie **avertissement bloquant de validation de ligne** (la ligne peut être importée en brouillon/staging mais doit être signalée ; l'intégration finale exige décision explicite).
4. Si valeur absente attendue : `missing` + anomalie selon criticité.
5. Si format invalide : `invalid_format` + anomalie.

**Interdits** : aucune substitution silencieuse d'une formule non résolue par `0`, `1` ou chaîne vide interprétée comme valeur.

## 6. Contrôles et anomalies
| Niveau | Exemples | Effet |
|---|---|---|
| Bloquant structure | feuille/table absente, colonnes clés absentes, fichier illisible | Import refusé |
| Bloquant intégrité | hiérarchie orpheline, ligne L5 sans rattachement, doublon exact de clé ligne non résolu | Intégration bloquée tant que non résolue/explicitement acceptée |
| Avertissement | formule non résolue (`=FTE`), code ratio inconnu, unité inconnue, paramètre manquant, valeur suspecte, typologie de zone hors périmètre MVP | Intégration possible après confirmation explicite |
| Info | code mappé automatiquement, total recalculé différent du total Excel (écart affiché) | Traçabilité |

Compteurs batch : `rows_total`, `rows_level5`, `rows_new`, `rows_duplicate`, `rows_invalid`, `rows_unknown_code`, `rows_missing_hierarchy`, `rows_unresolved_formula`.

## 7. Doublons et non-écrasement
- **Hash fichier** SHA-256 : détecte réimport identique.
- **Empreinte ligne** (fingerprint) : hash stable sur (version/batch + position logique + codes + option + quantité + PU + montants source + libellé normalisé).
- Réimport même fichier : statut "doublon détecté" ; aucune nouvelle version créée sans confirmation explicite.
- Nouvelle importation = nouveau `ImportBatch` + (si validé) nouvelle `ChiffrageVersion`. **Jamais d'écrasement** de version/batch existant.

## 8. Conservation
Stocker obligatoirement :
- Fichier source (nom original, chemin stockage, hash, taille, MIME, date dépôt, auteur).
- Batch (statut, dates, compteurs, anomalies).
- Lignes stagées brutes (`raw_payload` JSON, colonnes sources, valeurs/formules).
- Correspondances (code ratio -> nomenclature, statut résolution).
- Paramètres importés (territoire, inflation, dates, FTE, devise/taux, majoration, nom projet détecté).
- Version créée (lien batch, auteur, date).

## 9. Paramètres projet (Résumé/Informations)
- Extraire si présents : nom projet, territoire, type bâtiment (`Résumé!G29`), dates/durée, FTE, taux inflation, devise, taux change, coût horaire, majoration temps, hypothèses.
- Mapping typologie : `60-Salle du Royaume`/zone 60 => `SALLE_DE_CULTE` ; zone 30/Résidence => `LOGEMENT`. Zones 40/50/61 hors création MVP => import possible mais typologie marquée "hors périmètre MVP / à confirmer" (avertissement), jamais création automatique d'une typologie inactive.
- Paramètres manquants : avertissement, pas de blocage structurel.

## 10. Résultat d'intégration
- Crée une `ChiffrageVersion` en brouillon puis validable.
- Copie les lignes L5 stagées résolues vers `chiffrage_lines` avec source + calculé.
- Recalcule agrégats L1-L4 et indicateurs.
- Version validée = immuable. Baseline inchangée sauf action explicite.