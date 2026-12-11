# Spécification fonctionnelle — Module CHIFFRAGE (Version définitive)

**Statut** : validée pour cadrage MVP (conception uniquement). Aucune implémentation autorisée sans feu vert explicite.
**Date** : 2026-12-11
**Sources** : `AUDIT-EXCEL.md`, `AUDIT-FORGEAI.md`, arbitrages validés propriétaire.

## 1. Objet
Module ForgeAI de gestion, d'analyse et de comparaison des coûts de projets de construction. Il permet d'importer des chiffrages Excel, de conserver la nomenclature analytique, de versionner les budgets, de calculer les indicateurs (m², logement, place) et de comparer les projets/versions.

## 2. Périmètre MVP (validé)
**MVP A = Lots 0-5 + comparaison essentielle du Lot 7**.

Inclus au MVP :
- Créer/modifier/consulter/archiver des projets.
- Typologies actives : **LOGEMENTS** et **SALLES_DE_CULTE** uniquement.
- Importer des budgets Excel (`Tab_Chiffrage`) avec staging, aperçu, anomalies, validation explicite.
- Conserver la nomenclature analytique (codes/libellés Excel) et le fichier source.
- Versionner les chiffrages (version validée immuable, baseline).
- Visualiser les coûts par poste (arborescence Area/Element/Subelement/Ligne).
- Calculer les ratios (coût/m² bâtiment, coût/m² plancher, coût/m² habitable, coût/logement, coût/place).
- Comparer les budgets entre projets (même typologie) et comparer version courante vs baseline.

Hors MVP (phase ultérieure) :
- Lot 6 : moteur standards + comparaison vs standard.
- Lot 7 complet : panel projets similaires avancé, heatmap, persistance des runs.
- Lot 8 : import référentiels Ratios/Articles (base prix autonome).
- Lot 9 : exports avancés, perf/agrégats matérialisés, audit renforcé.

## 3. Acteurs et droits (RBAC)
| Rôle | Droits |
|---|---|
| Administrateur | Gestion module, référentiel, standards (futur), paramètres, droits |
| Économiste / chargé d'étude | Créer/modifier projets, importer, valider versions, consulter/analyser |
| Lecteur / direction | Consultation tableaux de bord, comparaisons, lecture |

Permissions proposées : `chiffrage.view`, `chiffrage.project.create`, `chiffrage.project.update`, `chiffrage.project.archive`, `chiffrage.import`, `chiffrage.version.validate`, `chiffrage.version.baseline`, `chiffrage.referential.view`, `chiffrage.referential.manage` (phase 2 admin), `chiffrage.compare`, `chiffrage.standard.manage` (phase 2), `chiffrage.export` (phase 2). Accès conditionné par `require_module_enabled("chiffrage")`.

## 4. Typologies (verrouillé)

### 4.1 Typologies actives
- **Actives à la création de projet (MVP)** : `LOGEMENT`, `SALLE_DE_CULTE`.
- Aucune autre typologie n'est proposée dans le formulaire de création.

