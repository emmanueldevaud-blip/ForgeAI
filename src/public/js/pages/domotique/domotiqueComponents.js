import { CYCLE_STATUS_LABELS, EXIT_CONDITION_LABELS, OUTPUT_ROLES, escapeHtml, num, parseUTCToLocale, relativeTime, duration } from './domotiqueShared.js';



export function statusStrip(status) {

  const conn = connectionBadge(status);

  const cycle = status.cycle;

  const running = cycle && (cycle.status === 'running' || cycle.status === 'paused');

  const phase = cycle && cycle.current_phase_name ? cycle.current_phase_name : '\u2014';

  const since = running && cycle.started_at ? duration(cycle.started_at) : '\u2014';

  return `

      <div class="domo-strip-item"><span class="domo-strip-label">Raspberry</span><strong>${conn}</strong></div>

      <div class="domo-strip-item"><span class="domo-strip-label">Cycle</span><strong>${cycle ? escapeHtml(CYCLE_STATUS_LABELS[cycle.status] || cycle.status) : 'Aucun'}</strong></div>

      <div class="domo-strip-item"><span class="domo-strip-label">Phase</span><strong>${escapeHtml(phase)}</strong></div>

      <div class="domo-strip-item"><span class="domo-strip-label">Depuis</span><strong>${since}</strong></div>`;

}



export function outputsStatusTable(status) {

  const outputs = (status.outputs || []).filter((o) => o.role !== 'other');

  if (!outputs.length) return '<p class="text-muted">Aucune sortie configurée.</p>';

  return `

    <div class="domo-table-wrap">

      <table class="domo-table">

        <thead><tr><th>Sortie</th><th>État</th></tr></thead>

        <tbody>

          ${outputs.map((o) => `

            <tr>

              <td data-label="Sortie">${escapeHtml(o.name)}</td>

              <td data-label="État"><span class="domo-output-indicator"><span class="domo-dot ${o.state ? 'domo-dot--ok' : 'domo-dot--ko'}"></span>${o.state ? 'ON' : 'OFF'}</span></td>

            </tr>`).join('')}

        </tbody>

      </table>

    </div>`;

}



function connectionBadge(status) {

  if (status.stale && status.status === 'online') {

    return '<span class="domo-dot domo-dot--warn"></span> Donn\u00e9es obsol\u00e8tes';

  }

  if (status.status === 'online') return '<span class="domo-dot domo-dot--ok"></span> Connect\u00e9';

  if (status.status === 'offline') return '<span class="domo-dot domo-dot--ko"></span> D\u00e9connect\u00e9';

  if (status.status === 'error') return '<span class="domo-dot domo-dot--warn"></span> En erreur';

  return '<span class="domo-dot domo-dot--idle"></span> Inconnu';

}





export function phaseTarget(status, kind, history) {

  // Les cibles de phase sont exposees via l'historique (consigne superposee).

  if (!history) return null;

  if (kind === 'temperature') return history.target_temperature;

  return history.target_humidity;

}



export function metricCard(title, cssClass, sensor, unit, target, history) {

  const corrected = sensor && sensor.corrected_value != null ? sensor.corrected_value : null;

  const raw = sensor && sensor.current_value != null ? sensor.current_value : null;

  const shown = corrected ?? raw;

  const value = shown != null ? num(shown) : '\u2014';

  const min = history?.min?.[sensor?.key];

  const max = history?.max?.[sensor?.key];

  const trend = history?.trend?.[sensor?.key];

  const targetLabel = target != null ? `Cible ${num(target)} ${unit}` : 'Aucune consigne active';

  const trendLabel = trend == null || Math.abs(trend) < 0.05

    ? 'stable'

    : trend > 0 ? `\u2197 +${num(trend)}` : `\u2198 ${num(trend)}`;

  return `

      <section class="card domo-card ${cssClass}">

        <div class="card-header"><div><span class="domo-eyebrow">MESURE</span><h2>${escapeHtml(title)}</h2></div></div>

        <div class="card-body">

          <div class="domo-big">${value}<small>${escapeHtml(unit)}</small></div>

          <div class="domo-target">${escapeHtml(targetLabel)}</div>

          <div class="domo-range">

            <span>Min <strong>${min != null ? num(min) : '\u2014'}</strong></span>

            <span>Max <strong>${max != null ? num(max) : '\u2014'}</strong></span>

            <span>Tendance <strong>${escapeHtml(trendLabel)}</strong></span>

          </div>

          ${metricMeta(sensor, history)}

        </div>

      </section>`;

}



export function metricMeta(sensor, history) {

  if (!sensor) return '<p class="text-muted" data-live-meta>Capteur indisponible.</p>';

  if (!sensor.current_at && sensor.current_value == null) return '<p class="text-muted" data-live-meta>Capteur indisponible.</p>';

  const corrected = sensor.corrected_value != null ? sensor.corrected_value : null;

  const raw = sensor.current_value != null ? sensor.current_value : null;

  let text = sensor.current_at ? `Relevé ${relativeTime(sensor.current_at)}` : 'Aucune donnée';

  if (corrected != null && raw != null && Math.abs(corrected - raw) >= 0.05) {

    text += ` Â· Mesure brute ${num(raw)} ${sensor.unit || ''}`.trim();

  }

  return `<p class="text-muted" data-live-meta>${escapeHtml(text)}</p>`;

}



