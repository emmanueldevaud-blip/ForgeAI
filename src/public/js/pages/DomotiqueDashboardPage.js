import { getDomotiqueDashboard } from '../services/domotiqueApi.js?v=3';
import { listSurveillanceCameras } from '../services/surveillanceApi.js';
import { escapeHtml, num, relativeTime } from './domotique/domotiqueShared.js';
import { renderLoadingState } from '../components/DataState.js';

export class DomotiqueDashboardPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.data = null;
    this.cameras = [];
    this.error = null;
    this.loading = false;
  }

  async initialize() {
    await this.load();
  }

  async load() {
    this.loading = true;
    this.error = null;
    try {
      const [data, camerasRes] = await Promise.all([
        getDomotiqueDashboard(),
        listSurveillanceCameras().catch(() => ({ cameras: [] })),
      ]);
      this.data = data;
      this.cameras = camerasRes?.cameras || camerasRes || [];
      if (!Array.isArray(this.cameras)) this.cameras = [];
    } catch (e) {
      this.error = e;
    } finally {
      this.loading = false;
    }
  }

  render() {
    if (!this.element) {
      this.element = document.createElement('div');
      this.element.className = 'page-content';
    }
    if (this.loading) {
      this.element.innerHTML = renderLoadingState('Chargement du tableau de bord domotique...');
      return this.element;
    }
    if (this.error) {
      this.element.innerHTML = `
        <div class="card"><div class="card-body">
          <p class="text-danger">Erreur : ${escapeHtml(this.error.message || 'inconnue')}</p>
          <button class="btn btn-secondary" type="button" data-action="retry">Réessayer</button>
        </div></div>`;
      this._bind();
      return this.element;
    }

    const d = this.data || {};
    const conn = d.connection || {};
    const dev = d.device || {};
    const temp = d.sensors?.temperature || {};
    const hum = d.sensors?.humidity || {};
    const cycle = d.cycle || {};
    const events = d.recent_events || [];

    const connBadge = conn.online
      ? '<span class="badge badge-success">Connecté</span>'
      : '<span class="badge badge-danger">Hors ligne</span>';
    const stale = conn.stale ? '<span class="badge badge-warning">Données anciennes</span>' : '';
    const tempVal = temp.corrected_value ?? temp.value;
    const humVal = hum.corrected_value ?? hum.value;
    const cameras = this.cameras;
    const camerasOnline = cameras.filter((c) => c.enabled).length;

    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <span class="domo-eyebrow">DOMOTIQUE</span>
          <h1>Tableau de bord</h1>
          <p class="page-subtitle">Vue d'ensemble du module domotique</p>
        </div>
      </div>

      <div class="domo-cards">
        <section class="card domo-card">
          <div class="card-header">
            <div><span class="domo-eyebrow">CAVE</span><h2>La Cave</h2></div>
            <a class="btn btn-sm btn-secondary" href="/domotique" data-link>Ouvrir</a>
          </div>
          <div class="card-body">
            <div class="kpi-grid">
              <div class="kpi-card">
                <div class="kpi-label">Connexion</div>
                <div class="kpi-value" style="font-size:1.1rem">${connBadge} ${stale}</div>
                <div class="kpi-sub">${dev.last_seen_at ? `Dernière vue ${escapeHtml(relativeTime(dev.last_seen_at))}` : 'Aucune donnée'}</div>
              </div>
              <div class="kpi-card">
                <div class="kpi-label">Température</div>
                <div class="kpi-value">${tempVal != null ? `${escapeHtml(num(tempVal))} °C` : '—'}</div>
                <div class="kpi-sub">${temp.at ? `Relevé ${escapeHtml(relativeTime(temp.at))}` : 'Capteur indisponible'}</div>
              </div>
              <div class="kpi-card">
                <div class="kpi-label">Humidité</div>
                <div class="kpi-value">${humVal != null ? `${escapeHtml(num(humVal))} %` : '—'}</div>
                <div class="kpi-sub">${hum.at ? `Relevé ${escapeHtml(relativeTime(hum.at))}` : 'Capteur indisponible'}</div>
              </div>
              <div class="kpi-card">
                <div class="kpi-label">Cycle</div>
                <div class="kpi-value" style="font-size:1.1rem">${cycle.active ? escapeHtml(cycle.status_label || cycle.status || 'Actif') : 'Aucun cycle actif'}</div>
                <div class="kpi-sub">${cycle.active ? escapeHtml([cycle.name, cycle.current_phase_name].filter(Boolean).join(' · ') || '—') : 'Séchoir à l’arrêt'}</div>
              </div>
            </div>
          </div>
        </section>

        <section class="card domo-card">
          <div class="card-header">
            <div><span class="domo-eyebrow">SURVEILLANCE</span><h2>Caméras</h2></div>
            <a class="btn btn-sm btn-secondary" href="/domotique/surveillance" data-link>Ouvrir</a>
          </div>
          <div class="card-body">
            <div class="kpi-grid">
              <div class="kpi-card">
                <div class="kpi-label">Caméras configurées</div>
                <div class="kpi-value">${cameras.length}</div>
                <div class="kpi-sub">${camerasOnline} activée(s)</div>
              </div>
            </div>
            ${cameras.length ? `
              <div class="table-container" style="margin-top:12px">
                <table class="data-table">
                  <thead><tr><th>Nom</th><th>Statut</th></tr></thead>
                  <tbody>
                    ${cameras.slice(0, 6).map((c) => `
                      <tr>
                        <td>${escapeHtml(c.name || `Caméra ${c.id}`)}</td>
                        <td>${c.enabled ? '<span class="badge badge-success">Active</span>' : '<span class="badge">Inactive</span>'}</td>
                      </tr>`).join('')}
                  </tbody>
                </table>
              </div>` : '<p class="text-muted" style="margin-top:12px">Aucune caméra configurée.</p>'}
          </div>
        </section>
      </div>

      <section class="card" style="margin-top:16px">
        <div class="card-header">
          <div><span class="domo-eyebrow">CAVE</span><h2>Événements récents</h2></div>
          <a class="btn btn-sm btn-secondary" href="/domotique" data-link>Voir la cave</a>
        </div>
        <div class="card-body">
          ${events.length ? `
            <div class="table-container">
              <table class="data-table">
                <thead><tr><th>Date</th><th>Niveau</th><th>Message</th></tr></thead>
                <tbody>
                  ${events.map((e) => `
                    <tr>
                      <td>${e.created_at ? new Date(e.created_at).toLocaleString('fr-FR') : '—'}</td>
                      <td>${escapeHtml(e.level || 'info')}</td>
                      <td>${escapeHtml(e.message || e.type || '')}</td>
                    </tr>`).join('')}
                </tbody>
              </table>
            </div>` : '<p class="text-muted">Aucun événement récent.</p>'}
        </div>
      </section>
    `;
    this._bind();
    return this.element;
  }

  _bind() {
    const retry = this.element?.querySelector('[data-action="retry"]');
    if (retry) {
      retry.addEventListener('click', async () => {
        await this.load();
        this.render();
      });
    }
  }
}

export function createDomotiqueDashboardPage(router) {
  return new DomotiqueDashboardPage(router);
}
