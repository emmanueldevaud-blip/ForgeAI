# Responsive global — audit initial

Date: 2026-12-07  
Statut: audit statique; **validation visuelle réelle non exécutée** sur tous écrans.

## Références code
- `src/public/index.html`: viewport mobile + PWA metas.
- `src/public/css/design-tokens.css`: tokens, focus-visible, reduced-motion.
- `src/public/css/erp-layout.css`: layout shell + breakpoints/reduced-motion.
- `src/public/css/app.css`: gros volume de règles responsive hétérogènes.
- CSS domaine: `photos.css`, `publisher.css`, `intendance.css`, `it-asset.css`, `story-editor.css`.

## Points positifs
- Viewport mobile présent.
- Shell responsive prévu (sidebar/header/main).
- `prefers-reduced-motion` et `focus-visible` présents.

## Risques
- Hétérogénéité des breakpoints/comportements entre pages complexes (Agenda, Publisher, Photos, Intendance, IT).
- Modales/tables custom peuvent déborder sur petits écrans.
- Recherche header UI présente mais non fonctionnelle.
- Validation réelle requise sur: 1920×1080, 1366×768, 768×1024 (portrait/paysage), 390×844, 375×812.

## Plan de validation (à exécuter)
1. Parcours par module: navigation, liste, détail, formulaire, modale, action principale.
2. Captures et anomalies par écran (P0/P1/P2).
3. Corrections par composant mutualisé avant overrides page.
4. Re-test régression desktop après correctif mobile.