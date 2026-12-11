# Audit Excel — `FRA10143-COST_PLAN.xlsx`

## 1. Périmètre et méthode
- Fichier analysé (source de vérité) : `C:\Users\e.devaud\AppData\Roaming\orca\agent-session-attachments\6a663d26-b01c-40d5-99f8-917043624e1f\FRA10143-COST_PLAN.xlsx`
- Date d'analyse : 2026-12-11.
- Méthode : lecture par `openpyxl` (structure, tables Excel, plages, en-têtes, formules, fusions) + inspection des lignes d'en-tête et d'échantillons de données/formules sur **toutes les feuilles**.
- Limite : le classeur contient des formules (calculs) ; l'audit décrit les formules/règles observées, pas des valeurs recalculées par un moteur Excel. Les noms/accents sont ceux du fichier (variantes d'encodage visibles dans l'export, ex. `Résumé`).

## 2. Vue d'ensemble du classeur
| Feuille | Rôle | Lignes x Col. | Tables / plages nommées | Cellules fusionnées |
|---|---|---:|---|---:|
| `Budget Summary` | Cartouche projet/export (résumé entête) | 6 x 16 | — | 26 (mise en forme) |
| `Budget Details - Explications` | Gabarit/exemple de structure de chiffrage (mêmes colonnes/formules) | 844 x 31 | — (pas de table ListObject détectée) | 0 |
| `Résumé` | Paramètres projet + synthèse budget (pivot) + hypothèses + devises | 102 x 16 | — | 22 |
| `Budget Details` | **Feuille de saisie/calcul principale** (détail du chiffrage) | 867 x 33 | `Tab_Chiffrage` = `A1:AG865` | 0 |
| `Project Dimensions` | Dimensions/projection par sous-élément (structure hiérarchique + surface) | 43 x 12 | `Project_Dimensions` = `A1:L42` | 0 |
| `Informations - Explications` | Gabarit d'informations générales (inflation/devise/version) | 20 x 10 | — | 14 |
| `Informations` | **Paramètres de calcul** (territoire, inflation, devise, taux, version) | 20 x 10 | — | 14 |
| `Ratios` | **Bibliothèque de ratios/prix unitaires composés** (base de prix) | 3831 x 13 | `Tab_Ratios` = `A2:K3636` | 0 |
| `Articles` | **Bibliothèque d'articles/prix élémentaires** multi-territoires | 1378 x 41 | `Tab_article` = `A2:AO1378` | 0 |
| `Data` | **Référentiels de listes** (zones, éléments, sous-éléments, unités, hypothèses) | 205 x 4 | `Tab_Zone` A4:C15, `Tab_Element` A18:C30, `Tab_SubElement` A34:D177, `Tableau2` (UOM) A180:B199, `Tableau14` (Hypothesis) A202:A205 | 0 |

Noms définis (extraits significatifs) : `Tab_Chiffrage`, `Tab_Ratios`, `Tab_article`, `Tab_Zone`, `Tab_Element`, `Tab_SubElement`, `Territoire`, `Inflation`/`Taux_Inflation` (selon feuilles), `FTE`, `Taux_Change`, `Maj_temps_unitaire`, etc. (le classeur repose fortement sur des tables structurées et des noms).

## 3. Analyse détaillée par feuille

### 3.1 `Budget Summary` (cartouche)
- Cartouche de synthèse/export. Champs : `Numéro` (B3), `Numéro WHQ` (B4), `Nom` (B5), `Type` (B6 = "Kingdom Hall Project"), bloc `Détails du Budget` (`Type`, `Type Code`, `Type Number`), bloc `Export Details` (`Devise` O3 = `=Informations!F2`, `DATE`).
- Pas de table de données ; feuille de présentation. La devise affichée est liée à `Informations`.

