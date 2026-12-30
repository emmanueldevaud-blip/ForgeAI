import { analyzeSportActivity, listSportActivities } from '../services/sportApi.js?v=21';
import { renderLoadingState, renderErrorState, renderEmptyState } from '../components/DataState.js';

export class SportActivitiesPage {
  constructor() { this.element = null; this.items = []; this.loading = true; this.error = null; }

  async initialize() {
    this.loading = true;
    this.error = null;
    try { this.items = (await listSportActivities({ page_size: 100 })).items || []; }
    catch (error) { this.error = error; }
    finally { this.loading = false; }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content sport-page';
    const totalDist = this.items.reduce((s, i) => s + (Number(i.distance_m) || 0), 0) / 1000;
    const totalDur = this.items.reduce((s, i) => s + (Number(i.duration_seconds) || 0), 0);
    const totalDplus = this.items.reduce((s, i) => s + (Number(i.elevation_gain_m) || 0), 0);
    this.element.innerHTML = `
      <div class="page-header sport-dashboard-header">
        <div>
          <span class="sport-kicker">Sport</span>
          <h1>Activités sportives</h1>
          <p class="page-subtitle">Historique normalisé des activités importées.</p>
        </div>
      </div>

      <div class="sport-summary-grid" style="margin-bottom:var(--spacing-4)">
        <div class="sport-stat-card"><div class="sport-stat-top"><span>Activités</span><span class="sport-stat-icon">🏃</span></div><strong>${this.items.length}</strong><div class="sport-stat-meta sport-stat-meta--muted">sur la période chargée</div></div>
        <div class="sport-stat-card"><div class="sport-stat-top"><span>Distance</span><span class="sport-stat-icon">📏</span></div><strong>${totalDist.toFixed(1)} <small style="font-size:.55em;font-weight:600">km</small></strong><div class="sport-stat-meta sport-stat-meta--muted">cumul</div></div>
        <div class="sport-stat-card"><div class="sport-stat-top"><span>Temps</span><span class="sport-stat-icon">⏱️</span></div><strong>${this._duration(totalDur)}</strong><div class="sport-stat-meta sport-stat-meta--muted">temps total</div></div>
        <div class="sport-stat-card"><div class="sport-stat-top"><span>D+</span><span class="sport-stat-icon">⛰️</span></div><strong>${Math.round(totalDplus).toLocaleString('fr-FR')} <small style="font-size:.55em;font-weight:600">m</small></strong><div class="sport-stat-meta sport-stat-meta--muted">dénivelé positif</div></div>
      </div>

      <div class="card sport-card"><div class="card-header"><div><span class="sport-eyebrow">Historique</span><h2 style="margin:4px 0 0">Toutes les activités</h2></div></div>
      <div class="card-body" style="padding-top:0"><div class="table-container"><table class="data-table"><thead><tr><th>Date</th><th>Sport</th><th>Distance</th><th>Durée</th><th>D+</th><th>Allure</th><th>FC moy.</th><th>Actions</th></tr></thead><tbody>
        ${this.loading ? `<tr class="table-loading"><td colspan="8">${renderLoadingState('Chargement des activités...')}</td></tr>` : this.error ? `<tr class="table-error"><td colspan="8">${renderErrorState('Impossible de charger les activités.')}</td></tr>` : this.items.length ? this.items.map(item => {
          const pace = item.avg_pace_sec_km ? this._pace(item.avg_pace_sec_km) : '-';
          return `<tr>
            <td>${new Date(item.started_at).toLocaleString('fr-FR')}</td>
            <td><strong>${this._escape(item.activity_name || item.sport_type || 'Activité')}</strong><div style="color:var(--color-text-muted);font-size:11px">${this._escape(item.sport_type || '')}</div></td>
            <td>${item.distance_m == null ? '-' : `<strong>${(item.distance_m / 1000).toFixed(2)}</strong> km`}</td>
            <td>${this._duration(item.duration_seconds)}</td>
            <td>${item.elevation_gain_m == null ? '-' : `${Math.round(item.elevation_gain_m)} m`}</td>
            <td>${pace}</td>
            <td>${item.avg_hr == null ? '-' : `${Math.round(item.avg_hr)} bpm`}</td>
            <td><span style="display:inline-flex;gap:6px;align-items:center;flex-wrap:wrap">
              <button class="btn btn-sm btn-secondary" data-analyze="${item.id}" title="Analyser l'activité">Analyser</button>
              <button class="btn btn-sm btn-primary" data-publish="${item.id}" title="Générer une publication">Publier</button>
            </span></td>
          </tr><tr class="sport-analysis-row" data-result="${item.id}" hidden><td colspan="8" style="background:var(--color-bg-secondary);font-size:13px;line-height:1.5"></td></tr>`;
        }).join('') : `<tr class="table-empty"><td colspan="8">${renderEmptyState('Aucune activité.')}</td></tr>`}
      </tbody></table></div></div></div>`;
    this.element.querySelectorAll('[data-analyze]').forEach(button => button.addEventListener('click', () => this._analyze(button)));
    this.element.querySelectorAll('[data-publish]').forEach(button => button.addEventListener('click', () => {
      window.location.assign(`/publisher/post?garmin=${encodeURIComponent(button.dataset.publish)}`);
    }));
    return this.element;
  }

  async _analyze(button) {
    const result = this.element.querySelector(`[data-result="${button.dataset.analyze}"]`);
    button.disabled = true;
    result.hidden = false;
    const cell = result.querySelector('td');
    cell.textContent = 'Analyse en cours...';
    try {
      let analysis = await analyzeSportActivity(button.dataset.analyze);
      let ai = analysis?.ai_analysis;
      // L'IA se génère en tâche de fond: on attend que la réponse arrive.
      for (let attempt = 0; attempt < 20 && ai?.status !== 'available' && (ai?.status === 'pending' || !ai?.status); attempt++) {
        cell.textContent = "Le coach IA analyse ton activité…";
        await new Promise(resolve => setTimeout(resolve, 2000));
        analysis = await analyzeSportActivity(button.dataset.analyze);
        ai = analysis?.ai_analysis;
      }
      const observations = analysis.observations?.length ? analysis.observations.join(' ') : 'Aucun point remarquable calculable.';
      const drift = analysis.cardiac_drift ? ` Dérive cardiaque calculée : ${analysis.cardiac_drift.percent}%.` : '';
      const aiText = ai?.status === 'available' && ai.result?.answer
        ? ` Analyse IA : ${ai.result.answer}`
        : ai?.status === 'pending' || !ai?.status
          ? " Analyse IA en cours de génération, réessaie dans un instant."
          : ai?.status === 'unavailable'
            ? " Analyse IA temporairement indisponible ; les calculs déterministes restent disponibles."
            : '';
      cell.textContent = `${observations}${drift}${aiText}`;
    } catch (error) {
      cell.textContent = "Analyse indisponible pour cette activité.";
    } finally {
      button.disabled = false;
    }
  }

  _duration(seconds) {
    const s = Math.max(0, Number(seconds || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    return h > 0 ? `${h}h ${String(m).padStart(2, '0')}min` : `${m} min`;
  }
  _pace(secPerKm) { const s = Math.round(Number(secPerKm)); const m = Math.floor(s / 60); const ss = s % 60; return `${m}:${String(ss).padStart(2,'0')} /km`; }
  _escape(value) { const el = document.createElement('div'); el.textContent = value || ''; return el.innerHTML; }
}

export function createSportActivitiesPage() { return new SportActivitiesPage(); }
