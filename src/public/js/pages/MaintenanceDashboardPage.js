import { getMaintenanceDashboard } from '../services/maintenanceApi.js';
import { renderLoadingState, renderErrorState } from '../components/DataState.js';
import { notifyError } from '../utils/uiError.js';

function statCard(label, value, hint = '') {
  const display = value === null || value === undefined ? '—' : value;
  return `<div class="card stat-card"><div class="stat-card__label">${label}</div><div class="stat-card__value">${display}</div>${hint ? `<div class="stat-card__hint">${hint}</div>` : ''}</div>`;
}

export class MaintenanceDashboardPage {
  constructor() {
    this.element = null;
    this.data = null;
    this.loading = false;
    this.error = null;
  }

  async loadData() {
    this.loading = true; this.error = null; this._render();
    try { this.data = await getMaintenanceDashboard(); }
    catch (e) { this.error = e?.message || 'Erreur lors du chargement du dashboard maintenance'; notifyError(e, 'Erreur dashboard maintenance'); }
    finally { this.loading = false; this._render(); }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content maintenance-dashboard';
    this._render();
    return this.element;
  }

  _render() {
    if (!this.element) return;
    if (this.loading) { this.element.innerHTML = renderLoadingState('Chargement du tableau de bord maintenance...'); return; }
    if (this.error) {
      this.element.innerHTML = renderErrorState(this.error, 'Réessayer');
      this.element.querySelector('[data-retry], [data-action="retry"]')?.addEventListener('click', () => this.loadData());
      return;
    }
    const d = this.data || {};
    this.element.innerHTML = `
      <div class="page-header"><div class="page-header-left"><h1>Tableau de bord maintenance</h1><p class="page-subtitle">Indicateurs réels: demandes, OT, préventif, coûts.</p></div>
      <div class="page-header-right">
        <button class="btn btn-secondary" data-action="refresh">Actualiser</button>
        <a class="btn btn-secondary" href="/maintenance/requests">Demandes</a>
        <a class="btn btn-secondary" href="/maintenance/work-orders">Ordres de travail</a>
        <a class="btn btn-secondary" href="/maintenance/calendar">Calendrier</a>
      </div></div>
      <div class="stats-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;">
        ${statCard('Demandes ouvertes', d.open_requests)}
        ${statCard('OT ouverts', d.open_work_orders)}
        ${statCard('OT en retard', d.overdue_work_orders)}
        ${statCard('Interventions planifiées', d.planned_interventions)}
        ${statCard('Préventif à venir', d.preventive_due_soon)}
        ${statCard('Équipements en panne', d.equipment_in_breakdown)}
        ${statCard('Coût du mois', d.total_cost_month == null ? null : `${Number(d.total_cost_month).toFixed(2)} €`)}
        ${statCard('Coût annuel', d.total_cost_year == null ? null : `${Number(d.total_cost_year).toFixed(2)} €`)}
        ${statCard('Correctifs (mois)', d.corrective_count_month)}
        ${statCard('Préventifs (mois)', d.preventive_count_month)}
        ${statCard('Temps moyen intervention', d.avg_intervention_hours == null ? null : `${Number(d.avg_intervention_hours).toFixed(1)} h`)}
      </div>`;
    this.element.querySelector('[data-action="refresh"]')?.addEventListener('click', () => this.loadData());
  }
}

export function createMaintenanceDashboardPage() { return new MaintenanceDashboardPage(); }
