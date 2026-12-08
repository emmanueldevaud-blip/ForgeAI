# Performance — audit initial

Date: 2026-12-07  
Statut: audit statique; mesures runtime non exécutées.

## Constats

### Backend
- **P1** `app/main.py` lance 9+ boucles background au démarrage (Garmin, AD, sport analysis, meta sync, domotique, surveillance motion, photo jobs, CM publish, monitoring IT, refresh web) avec polling fixe.
  - Risque: charge CPU/DB/réseau, contentions, logs bruités.
- **P1** Exceptions silencieuses (`except Exception: pass/print`) réduisent diagnostic perf/fiabilité.
- **P2** `init_db()` + `create_all()` au startup peut coûter/masquer état schéma.
- **P2** Chevauchement endpoints/publications et agrégat modèle sport peuvent entraîner requêtes/logique redondante.

### Frontend
- **P2** `app.css` volumineux + plusieurs CSS domaine; risque règles inutiles/conflits.
- **P2** 60 pages + imports nombreux; vérifier bundle/splitting/lazy-loading réel (`build.js`).
- **P2** Tables/listes potentiellement rendues en DOM complet sans pagination/virtualisation (à confirmer).
- **P2** SW stale-while-revalidate sur assets: bon pour perf, mais attention invalidation versions.

### Données/média
- **P1** Jobs photo/scan NAS, FFmpeg, analyses IA/embeddings/faces peuvent être coûteux; besoin de limites/concurrence observables.
- **P2** Vérifier N+1/indices sur listes (activités, publications, photos, audit, monitoring).

## Mesures à exécuter (non faites)
- Temps de réponse endpoints critiques (dashboard, photos list, CM calendar, publish jobs, sport activities).
- Profil requêtes SQL (N+1, indexes).
- Taille bundle/JS chargé initialement.
- Lighthouse/Web Vitals sur pages clés.
- Charge des tâches background (durée, taux erreur, backlog jobs).