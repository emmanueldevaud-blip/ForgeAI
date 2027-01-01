import { getDomotiqueDashboard, getDomotiqueHistory } from '../services/domotiqueApi.js?v=3';
import { listSurveillanceCameras } from '../services/surveillanceApi.js';
import { escapeHtml, num, relativeTime } from './domotique/domotiqueShared.js';
import { renderLoadingState } from '../components/DataState.js';

export class DomotiqueDashboardPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.data = null;
    this.cameras = [];
    this.temperatureHistory = null;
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
      const [data, camerasRes, history] = await Promise.all([
        getDomotiqueDashboard(),
        listSurveillanceCameras().catch(() => ({ cameras: [] })),
        getDomotiqueHistory('1h').catch(() => null),
      ]);
      this.data = data;
      this.temperatureHistory = history;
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

    const connBadge = `<span class="domo-connection ${conn.online ? 'is-online' : 'is-offline'}" role="status"><span class="domo-dot ${conn.online ? 'domo-dot--ok' : 'domo-dot--ko'}" aria-hidden="true"></span>${conn.online ? 'En ligne' : 'Hors ligne'}</span>`;
    const stale = conn.stale ? '<span class="badge badge-warning">Données anciennes</span>' : '';
    const tempVal = temp.corrected_value ?? temp.value;
    const humVal = hum.corrected_value ?? hum.value;
    const cameras = this.cameras;
    const camerasOnline = cameras.filter((c) => c.enabled).length;
    const tempSeries = this.temperatureHistory?.series?.temperature || [];
    const trend = temperatureTrend(tempSeries);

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
                <div class="kpi-sub">${conn.online && conn.connected_since ? `Connectée depuis ${escapeHtml(relativeTime(conn.connected_since))}` : dev.last_seen_at ? `Dernier contact ${escapeHtml(relativeTime(dev.last_seen_at))}` : 'Aucune donnée de connexion'}</div>
              </div>
              <div class="kpi-card">
                <div class="kpi-label">Température</div>
                <div class="kpi-value">${tempVal != null ? `${escapeHtml(num(tempVal))} °C` : '—'}</div>
                <div class="kpi-sub">${temp.at ? `Relevé ${escapeHtml(relativeTime(temp.at))}` : 'Capteur indisponible'}</div>
                <div class="domo-temp-trend">${trend ? escapeHtml(trend.label) : 'Tendance indisponible'}</div>
                ${temperatureSparkline(tempSeries)}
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

      <section class="card domo-card domo-card--timeline" style="margin-top:16px">
        <div class="card-header"><div><span class="domo-eyebrow">CAVE</span><h2>Étapes du séchage</h2></div></div>
        <div class="card-body">${dryingTimeline(cycle)}</div>
      </section>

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

export function temperatureTrend(series) {
  const points = (Array.isArray(series) ? series : []).filter((point) => point?.v != null && Number.isFinite(Number(point.v)));
  if (points.length < 2) return null;
  const quarter = Math.max(1, Math.floor(points.length / 4));
  const average = (items) => items.reduce((sum, point) => sum + Number(point.v), 0) / items.length;
  const delta = average(points.slice(-quarter)) - average(points.slice(0, quarter));
  return { delta, label: `${delta > 0.05 ? 'En hausse' : delta < -0.05 ? 'En baisse' : 'Stable'} (${delta > 0 ? '+' : ''}${num(delta)} °C sur 1 h)` };
}

