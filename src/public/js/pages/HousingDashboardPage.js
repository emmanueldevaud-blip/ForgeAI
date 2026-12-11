import { getHousingDashboard } from '../services/housingApi.js';
import { renderLoadingState, renderErrorState, renderEmptyState } from '../components/DataState.js';
import { notifyError } from '../utils/uiError.js';

function fmtDate(value) {
  if (!value) return '-';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleDateString('fr-FR');
}

function statCard(label, value, hint = '') {
  const display = value === null || value === undefined ? '—' : value;
  return `
    <div class="card stat-card">
      <div class="stat-card__label">${label}</div>
      <div class="stat-card__value">${display}</div>
      ${hint ? `<div class="stat-card__hint">${hint}</div>` : ''}
    </div>`;
}

export class HousingDashboardPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.data = null;
    this.loading = false;
    this.error = null;
  }

  async loadData() {
    this.loading = true;
    this.error = null;
    this._render();
    try {
      this.data = await getHousingDashboard();
    } catch (e) {
      this.error = e?.message || 'Erreur lors du chargement du tableau de bord hébergement';
      notifyError(e, 'Erreur chargement dashboard hébergement');
    } finally {
      this.loading = false;
      this._render();
    }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'housing-dashboard';
    this._render();
    return this.element;
  }

  _render() {
    if (!this.element) return;
    if (this.loading) {
      this.element.innerHTML = renderLoadingState('Chargement du tableau de bord hébergement...');
      return;
    }
    if (this.error) {
      this.element.innerHTML = renderErrorState(this.error, 'Réessayer');
      this.element.querySelector('[data-retry], [data-action="retry"]')?.addEventListener('click', () => this.loadData());
      return;
    }
    const d = this.data || {};
    const arrivals = Array.isArray(d.upcoming_arrivals) ? d.upcoming_arrivals : [];
    const recent = Array.isArray(d.recent_occupancies) ? d.recent_occupancies : [];
    this.element.innerHTML = `
      <div class="page-toolbar" style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px;flex-wrap:wrap;">
        <div>
          <h2 style="margin:0;">Vue d'ensemble hébergement</h2>
          <p class="text-muted" style="margin:4px 0 0;">Indicateurs réels: occupations, arrivées, départs, ménage.</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-secondary" data-action="refresh">Actualiser</button>
          <a class="btn btn-secondary" href="#planning" data-tab-link="planning">Planning</a>
          <a class="btn btn-secondary" href="#cleaning" data-tab-link="cleaning">Ménage</a>
        </div>
      </div>

      <div class="stats-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:16px;">
        ${statCard('Logements', d.total_housings, 'Total')}
        ${statCard('Occupés', d.occupied, d.occupancy_rate == null ? 'Taux indisponible' : `Taux ${Number(d.occupancy_rate).toFixed(0)}%`)}
        ${statCard('Libres', d.free, 'Disponibles')}
        ${statCard('Arrivées du jour', d.arrivals_today)}
        ${statCard('Départs du jour', d.departures_today)}
        ${statCard('À nettoyer', d.to_clean)}
        ${statCard('Indisponibilités', d.unavailabilities)}
      </div>

      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;">
        <div class="card" style="padding:16px;">
          <h3 style="margin-top:0;">Prochaines arrivées</h3>
          ${arrivals.length ? `
            <div class="table-responsive"><table class="data-table"><thead><tr><th>Arrivée</th><th>Logement</th><th>Occupant</th></tr></thead>
            <tbody>
              ${arrivals.slice(0, 8).map(a => `
                <tr>
                  <td>${fmtDate(a.arrival_date)}</td>
                  <td>${a.housing?.room?.name || a.housing?.name || '-'}</td>
                  <td>${a.occupant?.first_name || ''} ${a.occupant?.last_name || ''}</td>
                </tr>`).join('')}
            </tbody></table></div>
          ` : renderEmptyState('Aucune arrivée à venir.')}
        </div>

        <div class="card" style="padding:16px;">
          <h3 style="margin-top:0;">Occupations récentes</h3>
          ${recent.length ? `
            <div class="table-responsive"><table class="data-table"><thead><tr><th>Période</th><th>Logement</th><th>Statut</th></tr></thead>
            <tbody>
              ${recent.slice(0, 8).map(o => `
                <tr>
                  <td>${fmtDate(o.start_date)} → ${fmtDate(o.end_date)}</td>
                  <td>${o.housing?.room?.name || o.housing?.name || '-'}</td>
                  <td>${o.status || '-'}</td>
                </tr>`).join('')}
            </tbody></table></div>
          ` : renderEmptyState('Aucune occupation récente.')}
        </div>
      </div>
    `;

    this.element.querySelector('[data-action="refresh"]')?.addEventListener('click', () => this.loadData());
  }
}

export function createHousingDashboardPage(router) {
  return new HousingDashboardPage(router);
}