export function chartCard(title, body) {

    return `

      <section class="domo-panel domo-chart-card">

        <div class="domo-panel-header"><span class="domo-eyebrow">COURBES</span><h3>${title}</h3></div>

        <div class="domo-panel-body">${body}</div>

      </section>`;

  }



export function periodSelector(_view, currentPeriod) {

  const periods = [

    { value: '1h', label: '1 h' },

    { value: '3h', label: '3 h' },

    { value: '10h', label: '10 h' },

    { value: '24h', label: '24 h' },

    { value: '3d', label: '3 j' },

    { value: '7d', label: '7 j' },

    { value: 'cycle', label: 'Cycle' },

  ];



  return `

      <div class="domo-period">

        ${periods.map((item) => `<button class="btn btn-sm ${currentPeriod === item.value ? 'btn-primary' : 'btn-secondary'}" type="button" data-period="${item.value}">${item.label}</button>`).join('')}

      </div>`;

}



export function cycleCard(cycle, active, { canControl } = {}) {
    const phaseList = Array.isArray(cycle.phases) && cycle.phases.length ? [...cycle.phases].sort((a, b) => (a.order || 0) - (b.order || 0)) : [];
    const total = cycle.phases_total || phaseList.length || 0;
    let current = cycle.current_phase_order || 0;
    if (!current && total > 0 && (cycle.status === 'running' || cycle.status === 'paused')) current = 1;
    const phaseHours = (p) => {
      const h = (p?.max_duration_hours ?? p?.min_duration_hours);
      return (typeof h === 'number' && h > 0) ? h : 24;
    };
    const totalHours = phaseList.length ? phaseList.reduce((sum, p) => sum + phaseHours(p), 0) : (total || 1) * 24;
    let elapsedCurrentHours = 0;
    if (cycle.phase_started_at) {
      const startMs = new Date(cycle.phase_started_at).getTime();
      if (!Number.isNaN(startMs)) elapsedCurrentHours = Math.max(0, (Date.now() - startMs) / 3600000);
    }
    const phases = [];
    const count = phaseList.length || total;
    for (let i = 0; i < count; i += 1) {
      const p = phaseList[i] || { order: i + 1, name: `Phase ${i + 1}` };
      const order = p.order || (i + 1);
      const state = order < current ? 'done' : order === current ? 'current' : 'todo';
      const icon = state === 'done' ? '✓' : String(order);
      const hours = phaseHours(p);
      const daysLabel = hours % 24 === 0 ? `${hours / 24} j` : `${hours} h`;
      const phaseName = escapeHtml(p.name || `Phase ${order}`);
      let fillPct = state === 'done' ? 100 : state === 'todo' ? 0 : Math.max(4, Math.min(100, (elapsedCurrentHours / hours) * 100));
      if (state === 'current' && (cycle.status === 'paused')) fillPct = Math.max(4, Math.min(100, (elapsedCurrentHours / hours) * 100));
      const label = state === 'current'
        ? `${phaseName}<span class="domo-step-now">En cours</span><span class="domo-step-days">${daysLabel}</span>`
        : `${phaseName}<span class="domo-step-days">${daysLabel}</span>`;
      phases.push(`
        <div class="domo-step domo-step--${state}" style="flex-grow:${hours};flex-basis:0;min-width:90px;">
          <div class="domo-step-dot" aria-hidden="true">${icon}</div>
          <div class="domo-step-label">${label}</div>
          <div class="domo-step-bar" aria-hidden="true"><i style="width:${fillPct}%"></i></div>
        </div>`);
    }
    const started = cycle.started_at
      ? parseUTCToLocale(cycle.started_at, { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
      : '—';
    const overallDoneHours = phaseList.reduce((sum, p) => {
      const order = p.order || 0;
      const hours = phaseHours(p);
      if (order < current) return sum + hours;
      if (order === current) return sum + Math.min(hours, elapsedCurrentHours);
      return sum;
    }, 0);
    const overallPct = totalHours > 0 ? Math.max(0, Math.min(100, (overallDoneHours / totalHours) * 100)) : 0;
    return `
      <section class="card domo-card">
        <div class="card-body">
          <div class="domo-cycle-grid">
            <div><span>Profil</span><strong>${escapeHtml(cycle.profile_name || '—')}</strong></div>
            <div><span>Démarré le</span><strong>${started}</strong></div>
            <div><span>Phase</span><strong>${escapeHtml(cycle.current_phase_name || '—')}${total ? ` <span class="text-muted">(${current}/${total})</span>` : ''}</strong></div>
            <div><span>En phase depuis</span><strong>${cycle.phase_started_at ? duration(cycle.phase_started_at) : '—'}</strong></div>
          </div>
          ${phases.length ? `
          <div class="domo-cycle-progress">
            <div class="domo-cycle-progress-meta">
              <span>Avancement</span>
              <strong>Phase ${current || '—'} sur ${total} · ${Math.round(overallPct)}%</strong>
            </div>
            <div class="domo-stepper" role="list" aria-label="Progression des phases">
              ${phases.join('')}
            </div>
          </div>` : ''}
          ${canControl ? `
            <div class="domo-actions">
              ${cycle.status === 'preparing' ? '<button class="btn btn-primary" type="button" data-cycle-action="start">Démarrer</button>' : ''}
              ${cycle.status === 'running' ? '<button class="btn btn-secondary" type="button" data-cycle-action="pause">Pause</button>' : ''}
              ${cycle.status === 'paused' ? '<button class="btn btn-primary" type="button" data-cycle-action="start">Reprendre</button>' : ''}
              ${active ? '<button class="btn btn-secondary" type="button" data-cycle-action="advance">Phase suivante</button>' : ''}
              ${active ? '<button class="btn btn-danger" type="button" data-cycle-action="stop">Arrêter</button>' : ''}
            </div>` : ''}
        </div>
      </section>`;
  }

export function newCycleForm(status, profiles, { canControl } = {}) {

    const options = (profiles || []).map((profile) => `

      <option value="${profile.id}">${escapeHtml(profile.name)}</option>`).join('');

    const selected = (profiles || [])[0];

    const now = new Date(Date.now() - new Date().getTimezoneOffset() * 60000);

    const startValue = now.toISOString().slice(0, 16);

    return `

      <section class="card domo-card">

        <div class="card-header"><div><span class="domo-eyebrow">NOUVEAU</span><h2>Démarrer un cycle</h2></div></div>

        <div class="card-body">

          ${canControl ? `

          <form class="domo-form" data-new-cycle-form>

            <label>Profil

              <select class="form-control" name="profile_id" required>${options}</select>

            </label>

            <div class="domo-profile-preview" data-profile-preview>${profilePreview(selected)}</div>

            <label>Produit

              <input class="form-control" name="product" type="text" value="Saucisson" maxlength="100">

            </label>

            <label>Diamètre / boyau

              <input class="form-control" name="casing_size" type="text" value="40 mm" maxlength="50">

            </label>

            <label>Date de début

              <input class="form-control" name="started_at" type="datetime-local" value="${startValue}">

            </label>

            <div class="domo-actions">

              <button class="btn btn-primary" type="submit">Démarrer</button>

            </div>

            <small class="text-muted">Les phases du profil sélectionné sont affichées ci-dessus ; modifiables depuis la configuration.</small>

          </form>` : '<p class="text-muted">Permission « domotique.control » requise pour créer un cycle.</p>'}

        </div>

      </section>`;

}



function durationLabel(minHours, maxHours) {

  const fmt = (hours) => {

    if (hours % 24 === 0) return `${num(hours / 24)} j`;

    if (hours > 24) {

      const days = Math.floor(hours / 24);

      const rest = hours % 24;

      return rest ? `${days} j ${rest} h` : `${days} j`;

    }

    return `${num(hours)} h`;

  };

  if (minHours != null && maxHours != null) {

    return minHours === maxHours ? fmt(minHours) : `${fmt(minHours)} - ${fmt(maxHours)}`;

  }

  if (maxHours != null) return fmt(maxHours);

  return `dès ${fmt(minHours)}`;

}



export function profilePreview(profile) {

    if (!profile) return '<p class="text-muted">Aucun profil disponible.</p>';

    const phases = [...(profile.phases || [])].sort((a, b) => a.order - b.order);

    const targets = [];

      targets.push(`<span>Phases <strong>${phases.length}</strong></span>`);

    const rows = phases.map((phase, index) => {

      const details = [];

      if (phase.target_temperature != null) {

        details.push(`${num(phase.target_temperature)} °C ± ${num(phase.tolerance_temperature ?? 0)} °C`);

      }

      if (phase.target_humidity != null) {

        details.push(`${num(phase.target_humidity)} %HR ± ${num(phase.tolerance_humidity ?? 0)} %`);

      }

      if (phase.min_duration_hours != null || phase.max_duration_hours != null) {

        details.push(durationLabel(phase.min_duration_hours, phase.max_duration_hours));

      }

      details.push(`transition ${EXIT_CONDITION_LABELS[phase.exit_condition] || phase.exit_condition}`);

      return `

        <div class="domo-preview-phase">

          <span class="domo-preview-phase-num">${index + 1}</span>

          <strong>${escapeHtml(phase.name)}</strong>

          <span class="domo-preview-phase-detail">${escapeHtml(details.join(' Â· '))}</span>

        </div>`;

    }).join('');

    return `

      ${profile.description ? `<p class="domo-preview-description">${escapeHtml(profile.description)}</p>` : ''}

      <div class="domo-preview-targets">${targets.join('')}</div>

      <div class="domo-preview-phases">${rows || '<span class="text-muted">Aucune phase.</span>'}</div>`;

  }



  // ------------------------------------------------------------------ #

  // Vue Équipements

  // ------------------------------------------------------------------ //