### 3.2 `Résumé` (paramétrage projet + synthèse)
- Bloc 1 "Version de l'outil" : version 4.8, dernière modification 2026-02-26 (valeurs observées), liens téléchargement/vidéo.
- Bloc 2 "Informations du projet" (saisie) :
  - `Nom du projet` (D21) = "Tulle - Rigny 15" (exemple réel du fichier).
  - Volontaires : `Nombre moyen de volontaires BCS par mois` (D27=2), `BCV` (D28=8), `FTE estimé` (D29 = `=((D$27+D$28)*J$28)/12`).
  - Situation géographique : `Territoire` (G27 = `FRA`), `Taux d'inflation annuel` (G28 = 0.011), `Type de bâtiment` (G29 = `60-Salle du Royaume`), `Secteur LDC` (G30, vide ici).
  - Planning : `Date estimée démarrage travaux` (J27 = 2030-01-01), `Durée estimée travaux (mois)` (J28 = 3), `Date fin estimée des travaux` (J29 = `=EOMONTH(J27,J28-1)`).
  - Hypothèses (zone texte) : phases listées (Phase 1 Régularisation administratives, Phase 2 Toiture, Phase 3 Façade côté Corrèze, Phase 4 Rénovation intérieure LDC (3 mois)).
- Bloc 3 "Résumé du budget" : tableau croisé (pivot) basé sur `Tab_Chiffrage` (formules `GETPIVOTDATA` sur "Total avec inflation"), lignes = Domaine (Area/Element), colonnes = Option (Phase) (`Total sans option`, Phase 1/2/3/4, `Total général maximum`).
  - Donne : total mini/maxi base et base+options (D78/D79/E78/E79), écart mini/maxi.
  - Alerte risque : message si aucun risque saisi (`Budget Details!O859=0`).
- Bloc 4 "Risque" (raccourci) ; Bloc 5 "Données annexes" : `Inflation totale` (formule PMT basée sur taux/durée/date ratios), `Coût horaire` (somme `15S*` dans `Tab_Chiffrage`), `Majoration temps unitaire` (0.5), `Date de valeurs des ratios` (lookup `Articles` par territoire).
- Bloc "Taux & conversion des devises" : devise territoire depuis `Articles`, taux EUR/MUR, EUR/SCR, EUR/USD, conversions (mise à jour manuelle/auto).

### 3.3 `Budget Details` (saisie/calcul principale) — **table `Tab_Chiffrage` (A1:AG865)**
C'est le cœur du chiffrage. 865 lignes de données + en-tête (867 lignes feuille), 33 colonnes.

**Colonnes (en-têtes réels) :**
`Lvl. | Ar. | El. | Aide | Se. | Position | Option | Mise à jour | Code ratio | Description de l'article | Code article | Quantité | UdM base | Coût unitaire | Total sans inflation | Inflation | Total avec inflation | Total matériaux (USD) | Heures/unité | Heures | Total MO | Coût unitaire Mat + MO | Total Mat + MO | Commentaires | Proj. Dimension | Séq. | Code fournis. | Branch Code | Ref Zone | Ref Element | Code zone | Code élément | Code sous-élément`.

**Structure hiérarchique (nomenclature analytique) — portée par les colonnes Ar./El./Se. et Lvl. :**
- `Lvl.` est calculé : `=IFS(Ar.<>"",2, El.<>"",3, Se.<>"",4, Ar.&El.&Se.="",5)` → 5 niveaux.
  - Niveau 1 : ligne TOTAL (row 2).
  - Niveau 2 (Ar. renseigné) : **Area / grande famille** (ex. `10-Frais de mise en oeuvre`, `15-Frais de personnel`, `19-Charges annexes`, `20-Aménagement du site`, `60-Salle du Royaume` (formule = `Résumé!G29`), `98-Ratios rapides (uniquement phase DC-24)`, `99-Risque (uniquement phase DC-24 & DS)`).
  - Niveau 3 (El. renseigné) : **Element** (ex. `S1-Etudes et frais de chantier`, `S2-Frais de personnel`, `S3-Charges annexes`, `G-Aménagements extérieurs`, `A-Infrastructure`, `B-Superstructure et enveloppe`, `C-Aménagements intérieurs et finitions`, `D-Services techniques`, `E-Equipement et mobilier`, `F-Constructions et démolition particulières`, `R-Ratios rapides`, `X-Risque`).
  - Niveau 4 (Se. renseigné) : **Subelement / poste** (ex. `110-Ingénierie et contrôle qualité`, `120-Permis de construire`, ..., `1010-Fondations standard`, `1020-Charpente`, ..., `7050-Alarmes incendie et équipements`). 69 lignes de niveau 4.
  - Niveau 5 : **lignes de détail (ratio/article)**, identifiées par `Code ratio` (col. I). C'est le niveau de saisie (quantité/option).
