import { getDomotiqueDashboard } from '../services/domotiqueApi.js?v=3';
import { escapeHtml, num, relativeTime } from './domotique/domotiqueShared.js';

export class DomotiqueDashboardPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.data = null;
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
      this.data = await getDomotiqueDashboard();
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
      this.element.innerHTML = `<div class="card"><div class="card-body">Chargement...</div></div>`;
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

    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <span class="domo-eyebrow">DOMOTIQUE</span>
          <h1>Tableau de bord — La Cave</h1>
          <p class="page-subtitle">Vue synthétique du séchoir</p>
        </div>
        <div class="page-header-right">
          <a class="btn btn-secondary" href="/domotique" data-link>Ouvrir La Cave</a>
        </div>
      </div>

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

      <section class="card" style="margin-top:16px">
        <div class="card-header"><h2>Événements récents</h2></div>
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
