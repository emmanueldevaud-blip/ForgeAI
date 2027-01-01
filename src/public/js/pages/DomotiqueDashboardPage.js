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
  if (!phases.length) {
    return '<p class="text-muted">Aucune phase disponible.</p>';
  }

  const toDate = (value) => {
    if (!value) return null;
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? null : d;
  };
  const now = new Date();
  const phaseDurationHours = (p) => {
    const v = p?.max_duration_hours ?? p?.min_duration_hours;
    const n = Number(v);
    return Number.isFinite(n) && n > 0 ? n : null;
  };
  const fmtDuration = (p) => {
    const h = phaseDurationHours(p);
    if (h == null) return '—';
    if (h % 24 === 0) return `${Math.round(h / 24)} j`;
    if (h > 24) return `${num(h / 24)} j`;
    return `${num(h)} h`;
  };

  const total = phases.length;
  const currentOrder = Number(cycle?.current_phase_order);
  const hasCurrent = Number.isFinite(currentOrder) && phases.some((p) => Number(p.order) === currentOrder);
  const cycleStarted = !!cycle?.started_at;
  const currentPhase = hasCurrent ? phases.find((p) => Number(p.order) === currentOrder) : null;
  const currentIndex = hasCurrent ? phases.findIndex((p) => Number(p.order) === currentOrder) + 1 : 0;

  const phaseStartedAt = toDate(cycle?.phase_started_at);
  const cycleStartedAt = toDate(cycle?.started_at);
  const cycleEndedAt = toDate(cycle?.ended_at);
  const isCycleDone = String(cycle?.status || '') === 'completed' || !!cycleEndedAt;
  const isCycleNotStarted = !cycle?.active && !cycleStartedAt && !hasCurrent;

  // Progress calculation (real data only)
  const durations = phases.map(phaseDurationHours);
  const allDurationsKnown = durations.every((d) => d != null);
  let percent = null;
  let percentLabel = '% indisponible';
  let phaseProgressRatio = 0; // 0..1 inside current phase

  if (isCycleDone) {
    percent = 100;
  } else if (!hasCurrent || isCycleNotStarted) {
    percent = 0;
  } else if (allDurationsKnown) {
    const totalHours = durations.reduce((a, b) => a + b, 0);
    const doneHours = durations.slice(0, Math.max(0, currentIndex - 1)).reduce((a, b) => a + b, 0);
    const currentDur = durations[Math.max(0, currentIndex - 1)] || 0;
    let elapsedHours = null;
    if (phaseStartedAt) elapsedHours = Math.max(0, (now.getTime() - phaseStartedAt.getTime()) / 3600000);
    else if (cycleStartedAt && currentIndex === 1) elapsedHours = Math.max(0, (now.getTime() - cycleStartedAt.getTime()) / 3600000);
    if (elapsedHours != null && currentDur > 0) {
      phaseProgressRatio = Math.max(0, Math.min(1, elapsedHours / currentDur));
      percent = Math.round(((doneHours + (currentDur * phaseProgressRatio)) / totalHours) * 100);
      percent = Math.max(0, Math.min(99, percent)); // don't show 100% unless completed
    } else {
      // no real timestamp for current phase progress -> show phase-based floor without inventing
      percent = Math.round((doneHours / totalHours) * 100);
    }
  } else {
    // No durations: fallback to phase-count based progress (explicitly coarse)
    percent = Math.round(((Math.max(0, currentIndex - 1)) / total) * 100);
  }
  if (percent != null) percentLabel = `${percent} %`;

  // Segment widths (proportional to duration when known, else equal)
  const widths = allDurationsKnown
    ? durations.map((d) => (d / durations.reduce((a, b) => a + b, 0)) * 100)
    : phases.map(() => 100 / total);

  const statusFor = (idx) => {
    const phaseNo = idx + 1;
    if (isCycleDone) return 'done';
    if (!hasCurrent) return 'todo';
    if (phaseNo < currentIndex) return 'done';
    if (phaseNo === currentIndex) return 'current';
    return 'todo';
  };
  const statusLabel = (s) => s === 'done' ? 'Terminé' : s === 'current' ? 'En cours' : 'À venir';
  const colorFor = (s) => s === 'done' ? '#22a06a' : s === 'current' ? '#3b82c4' : '#e5e7eb';
  const textColorFor = (s) => s === 'done' ? '#22a06a' : s === 'current' ? '#3b82c4' : '#8b96a3';

  const segments = phases.map((p, idx) => {
    const s = statusFor(idx);
    const w = widths[idx];
    let inner = `<div style="height:100%;width:100%;background:${colorFor(s)}"></div>`;
    if (s === 'current' && phaseProgressRatio > 0 && !isCycleDone) {
      // show partial progress inside active phase segment
      inner = `<div style="height:100%;width:100%;background:#e5e7eb;position:relative"><div style="position:absolute;left:0;top:0;bottom:0;width:${Math.round(phaseProgressRatio * 100)}%;background:${colorFor('current')};transition:width .4s ease"></div></div>`;
    }
    return `<div title="${escapeHtml(p.name || 'Phase')}" style="width:${w}%;height:100%;padding-right:${idx < phases.length - 1 ? '2px' : '0'};box-sizing:border-box">${inner}</div>`;
  }).join('');

  const labels = phases.map((p, idx) => {
    const s = statusFor(idx);
    const w = widths[idx];
    return `<div style="width:${w}%;min-width:0;padding:0 4px 0 0;box-sizing:border-box">
      <div style="font-size:12px;font-weight:${s==='current'?'700':'600'};color:${s==='todo'?'#7b8794':'#243447'};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${escapeHtml(p.name || 'Phase')}</div>
      <div style="font-size:11px;color:#7b8794;margin-top:2px">${escapeHtml(fmtDuration(p))}</div>
      <div style="font-size:11px;font-weight:600;color:${textColorFor(s)};margin-top:2px">${statusLabel(s)}</div>
    </div>`;
  }).join('');

  const headerRight = hasCurrent
    ? `Phase ${currentIndex} sur ${total} · ${percentLabel}`
    : (isCycleDone ? `Terminé · ${percentLabel}` : `Non démarré · ${percentLabel}`);

  const dataNote = (!allDurationsKnown || (!phaseStartedAt && hasCurrent && !isCycleDone))
    ? `<div style="margin-top:8px;font-size:11px;color:#8b96a3">Progression calculée à partir des données disponibles${!allDurationsKnown ? ' (durées de phase manquantes)' : ''}${(!phaseStartedAt && hasCurrent && !isCycleDone) ? ' (date de début de phase manquante)' : ''}.</div>`
    : '';

  return `
    <div class="domo-phase-progress" style="background:#fff">
      <div style="display:flex;justify-content:space-between;gap:12px;align-items:baseline;margin-bottom:10px">
        <div style="font-size:15px;font-weight:700;color:#243447">Avancement</div>
        <div style="font-size:14px;color:#5f6f82"><span style="font-weight:700;color:#243447">${escapeHtml(headerRight)}</span></div>
      </div>
      <div style="overflow-x:auto;padding-bottom:2px">
        <div style="min-width:${Math.max(320, total * 90)}px">
          <div style="height:16px;background:#e5e7eb;border-radius:999px;overflow:hidden;display:flex;width:100%">${segments}</div>
          <div style="display:flex;align-items:flex-start;margin-top:10px;width:100%">${labels}</div>
        </div>
      </div>
      ${dataNote}
    </div>`;
}

export function createDomotiqueDashboardPage(router) {
  return new DomotiqueDashboardPage(router);
}