- Les libellés de niveaux 2/3/4 reprennent le code + intitulé (format `NN-Libellé` ou `X...-Libellé`), cohérent avec `Data`.

**Règles de calcul (formules observées, ligne type) :**
- `Description de l'article` (J) = `INDEX(Tab_Ratios[Ratio], MATCH([Code ratio], Tab_Ratios[Code], 0))` (libellé du ratio).
- `UdM base` (M) = lookup unité dans `Tab_Ratios` sur le code.
- `Coût unitaire` (N) = `SUMIF(Tab_Ratios[Code], [Code ratio], Tab_Ratios[PU Ratio])` (somme des composants du ratio).
- `Total sans inflation` (O) = si niveau 5 : `Quantité * Coût unitaire` (sinon agrégation par niveau — formule conditionnelle sur Lvl.).
- `Inflation` (P) = `Inflation * [Total sans inflation]` (nom `Inflation` issu des paramètres).
- `Total avec inflation` (Q) = `[Total sans inflation] + [Inflation]`.
- `Total matériaux (USD)` (R) = `[Total avec inflation] * Taux_Change` (conversion devise).
- `Heures/unité` (S) = lookup heures dans `Tab_Ratios` ; `Heures` (T) = `Quantité * Heures/unité`.
- `Total MO` (U) = `Heures * Taux_horaire`.
- Colonnes de réconciliation Mat+MO (V/W) présentes.
- Colonnes de référencement/projection : `Proj. Dimension` (Y), `Seq`, `Code fournis.`, `Branch Code`, `Ref Zone/Element`, `Code zone/élément/sous-élément` (références vers la nomenclature/Data).

**Saisie utilisateur (champs réellement saisis) :** principalement `Quantité` (L), `Option` (G, phase/lot), parfois `Code ratio` (sélection), `Commentaires` (X), `Position` (F). Les autres sont calculés/lookup. 97 lignes ont une quantité renseignée dans l'exemple.

**Options / phases :** colonne `Option` = phasage/variantes (`Phase 1`, `Phase 2`, `Phase 3`, `Phase 4`). Utilisé par le pivot du `Résumé` (colonnes par phase + "Total sans option"). Permet le scénario base + options/phases.

**Particularités :** ligne 285 Ar. = `=Résumé!G29` (le type de bâtiment du projet pilote la zone principale). Les codes ratio niveau 5 suivent le sous-élément (ex. `S1110-003`, `B1020-903`). Certaines quantités sont des formules (`=FTE`). Les lignes de total (niveaux 1-4) agrègent les niveaux 5.

### 3.4 `Budget Details - Explications`
- Même structure de colonnes que `Budget Details` (Lvl., Ar., El., Se., Position, Option, Code ratio, Description, Code article, Quantité, UdM base, Coût unitaire, Total sans inflation, Inflation, Total avec inflation...) mais **sans table ListObject** nommée détectée et moins de colonnes (31 vs 33). Formules identiques (référencent `Tab_Chiffrage10`/noms équivalents dans cette feuille) → feuille gabarit/pédagogique, pas la source de calcul du projet.

### 3.5 `Project Dimensions` — table `Project_Dimensions` (A1:L42)
- 42 lignes de données. Décrit la **dimension/projection par sous-élément** pour le type de bâtiment du projet.
- Colonnes : `Project Dimension Code` (ex. `10S1110`), `Project Dimension Local Name` (chemin local `Area\Element\Subelement`), `Project Dimension Name` (chemin EN), `Area Code`, `Area Description`, `Element Code`, `Element Name`, `Subelement Code`, `Subelement Name`, `Area Type Number`, `Floor Area`, `Include In Calculations?` (0/1).
- Observé : couvre les sous-éléments du projet courant (10=S1 support, 15=S2, 19=S3, 60=Salle du Royaume B/C/D/E/F). Les éléments 60 ont `Include In Calculations? = 1` et `Area Type Number = 1` ; les supports (10/15/19) à 0. `Floor Area` à 0 dans l'exemple (pas de surfaces renseignées ici) — mais la structure porte la notion de surface/aire par dimension.
- Lien : les codes Area/Element/Subelement correspondent à `Data` et aux codes de `Tab_Chiffrage` (`Proj. Dimension` / codes zone/élément/sous-élément).