export function temperatureSparkline(series) {
  const points = (Array.isArray(series) ? series : []).filter((point) => point?.v != null && Number.isFinite(Number(point.v)));
  if (!points.length) return '<p class="domo-temp-empty">Aucune mesure disponible sur la dernière heure.</p>';
  if (points.length === 1) return `<div class="domo-sparkline-wrap"><svg class="domo-sparkline" viewBox="0 0 240 48" role="img" aria-label="Une mesure de température sur la dernière heure"><circle cx="120" cy="24" r="3" /></svg><div class="domo-chart-labels"><span>1 h</span><span>${escapeHtml(num(points[0].v))} °C</span><span>Maintenant</span></div></div>`;
  const values = points.map((point) => Number(point.v));
  const min = Math.min(...values); const max = Math.max(...values); const span = max - min || 1;
  const coords = values.map((value, index) => `${(index / (values.length - 1) * 236 + 2).toFixed(1)},${(44 - (value - min) / span * 40).toFixed(1)}`).join(' ');
  return `<div class="domo-sparkline-wrap"><svg class="domo-sparkline" viewBox="0 0 240 48" role="img" aria-label="Tendance de température sur la dernière heure, ${points.length} mesures"><polyline points="${coords}" /></svg><div class="domo-chart-labels"><span>1 h</span><span>${escapeHtml(num(min))}–${escapeHtml(num(max))} °C</span><span>Maintenant</span></div></div>`;
}

