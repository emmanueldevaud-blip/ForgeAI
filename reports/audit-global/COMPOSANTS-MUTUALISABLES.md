# Composants mutualisables — ForgeAI

Date: 2026-12-07

## Priorité P1 (fort impact, faible risque si incrémental)

1. **Modal générique** (`components/Modal.js`)
   - Remplace overlays/modales custom des pages (Users/Agenda/Buildings/Housing/IT/AD/Audit/Surveillance...).
   - API: `title`, `content`, `footer`, `size`, `closable`, `onClose`, `initialFocus`.
   - Exigences: `role="dialog"`, `aria-modal`, focus trap, ESC, retour focus.

2. **Toast/Notice service** (`components/ToastHost.js` + `services/uiNotifications.js`)
   - Remplace `_toast/showToast` locaux.
   - Niveaux: success/error/warn/info; `aria-live`; durée configurable.

3. **Data states** (`LoadingState`, `EmptyState`, `ErrorState`)
   - Mutualise `MainContent` + états table locaux.

4. **Media picker/uploader unifié**
   - Base sur `PublisherMediaPicker` + flux Photos.
   - Contrats: sélection, upload, types, taille, preview, erreurs.

## Priorité P2 (harmonisation UI)

5. **Table/DataTable unifiée**
   - Étendre `components/Table.js` (tri, pagination optionnelle, actions, sélection, responsive cards mobile).

6. **StatCard / KPI card / ChartCard / DashboardGrid**
   - Pour Dashboard global + modules (sport/intendance/analytics/domotique/maintenance).

7. **FilterBar / SearchInput / DateRangePicker**
   - Réduire duplication filtres pages liste.

8. **Confirm/Prompt dialogs standard**
   - Étendre `ConfirmDialog`.

9. **Navigation icon registry**
   - Extraire map icônes commune à `Sidebar/MobileSidebar/NavItem`.

10. **Form primitives**
   - Champs, validation inline, messages erreur homogènes.

## Règles de mutualisation
- Ne pas fusionner si responsabilités métier différentes (ex: publication Meta vs stockage photo).
- Introduire composant commun derrière API stable, migrer 1 module pilote puis généraliser.
- Pour chaque composant mutualisé: test unitaire frontend + vérification manuelle responsive.