### 3.6 `Informations` / `Informations - Explications` (paramètres de calcul)
- Paramètres globaux (source des noms définis utilisés ailleurs) :
  - `Territoire` (B2, ex. FRA) ; `Date estimée démarrage travaux` (B3) ; `Durée estimée travaux (mois)` (B4) ; `Date fin` calculée.
  - Inflation : `Date de valeurs des ratios` (D2 = lookup dans `Articles` sur la colonne de date du territoire), `Taux d'inflation annuel` (D3), `Inflation totale` (D4 = formule PMT annualisée), `Coût horaire` (D5 = somme coûts personnel 15S / heures), `Majoration temps unitaire` (D6 = 0.5).
  - Devise/change : devise territoire (lookup `Articles`), table de taux (EUR/MUR 49.2681, EUR/SCR 15.1031, EUR/USD 1.0846) et conversions.
  - Version/dernière modification. Bloc "Hypothèses" (catégorie + texte).
- `Informations - Explications` est le gabarit (valeurs exemple, version 4.4) ; `Informations` la feuille active de paramètres (version 4.5 dans le fichier, Résumé affiche 4.8 — indicateur de versions de gabarit multiples).

### 3.7 `Ratios` — table `Tab_Ratios` (A2:K3636) (bibliothèque de prix composés)
- 3634 lignes de données. C'est le référentiel de **ratios** (prix unitaires composés) par code.
- Colonnes : `Code` (ex. `A1010-001`), `Ratio` (libellé), `Rate` (libellé EN), `unité`, `heures/unité`, `Article` (composant article), `Quantié unitaire` (quantité du composant), `Unité article`, `PU article` (lookup `Tab_article`), `PU Ratio` (=`Quantié unitaire` * PU article, agrégé par code), `Remarque`.
- Structure : une ligne "en-tête de ratio" (Code+Ratio+unité+heures) suivie de lignes composants (Article + quantité) qui composent le PU du ratio. Les codes ratio sont hiérarchisés par préfixe (A=Infrastructure, B=Superstructure, C=Aménagements intérieurs, D=Services techniques, E=Equipement, G=Aménagements extérieurs, S=Support/frais) + sous-élément (ex. `A1010-xxx`, `S1110-xxx`).
- Lien aval : `Budget Details` fait `INDEX/MATCH/SUMIF` sur `Tab_Ratios` par `Code ratio` pour obtenir libellé, unité, PU, heures.
- Lien amont : `PU article` = lookup dans `Tab_article` (prix élémentaire) selon le territoire/devise.