export function dryingTimeline(cycle) {
  const phases = (cycle?.phases || []).slice().sort((a, b) => Number(a.order) - Number(b.order));
  if (!cycle?.active || !phases.length || cycle.current_phase_order == null) {
    return '<p class="text-muted">Aucune étape de séchage disponible.</p>';
  }

  const toDate = (value) => {
    if (!value) return null;
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? null : d;
  };
  const dayStart = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const fmtDay = (d) => d.toLocaleDateString('fr-FR', { weekday: 'short', day: '2-digit', month: '2-digit' });
  const fmtDayLong = (d) => d.toLocaleDateString('fr-FR', { weekday: 'long', day: '2-digit', month: 'long', year: 'numeric' });

  const startedAt = toDate(cycle.started_at);
  const phaseStartedAt = toDate(cycle.phase_started_at);
  const endedAt = toDate(cycle.ended_at);
  const currentPhase = phases.find((p) => Number(p.order) === Number(cycle.current_phase_order)) || null;

  // Explicit fallback when no real dates are available
  if (!startedAt) {
    const fallback = phases.map((phase) => {
      const state = Number(phase.order) < Number(cycle.current_phase_order) ? 'done' : Number(phase.order) === Number(cycle.current_phase_order) ? 'current' : 'todo';
      const label = state === 'done' ? 'Terminée' : state === 'current' ? 'En cours' : 'À venir';
      const duration = phase.min_duration_hours != null || phase.max_duration_hours != null
        ? `${phase.min_duration_hours != null ? `${num(phase.min_duration_hours)} h` : ''}${phase.min_duration_hours != null && phase.max_duration_hours != null ? ' à ' : ''}${phase.max_duration_hours != null ? `${num(phase.max_duration_hours)} h max` : ''}`
        : '';
      return `<li class="domo-drying-step is-${state}"><span class="domo-drying-step-state">${label}</span><strong>${escapeHtml(phase.name || 'Étape')}</strong>${duration ? `<span class="domo-drying-step-duration">${escapeHtml(duration)}</span>` : ''}<span class="domo-drying-step-duration">Date non disponible</span></li>`;
    }).join('');
    return `<div class="domo-drying-fallback"><p class="text-muted" style="margin:0 0 8px">Dates indisponibles : affichage par étapes (repli). La date de début du cycle n'est pas renseignée.</p><ol class="domo-drying-timeline" aria-label="Étapes du cycle de séchage">${fallback}</ol></div>`;
  }

  // Day-by-day view from real start date
  const startDay = dayStart(startedAt);
  const endDay = dayStart(endedAt || new Date());
  const maxDays = 45;
  const totalDays = Math.max(1, Math.min(maxDays, Math.round((endDay - startDay) / 86400000) + 1));
  const truncated = Math.round((endDay - startDay) / 86400000) + 1 > maxDays;
  const phaseStartDay = phaseStartedAt ? dayStart(phaseStartedAt) : null;

  const rows = [];
  for (let i = 0; i < totalDays; i += 1) {
    const d = new Date(startDay.getFullYear(), startDay.getMonth(), startDay.getDate() + i);
    const isStart = i === 0;
    const isCurrentPhaseStart = phaseStartDay && d.getTime() === phaseStartDay.getTime();
    const isEnd = endedAt && d.getTime() === endDay.getTime();
    const isToday = !endedAt && d.getTime() === dayStart(new Date()).getTime();

    let marker = '';
    let markerClass = 'is-muted';
    if (isEnd) {
      marker = `Fin du cycle${cycle.status_label ? ` (${escapeHtml(cycle.status_label)})` : ''}`;
      markerClass = 'is-done';
    } else if (isCurrentPhaseStart) {
      marker = `Début phase actuelle : ${escapeHtml(currentPhase?.name || 'Phase')}`;
      markerClass = 'is-current';
    } else if (isStart) {
      marker = 'Début du cycle';
      markerClass = 'is-done';
    } else if (isToday) {
      marker = `En cours${currentPhase?.name ? ` — ${escapeHtml(currentPhase.name)}` : ''}`;
      markerClass = 'is-current';
    }

    const bg = markerClass==='is-current' ? '#eff6ff' : (markerClass==='is-done' ? '#f0fdf4' : '#f8fafc');
    const border = markerClass==='is-current' ? '#bfdbfe' : (markerClass==='is-done' ? '#bbf7d0' : '#e2e8f0');
    rows.push(`<li class="domo-drying-day ${markerClass}" style="display:flex;gap:10px;align-items:flex-start;padding:8px 10px;border:1px solid ${border};background:${bg};border-radius:8px"><span class="domo-drying-day-date" title="${escapeHtml(fmtDayLong(d))}" style="min-width:92px;font-weight:600;color:#334155;text-transform:capitalize">${escapeHtml(fmtDay(d))}</span><span class="domo-drying-day-marker" style="color:#475569">${marker || '<span class=\"text-muted\">—</span>'}</span></li>`);
  }

  const phasesSummary = phases.map((phase) => {
    const state = Number(phase.order) < Number(cycle.current_phase_order) ? 'done' : Number(phase.order) === Number(cycle.current_phase_order) ? 'current' : 'todo';
    const label = state === 'done' ? 'Terminée' : state === 'current' ? 'En cours' : 'À venir';
    const duration = phase.min_duration_hours != null || phase.max_duration_hours != null
      ? `${phase.min_duration_hours != null ? `${num(phase.min_duration_hours)} h` : ''}${phase.min_duration_hours != null && phase.max_duration_hours != null ? ' à ' : ''}${phase.max_duration_hours != null ? `${num(phase.max_duration_hours)} h max` : ''}`
      : '';
    const dateInfo = (state === 'current' && phaseStartedAt)
      ? `Début réel : ${escapeHtml(phaseStartedAt.toLocaleDateString('fr-FR'))}`
      : (state === 'done' ? 'Date de fin non disponible' : 'Date de début non disponible');
    return `<li class="domo-drying-step is-${state}"><span class="domo-drying-step-state">${label}</span><strong>${escapeHtml(phase.name || 'Étape')}</strong>${duration ? `<span class="domo-drying-step-duration">${escapeHtml(duration)}</span>` : ''}<span class="domo-drying-step-duration">${dateInfo}</span></li>`;
  }).join('');

  return `
    <div class="domo-drying-by-day">
      <p class="text-muted" style="margin:0 0 8px">Vue par jour (dates réelles). ${truncated ? `Affichage limité aux ${maxDays} premiers jours.` : ''}${!phaseStartedAt ? ' Date de début de phase actuelle indisponible.' : ''}</p>
      <ol class="domo-drying-day-list" aria-label="Timeline de séchage par jour" style="list-style:none;padding:0;margin:0;display:grid;gap:6px">${rows.join('')}</ol>
      <details style="margin-top:10px">
        <summary class="text-muted" style="cursor:pointer">Détail des étapes</summary>
        <ol class="domo-drying-timeline" aria-label="Étapes du cycle de séchage" style="margin-top:8px">${phasesSummary}</ol>
      </details>
    </div>`;
}

export function createDomotiqueDashboardPage(router) {
  return new DomotiqueDashboardPage(router);
}
