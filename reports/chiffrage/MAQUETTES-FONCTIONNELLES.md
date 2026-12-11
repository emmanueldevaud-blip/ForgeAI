# Maquettes fonctionnelles — Module CHIFFRAGE (Version définitive)

## 1. Navigation
Sidebar `Chiffrage` :
- Tableau de bord (`/chiffrage`)
- Projets (`/chiffrage/projects`)
- Imports (`/chiffrage/imports`)
- Référentiel analytique (`/chiffrage/referential`)
- Standards (`/chiffrage/standards`, phase 2 visible lecture/placeholder)
- Comparaisons (`/chiffrage/compare`)

## 2. Écrans MVP
### E1 Tableau de bord
KPI : projets actifs, versions validées, total dernier budget, alertes d'écarts (phase 2). Table derniers imports.

### E2 Liste projets
Filtres typologie (LOGEMENT/SALLE_DE_CULTE uniquement), statut, année, localisation. Table : ref, nom, typologie, localisation, phase, versions, total dernière version, statut.

### E3 Formulaire projet
Commun + bloc conditionnel typologie. Typologies actives proposées : **Logements, Salles de culte** uniquement. Aucun autre type affiché.

### E4 Fiche projet - Synthèse
Caractéristiques, indicateurs (N/A si donnée absente), sélecteur version, baseline visible.

### E5 Budgets & Versions
Liste budgets ; versions avec statut/badge immuable ; action "Définir comme baseline" (version validée seulement, confirmation explicite).

### E6 Détail version
Arborescence Area>Element>Subelement>Lignes ; colonnes code/libellé/option/qté/unité/PU/total sans inflation/inflation/total avec inflation ; panneau détail ligne (source, formule origine, cached value, valeur importée, statut résolution, anomalie).

### E7 Assistant import
Étape 1 sélection fichier/projet/budget. Étape 2 analyse : feuille détectée, compteurs, anomalies (bloquantes/avertissements), aperçu. Étape 3 confirmation : version créée, fichier conservé. Message doublon hash.

### E8 Comparaison
Mode `Baseline/version` ou `Multi-projets`. Affiche référence, projet, écart €, écart %, gravité, comparabilité. Cellule "N/A" + motif si incomparable. Drill-down poste.

### E9 Référentiel
Arborescence nomenclature avec code, libellé, portée (COMMUN/LOGEMENT/SALLE_DE_CULTE/HORS_MVP), statut actif création.

### E10 Standards (phase 2)
Liste/édition jeux standards (périmètre + unité + valeur). Masqué ou lecture seule en MVP.

## 3. États UI obligatoires
- "Aucune baseline validée définie pour ce projet."
- "Version validée : lecture seule."
- "Indicateur non calculable (donnée manquante)."
- "Comparaison impossible (devise/taux/unités/périmètre/typologie incompatibles)."
- "Formule non résolue : valeur non importée (aucun remplacement par zéro)."
- "Doublon détecté (hash fichier identique). Confirmer la création d'une nouvelle version ?" 

## 4. Composants
Réutiliser Table/Modal/Toast/DataState. À prévoir en dev : TreeTable, SeverityBadge, ImportWizard, CompareTable, KPI cards.