### 4.2 Typologies présentes dans la nomenclature Excel (conservées, non créables)
La nomenclature Excel contient des zones couvrant d'autres typologies (ex. `30 Résidence`, `40 Bâtiments de bureaux`, `50 Entrepôt`, `61 Salle d'assemblées`, plus zones support `10/15/19/20/98/99`). 
Règle : **conserver codes et libellés Excel** dans le référentiel (traçabilité/import), mais marquer leur portée. Les zones non supportées en création projet restent **inactives pour la création** et **non proposées** dans l'UI de création. Elles peuvent être visibles en consultation de référentiel avec le statut "hors périmètre MVP".

### 4.3 Mapping codes Excel -> typologies ForgeAI
| Code Area Excel | Libellé Excel | Portée ForgeAI | Statut MVP |
|---|---|---|---|
| 10 | Frais de mise en oeuvre (Project Support) | COMMUN | Actif (support) |
| 15 | Frais de personnel | COMMUN | Actif (support) |
| 19 | Charges annexes | COMMUN | Actif (support) |
| 20 | Aménagement du site | COMMUN | Actif (support) |
| 30 | Résidence | LOGEMENT (référence nomenclature) | Conservé, **non proposé à la création** (MVP limité à LOGEMENT/SALLE_DE_CULTE via formulaire dédié ; voir note) |
| 40 | Bâtiments de bureaux | AUTRE (hors MVP) | Conservé, non créable |
| 50 | Entrepôt | AUTRE (hors MVP) | Conservé, non créable |
| 60 | Salle du Royaume | SALLE_DE_CULTE | Actif |
| 61 | Salle d'assemblées | SALLE_DE_CULTE (proche) | Conservé, **non proposé à la création MVP** (typologie active = Salle du culte générique mappée sur 60; 61 conservé en référentiel) |
| 98 | Ratios rapides (DC-24) | COMMUN (méthode) | Conservé, usage contrôlé |
| 99 | Risque (DC-24 & DS) | COMMUN (méthode) | Conservé, usage contrôlé |

**Note de cadrage (à valider)** : le MVP expose 2 typologies métier ForgeAI (`LOGEMENT`, `SALLE_DE_CULTE`). Le mapping par défaut recommandé : `SALLE_DE_CULTE` -> Area 60 (Salle du Royaume) comme zone principale ; `LOGEMENT` -> Area 30 (Résidence) comme zone principale. Les Areas 40/50/61 sont conservées au référentiel (codes/libellés) mais non sélectionnables comme typologie de création MVP. Si le besoin métier exige 61 en création, ce sera un ajout de typologie active (paramétrage), pas une refonte.

### 4.4 Postes communs / spécifiques
- **Commun** (`COMMON`) : Areas 10/15/19/20/98/99 et leurs éléments/sous-éléments support (S1/S2/S3/R/X, G selon contexte) — utilisables par les deux typologies.
- **Spécifique SALLE_DE_CULTE** : sous-éléments rattachés à l'Area 60 (et 61 conservé).
- **Spécifique LOGEMENT** : sous-éléments rattachés à l'Area 30.
- **Hors périmètre MVP** : 40, 50 (conservés, non proposés en création).
Le champ `typology_scope` du référentiel porte cette distinction. L'UI de création projet ne propose que les typologies actives ; l'import conserve les codes rencontrés même hors périmètre (avec avertissement de portée).

## 5. Gestion des projets (A)

### 5.1 CRUD / archivage
- Créer, consulter, modifier, archiver/restaurer un projet.
- Pas de suppression physique si versions existantes.
- Filtres : typologie, localisation, année, phase, statut, texte.

### 5.2 Champs communs
Obligatoires : nom, typologie (active uniquement). 
Autres : référence (unique si renseignée), localisation (pays/région/ville/site), année de référence, phase d'étude (liste paramétrable), surface terrain m², surface bâtiment m², surface plancher m² (SDP), devise (défaut EUR), description/notes, statut (`draft/active/archived`), lien optionnel `building_id/site_id`.

### 5.3 Champs spécifiques
- **LOGEMENT** : `housing_units_count` (nb logements), `total_habitable_area_m2`, `buildings_count`, `housing_type` (optionnel).
- **SALLE_DE_CULTE** : `seating_capacity` (places), `main_hall_area_m2`, `annex_areas_m2`.

Règle : le formulaire affiche uniquement le bloc de la typologie active sélectionnée. Les champs non pertinents restent vides. Les indicateurs sont calculés seulement si les données nécessaires existent.

## 6. Import Excel (B) — règles détaillées
Voir `REGLES-IMPORT-EXCEL.md` (référence normative). Synthèse :
- Cible : feuille `Budget Details` contenant la table `Tab_Chiffrage` (A1:AG865 attendu structurellement, détection par table/colonnes).
- Import = lot de staging (`analyzed`) → aperçu + anomalies → validation explicite → intégration en nouvelle version. Jamais d'intégration silencieuse.
- Conserver : fichier source (nom/hash SHA256/taille/date/auteur/chemin), lignes brutes, valeurs normalisées, correspondances, anomalies, paramètres.
- Un réimport identique (hash) est signalé ; nouvelle version uniquement sur confirmation explicite. Aucun écrasement de version existante.
- Feuilles `*- Explications` / gabarits / référentiels ne sont jamais intégrées comme budget projet.

## 7. Versions de chiffrage (verrouillé)
- Une version est rattachée à un budget/projet et possède un `version_number` incrémental par budget.
- Statuts : `draft` (brouillon/staging intégré non validé) / `validated` (immuable) / `superseded` (conservée, remplacée comme courante) / `rejected` (lot refusé, conservé en historique batch).
- **Baseline = version validée** (pas un budget). `is_baseline` positionné sur une version `validated`.
- **Un seul baseline actif par projet** (contrôle service + contrainte applicative).
- **Une nouvelle version ne remplace jamais automatiquement la baseline**. Le changement de baseline est une action explicite (`chiffrage.version.baseline`).
- **Version validée = immuable**. Aucune modification des lignes/montants.
- **Toute correction passe par une nouvelle version** (nouvel import ou copie/correction en brouillon puis validation).

## 8. Analyse budgétaire (D)
Pour une version sélectionnée :
- Totaux : total sans inflation, inflation, total avec inflation, (matériaux/MO si disponibles).
- Répartition arborescente : Area > Element > Subelement > lignes détail.
- Vue base vs options/phases (`option_phase` / "sans option").
- Indicateurs (uniquement si données disponibles) :
  - coût / m² bâtiment (`building_area_m2`)
  - coût / m² plancher (`floor_area_m2`)
  - coût / m² habitable (`total_habitable_area_m2`, LOGEMENT)
  - coût / logement (`housing_units_count`, LOGEMENT)
  - coût / place (`seating_capacity`, SALLE_DE_CULTE)
- Paramètres de version affichés (territoire, inflation, devise/taux, date valeur, coût horaire, FTE, majoration).

## 9. Comparaison et dérives (MVP — verrouillé)
Voir `REGLES-COMPARAISON.md`.
- Inclus MVP : **comparaison multi-projets** + **comparaison version courante vs baseline**.
- Comparaison vs standard : reportée Lot 6 (modèle prévu).
- Comparaison vs projets similaires (panel avancé) : reportée Lot 7 complet ; la comparaison multi-projets manuelle est dans le MVP.
- Contrôles obligatoires : typologie, devise, unité, périmètre. Comparaison incompatible = refusée ou signalée explicitement (jamais de calcul trompeur).
- Drill-down par poste disponible sur les écarts.

## 10. Standards (reportés Lot 6, modèle anticipé)
Le moteur n'est pas implémenté au MVP. Le modèle initial doit prévoir : `standard_cost_sets/lines`, typologie, poste, périmètre, unité, année, localisation, niveau de prestation, source, version/date d'effet. Périmètres prévus dès le départ : `m2_batiment`, `m2_plancher`, `m2_habitable`, `logement`, `place`, `forfait`, `unite`.

## 11. Exigences transverses
- Calculs serveur = source de vérité ; valeurs importées conservées en source.
- Devise de référence stockée ; conversion uniquement si taux connu/date renseignée, sinon "non converti".
- Traçabilité : qui/quand/fichier/lot/anomalies/version.
- Aucune suppression destructive de données de chiffrage.
- Messages UI explicites (N/A, incomparable, version immuable, doublon détecté, feuille introuvable, ratio non résolu).
- Non-régression des modules existants (import non destructif, module isolé).