### 3.8 `Articles` — table `Tab_article` (A2:AO1378) (bibliothèque de prix élémentaires)
- 1376 lignes. Prix d'articles élémentaires, multi-territoires.
- Colonnes : `Code`, `Désignation article`, `Item` (EN), `Catégorie`, `Unité`, `PU-FRA` + `PU-FRA Date`, puis paires par territoire (`PU-GLP/Date/Var`, `PU-GUF`, `PU-IDF`, `PU-MTQ`, `PU-MYT`, ... jusqu'à ~`PU-*` sur ~41 colonnes). Les colonnes "Var"/dates servent aux indices d'actualisation.
- Le territoire sélectionné (`Informations!Territoire` / `Résumé`) pilote la lecture du bon PU (via INDEX/MATCH sur les en-têtes "PU-<Territoire>" / dates). Devise par territoire mappée en ligne 2 (zone AF..AN).

### 3.9 `Data` (référentiels de listes)
Feuille de référence (listes de validation / nomenclature) :
- `Tab_Zone` (A4:C15) : `Code Zone` / `Liste_Zone` / `Area Description`. Zones : 10 Frais de mise en oeuvre (Project Support), 15 Frais de personnel, 19 Charges annexes, 20 Aménagement du site, 30 Résidence, 40 Bâtiments de bureaux, 50 Entrepôt, 60 Salle du Royaume, 61 Salle d'assemblées, 98 Ratios rapides (DC-24), 99 Risque (DC-24 & DS).
- `Tab_Element` (A18:C30) : `Code Element` / `Liste_Element` / `Element`. Éléments : S1 Etudes et frais de chantier, S2 Frais de personnel, S3 Charges annexes, G Aménagements extérieurs, A Infrastructure, B Superstructure et enveloppe, C Aménagements intérieurs et finitions, D Services techniques, E Equipement et mobilier, F Constructions et démolition particulières, R Ratios rapides, X Risque.
- `Tab_SubElement` (A34:D177) : `Code Element` / `Code Sub_Element` / `Liste_Sub_Element` / `Sub_Element` (≈143 sous-éléments). Couvre S1/S2/S3/G/A/B/C/D/E/F/X (détail complet des postes).
- `Tableau2` (A180:B199) : unités (UOMCode/UOMDescription : bft, ea, ft/m/m2/m3, kg, l, %, lot, yd*, tn, tne...).
- `Tableau14` (A202:A205) : `Hypothesis` (Hypothèse logistique / personnel / travaux).
- Cellule A1 : compteur `=COUNT(Tab_Chiffrage[Lvl.])`.

## 4. Nomenclature analytique (synthèse réelle)
- **Niveaux (5)** : 1 Total → 2 Area/Ar. (zone) → 3 Element/El. → 4 Subelement/Se. (poste) → 5 Ligne de détail (code ratio/article).
- **Codification** :
  - Area : code numérique 2 chiffres + libellé (`10-...`, `60-...`, `98-...`, `99-...`).
  - Element : lettre/code (`S1`, `S2`, `S3`, `G`, `A`-`F`, `R`, `X`) + libellé.
  - Subelement : code 3-4 chiffres (`110`, `1010`, `2011`...) + libellé, rattaché à un Element.
  - Ratio (niveau 5) : `Code ratio` alphanumérique préfixé par l'élément/sous-élément (`S1110-003`, `A1010-001`, `B1020-903`, `D7050-...`). Lien direct vers `Tab_Ratios`.
- **Typologies présentes dans la nomenclature** : zones 30 Résidence, 40 Bâtiments de bureaux, 50 Entrepôt, 60 Salle du Royaume, 61 Salle d'assemblées (plus 10/15/19/20 supports). Le fichier exemple est une **Salle du Royaume (60)**. La structure est générique multi-typologies (le projet sélectionne son type, cf. `Résumé!G29`).
- **Unités** : m, m2, m3, kg, l, ea, lot, %, ft/yd/tn… (Tableau2) ; les ratios portent l'unité réelle.

## 5. Relations entre feuilles (flux de données)
- `Data` (Tab_Zone/Element/SubElement/UOM) → référentiels de structure/listes (nomenclature).
- `Articles` (Tab_article, prix par territoire/devise/date) → alimente `Ratios.PU article` (lookup prix élémentaire).
- `Ratios` (Tab_Ratios, composition de prix + heures) → alimente `Budget Details` (Description, UdM, Coût unitaire, Heures/unité via MATCH/SUMIF sur Code ratio).
- `Informations` (Territoire, taux inflation, change, coût horaire, majoration temps, date ratios) → fournit les noms/paramètres de calcul (`Inflation`, `Taux_Change`, `Taux_horaire`, `Maj_temps_unitaire`, `FTE`) utilisés dans `Budget Details` et `Résumé`.
- `Résumé` (saisie projet : nom, volontaires, territoire, type bâtiment, planning, phases, hypothèses) → pilote le type (Area 60...), FTE, et affiche la synthèse (pivot GETPIVOTDATA sur `Tab_Chiffrage`).
- `Budget Details` (Tab_Chiffrage) → source de vérité du chiffrage détaillé ; agrégé par `Résumé` ; référencé par `Project Dimensions`.
- `Project Dimensions` → projection dimensionnelle par sous-élément (surface, inclusion calcul) alignée sur la nomenclature.
- `Budget Summary` → cartouche export (devise depuis Informations).
- Feuilles `*- Explications` → gabarits documentaires.

## 6. Formules / règles de calcul notables
- Hiérarchie : `Lvl = IFS(Ar<>"",2, El<>"",3, Se<>"",4, sinon 5)`.
- Prix : `PU = SUMIF(Tab_Ratios[Code], Code ratio, PU Ratio)` ; `Total sans inflation (niv5) = Qté * PU`.
- Inflation : `Inflation ligne = Inflation * Total sans inflation` ; `Total avec inflation = Total sans inflation + Inflation`. Taux global calculé par PMT (annualisé) depuis taux annuel, durée mois, écart date ratios / démarrage.
- Conversion : `Total matériaux (USD) = Total avec inflation * Taux_Change`.
- Main d'œuvre : `Heures = Qté * Heures/unité` ; `Total MO = Heures * Taux_horaire` ; `Coût horaire` dérivé des coûts 15S (frais de personnel) / heures.
- Ratios : `PU Ratio (composant) = Qté unitaire * PU article` ; heures ratio = somme temps composantes * (1+Maj_temps_unitaire).
- Agrégation : niveaux 1-4 = sommes des niveaux 5 (formules conditionnelles sur Lvl.). Pivot Résumé par Domaine x Option.
- Comparaison base/options : mini = total sans option hors risque ; maxi = total avec options.

## 7. Points d'attention pour l'import (constats factuels)
1. **Deux feuilles de détail** (`Budget Details` et `Budget Details - Explications`) : seule `Budget Details` porte la table `Tab_Chiffrage` et les données projet réelles. L'import doit cibler la bonne feuille/table.
2. **Hiérarchie implicite** : niveaux portés par la position des valeurs dans Ar./El./Se. (cellules vides ailleurs) + formule Lvl. Il faut reconstruire l'arborescence (parent/enfant) à partir de ces colonnes, pas d'ID de parent explicite.
3. **Lignes formules vs saisie** : niveaux 1-4 sont calculés (agrégats) ; niveau 5 = lignes de saisie. Importer les niveaux 5 comme données source, recalculer les agrégats côté système (ne pas figer des totaux de formule comme vérité).
4. **Codes ratio = clé de liaison** vers `Tab_Ratios` (et indirectement `Articles`). Conserver le code ratio et la version du référentiel/prix utilisée.
5. **Colonnes calculées** (PU, totaux, inflation, heures, MO, conversion) : à recalculer côté ForgeAI selon règles paramétrées ; stocker aussi les valeurs importées pour traçabilité.
6. **Options/Phases** en colonne `Option` (texte libre contrôlé par l'usage : Phase 1..4) + "Total sans option" implicite : à modéliser (version/scénario/lot/phase) sans perdre la valeur d'origine.
7. **Référentiels multiples** : Data (nomenclature), Ratios, Articles (prix multi-territoires) — volumineux (Ratios ~3634 lignes, Articles ~1376). Décider périmètre d'import (chiffrage projet seul vs référentiels).
8. **Unités hétérogènes** (m/m2/m3/ea/lot/%/ft/yd…) : ne jamais agréger/comparer sans compatibilité d'unité et de périmètre.
9. **Typologie portée par la zone Area** (60 Salle du Royaume, 61 Salle d'assemblées, 30 Résidence…) et `Résumé!Type de bâtiment` : le modèle doit rester générique multi-typologie.
10. **Paramètres projet** (territoire, taux inflation, dates, durée, FTE, coût horaire, devise/change, majoration temps) influencent les montants : à conserver avec la version de chiffrage.
11. **Lignes "Explications" / gabarits** : ne pas confondre avec les données. Détecter la feuille cible par présence de `Tab_Chiffrage`.
12. **Encodage/accents** des libellés (FR) et formules Excel localisées (`SIERREUR`, `_xlfn.IFS`, noms FR) : prévoir normalisation robuste.
13. **Cellules fusionnées** uniquement sur feuilles de présentation (`Budget Summary`, `Résumé`, `Informations`) : ne pas s'appuyer sur des fusions pour le parsing des données.
14. **Pas d'écrasement silencieux** : le fichier porte un projet nommé (ex. "Tulle - Rigny 15") ; un import doit créer une nouvelle version/import, conserver le fichier source et l'historique.
15. **Qualité de données observée** : certaines quantités en formule (`=FTE`), `Proj. Dimension` parfois vide sur lignes détail, valeurs "Total sans option" implicites (Option vide), ligne 856/860 avec Lvl calculé atypique → l'import doit signaler les anomalies, pas les masquer.
