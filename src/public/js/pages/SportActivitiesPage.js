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
    this.element.innerHTML = `
      <div class="page-header"><div><h1>Activités sportives</h1><p class="page-subtitle">Historique normalisé des activités importées.</p></div></div>
      <div class="card"><div class="card-body"><div class="table-container"><table class="data-table"><thead><tr><th>Date</th><th>Sport</th><th>Distance</th><th>Durée</th><th>D+</th><th>Actions</th></tr></thead><tbody>
        ${this.loading ? `<tr class="table-loading"><td colspan="6">${renderLoadingState('Chargement des activités...')}</td></tr>` : this.error ? `<tr class="table-error"><td colspan="6">${renderErrorState('Impossible de charger les activités.')}</td></tr>` : this.items.length ? this.items.map(item => `<tr><td>${new Date(item.started_at).toLocaleString('fr-FR')}</td><td>${this._escape(item.activity_name || item.sport_type)}</td><td>${item.distance_m == null ? '-' : `${(item.distance_m / 1000).toFixed(2)} km`}</td><td>${this._duration(item.duration_seconds)}</td><td>${item.elevation_gain_m == null ? '-' : `${Math.round(item.elevation_gain_m)} m`}</td><td><span style="display:inline-flex;gap:4px;align-items:center;"><button class="btn btn-sm btn-secondary" data-analyze="${item.id}" title="Analyser" aria-label="Analyser">🔍</button><button class="btn btn-sm btn-primary" data-publish="${item.id}" title="Générer une publication" aria-label="Générer une publication">📸</button></span></td></tr><tr class="sport-analysis-row" data-result="${item.id}" hidden><td colspan="6"></td></tr>`).join('') : `<tr class="table-empty"><td colspan="6">${renderEmptyState('Aucune activité.')}</td></tr>`}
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
        cell.textContent = 'Le coach IA analyse ton activité…';
        await new Promise(resolve => setTimeout(resolve, 2000));
        analysis = await analyzeSportActivity(button.dataset.analyze);
        ai = analysis?.ai_analysis;
      }
      const observations = analysis.observations?.length ? analysis.observations.join(' ') : 'Aucun point remarquable calculable.';
      const drift = analysis.cardiac_drift ? ` Dérive cardiaque calculée : ${analysis.cardiac_drift.percent}%.` : '';
      const aiText = ai?.status === 'available' && ai.result?.answer
        ? ` Analyse IA : ${ai.result.answer}`
        : ai?.status === 'pending' || !ai?.status
          ? ' Analyse IA en cours de génération, réessaie dans un instant.'
          : ai?.status === 'unavailable'
            ? ' Analyse IA temporairement indisponible; les calculs déterministes restent disponibles.'
            : '';
      cell.textContent = `${observations}${drift}${aiText}`;
    } catch (error) {
      cell.textContent = 'Analyse indisponible pour cette activité.';
    } finally {
      button.disabled = false;
    }
  }

  _duration(seconds) { return `${Math.floor((seconds || 0) / 3600)}h ${String(Math.floor(((seconds || 0) % 3600) / 60)).padStart(2, '0')}min`; }
  _escape(value) { const el = document.createElement('div'); el.textContent = value || ''; return el.innerHTML; }
}

export function createSportActivitiesPage() { return new SportActivitiesPage(); }
