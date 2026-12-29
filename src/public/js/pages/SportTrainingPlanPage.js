import { adaptTrainingPlan, generateTrainingPlan, getTrainingPlan, lockTrainingSession, lockTrainingWeek } from '../services/sportApi.js?v=27';

const PHASE_LABELS = {
  base: 'Base / foncier', development: 'Développement', load: 'Charge', assimilation: 'Assimilation',
  specific: 'Spécifique trail', peak: 'Pic', taper: 'Affûtage', recovery: 'Récupération'
};
const TYPE_LABELS = {
  ef: 'Endurance fondamentale', threshold: 'Seuil / tempo', hills: 'Côtes / D+', downhill: 'Descente / excentrique',
  long_run: 'Sortie longue', back_to_back: 'Enchaînement', strength: 'Renforcement', recovery: 'Récupération',
  mobility: 'Mobilité', race_specific: 'Spécifique course / allure', taper: 'Affûtage'
};
const STATUS_LABELS = { planned: 'Planifiée', completed: 'Réalisée', skipped: 'Manquée', moved: 'Déplacée', adapted: 'Adaptée', canceled: 'Annulée' };

export class SportTrainingPlanPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.plan = null;
    this.loading = false;
    this.message = null;
    this.error = null;
    this.selectedWeekId = null;
  }

  async initialize() { await this.reload(); }

  async reload() {
    this.loading = true; this.error = null;
    try {
      const res = await getTrainingPlan(2027);
      this.plan = res && res.id ? res : (res && res.plan ? res.plan : null);
      if (this.plan && !this.selectedWeekId) {
        const today = new Date().toISOString().slice(0,10);
        const current = (this.plan.weeks || []).find(w => w.week_start <= today && w.week_end >= today);
        this.selectedWeekId = (current || (this.plan.weeks || [])[0] || {}).id || null;
      }
    } catch (e) {
      console.error('Erreur chargement plan:', e); this.error = e; this.plan = null;
    } finally { this.loading = false; }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content sport-page sport-plan-page';
    this._render();
    return this.element;
  }

  _render() {
    if (!this.element) return;
    const plan = this.plan;
    const weeks = (plan?.weeks || []);
    const selectedWeek = weeks.find(w => w.id === this.selectedWeekId) || weeks[0] || null;
    const summary = plan?.summary || {};
    const next = summary.next_session;
    const rec = summary.recovery || {};
    const latest = rec.latest || {};
    const progress = summary.progress || {};
    this.element.innerHTML = `
      <div class="page-header sport-dashboard-header">
        <div class="page-header-left">
          <span class="sport-kicker">FORGEAI SPORT · COACH 2027</span>
          <h1>Plan d'entraînement</h1>
          <p class="page-subtitle">Plan trail/ultra adaptatif, basé sur tes objectifs 2027 et tes données Garmin. Seules les séances futures non verrouillées sont adaptées.</p>
        </div>
        <div class="page-header-actions" style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-secondary" data-action="refresh-plan">Actualiser</button>
          <button class="btn btn-secondary" data-action="adapt-plan" ${!plan ? 'disabled' : ''}>Adapter maintenant</button>
          <button class="btn btn-primary" data-action="generate-plan">${plan ? 'Régénérer le plan' : 'Générer mon plan 2027'}</button>
        </div>
      </div>
      ${this.message ? `<div class="card"><div class="card-body" role="status">${this._esc(this.message)}</div></div>` : ''}
      ${this.error ? `<div class="card"><div class="card-body" role="alert">Erreur: ${this._esc(this.error.message || String(this.error))}</div></div>` : ''}
      ${!plan ? this._renderEmpty() : `
      <div class="sport-dashboard-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:16px;">
        ${this._statCard('Prochain entraînement', next ? `${this._date(next.planned_date)} · ${this._esc(next.title)}` : 'Aucune séance à venir', next ? `${next.duration_min || '—'} min · ${next.distance_km ?? '—'} km · D+ ${next.dplus_m ?? '—'} m` : 'Génère ou actualise le plan.')}
        ${this._statCard('État de forme', rec.available ? `Readiness ${latest.readiness_score ?? 'n/d'} · HRV ${latest.hrv_ms ?? 'n/d'}` : 'Données indisponibles', rec.available ? `Sommeil ${latest.sleep_total_minutes ? Math.round(latest.sleep_total_minutes/60*10)/10+' h' : (rec.sleep_unavailable_reason || 'n/d')} ? FC repos ${latest.resting_hr ?? 'n/d'}` : 'Connecte/synchronise Garmin pour alimenter l’adaptation.')}
        ${this._statCard('Progression', `${progress.completed_sessions ?? 0}/${progress.planned_sessions ?? 0} séances`, `Conformité ${progress.compliance_pct ?? 'n/d'}% · 7j: ${progress.recent_7d?.distance_km ?? 0} km · D+ ${progress.recent_7d?.dplus_m ?? 0} m`)}
        ${this._statCard('Niveau détecté', `${summary.baseline?.level || 'n/d'}`, `Base ${summary.baseline?.weekly_km ?? 'n/d'} km/sem · ${summary.baseline?.weekly_hours ?? 'n/d'} h/sem · D+ ${summary.baseline?.weekly_dplus_m ?? 'n/d'} m/sem`)}
      </div>

      <div class="card sport-card" style="margin-bottom:16px;">
        <div class="card-header"><div><span class="sport-eyebrow">ANALYSE DU COACH</span><h2>Décisions et recommandations</h2></div></div>
        <div class="card-body">
          ${this._renderCoachAnalysis(plan, summary)}
        </div>
      </div>

      <div class="card sport-card" style="margin-bottom:16px;">
        <div class="card-header"><div><span class="sport-eyebrow">MA SEMAINE</span><h2>Vue hebdomadaire</h2></div></div>
        <div class="card-body">
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
            ${weeks.slice(0, 52).map(w => {
              const active = selectedWeek && w.id === selectedWeek.id;
              const current = w.week_start <= new Date().toISOString().slice(0,10) && w.week_end >= new Date().toISOString().slice(0,10);
              return `<button class="btn ${active ? 'btn-primary' : 'btn-secondary'}" data-week-id="${w.id}" style="padding:6px 10px;font-size:12px;${current && !active ? 'border-color:#0ea5e9;':''}">
                ${this._shortDate(w.week_start)}${current ? ' · actuelle' : ''}${w.locked ? ' 🔒' : ''}
              </button>`;
            }).join('')}
          </div>
          ${selectedWeek ? this._renderWeek(selectedWeek) : '<p>Aucune semaine.</p>'}
        </div>
      </div>

      <div class="card sport-card">
        <div class="card-header"><div><span class="sport-eyebrow">HISTORIQUE</span><h2>Modifications du coach</h2></div></div>
        <div class="card-body">
          ${this._renderAdaptations(plan.adaptations || [])}
        </div>
      </div>
      `}
    `;
    this._bind();
  }

  _renderEmpty() {
    return `
      <div class="card sport-card">
        <div class="card-header"><div><span class="sport-eyebrow">PLAN 2027</span><h2>Aucun plan actif</h2></div></div>
        <div class="card-body">
          <p>Génère ton plan personnalisé à partir de tes objectifs 2027, de ton historique Garmin et de tes disponibilités.</p>
          <ul>
            <li>Disponibilité par défaut : 6 à 8 h / semaine</li>
            <li>Course à pied : 4 à 5 séances / semaine</li>
            <li>Renforcement : 2 séances / semaine</li>
            <li>Spécialité : trail / ultra-trail (endurance, D+, résistance musculaire, descentes, enchaînements)</li>
          </ul>
          <p><small>Le moteur utilise les données Garmin disponibles (volume, D+, FC, sommeil/HRV/readiness si présents). Aucune donnée manquante n'est inventée.</small></p>
        </div>
      </div>`;
  }

  _renderCoachAnalysis(plan, summary) {
    const adaptations = (plan.adaptations || []).slice(0, 5);
    const rec = summary.recovery || {};
    const latest = rec.latest || {};
    const risks = [];
    if (latest.readiness_score != null && latest.readiness_score < 45) risks.push(`Readiness basse (${latest.readiness_score}) : réduire l'intensité.`);
    if (latest.sleep_total_minutes != null && latest.sleep_total_minutes < 390) risks.push(`Sommeil court (${Math.round(latest.sleep_total_minutes/60*10)/10} h) : privilégier récupération.`);
    if (latest.hrv_ms != null && latest.hrv_ms < 25) risks.push(`HRV basse (${latest.hrv_ms} ms) : signal de fatigue.`);
    if (!risks.length) risks.push('Aucun signal critique détecté sur les données disponibles.');
    const last = adaptations[0];
    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;">
        <div>
          <h3 style="margin-top:0;">Bilan</h3>
          <p>${this._esc(last ? last.reason : 'Plan généré. Les adaptations apparaîtront ici après synchronisation Garmin ou recalcul.')}</p>
          <p><strong>Conformité :</strong> ${summary.progress?.compliance_pct ?? 'n/d'}% · <strong>Séances réalisées :</strong> ${summary.progress?.completed_sessions ?? 0}</p>
        </div>
        <div>
          <h3 style="margin-top:0;">Points de vigilance</h3>
          <ul>${risks.map(r => `<li>${this._esc(r)}</li>`).join('')}</ul>
        </div>
        <div>
          <h3 style="margin-top:0;">Dernières modifications</h3>
          ${adaptations.length ? `<ul>${adaptations.map(a => `<li><strong>${this._dateTime(a.created_at)}</strong> · ${this._esc(a.trigger_type)} : ${this._esc(a.reason)}</li>`).join('')}</ul>` : '<p>Aucune adaptation enregistrée.</p>'}
        </div>
      </div>`;
  }

  _renderWeek(week) {
    const sessions = week.sessions || [];
    const actualKm = (week.summary_json || {}).actual_km ?? 0;
    const actualD = (week.summary_json || {}).actual_dplus_m ?? 0;
    return `
      <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px;">
        <div>
          <strong>Semaine du ${this._date(week.week_start)}</strong> au ${this._date(week.week_end)}
          <div style="margin-top:4px;color:#64748b;">Phase: ${this._esc(PHASE_LABELS[week.phase] || week.phase)} · Objectif ${week.target_hours ?? '—'} h · ${week.target_km ?? '—'} km · D+ ${week.target_dplus_m ?? '—'} m</div>
          <div style="margin-top:4px;color:#64748b;">Réalisé: ${actualKm} km · D+ ${actualD} m · ${(week.summary_json||{}).completed_sessions ?? 0}/${sessions.length} séances</div>
          ${week.notes ? `<div style="margin-top:6px;font-size:13px;">${this._esc(week.notes)}</div>` : ''}
        </div>
        <div>
          <button class="btn btn-secondary" data-action="toggle-week-lock" data-week-id="${week.id}" data-locked="${week.locked ? '1':'0'}">${week.locked ? 'Déverrouiller la semaine' : 'Verrouiller la semaine'}</button>
        </div>
      </div>
      <div style="overflow:auto;">
        <table class="data-table" style="width:100%;border-collapse:collapse;">
          <thead><tr>
            <th>Date</th><th>Séance</th><th>Objectif</th><th>Durée</th><th>Volume</th><th>D+</th><th>Intensité</th><th>Statut</th><th>Réalisé</th><th>Action</th>
          </tr></thead>
          <tbody>
            ${sessions.map(s => this._renderSessionRow(s)).join('')}
          </tbody>
        </table>
      </div>`;
  }

  _renderSessionRow(s) {
    const actual = s.actual_metrics_json || {};
    const actualText = s.actual_activity_id ? `${actual.distance_km ?? '—'} km · ${actual.duration_min ?? '—'} min · D+ ${actual.dplus_m ?? '—'} m` : '—';
    const statusColor = {completed:'#16a34a', planned:'#64748b', skipped:'#dc2626', adapted:'#d97706', canceled:'#6b7280', moved:'#2563eb'}[s.status] || '#64748b';
    return `<tr>
      <td>${this._date(s.planned_date)}</td>
      <td><strong>${this._esc(s.title)}</strong><div style="font-size:12px;color:#64748b;">${this._esc(TYPE_LABELS[s.session_type] || s.session_type)} · ${this._esc(s.sport_type)}</div></td>
      <td style="min-width:220px;">${this._esc(s.objective || '')}${s.coach_notes ? `<div style="font-size:12px;color:#92400e;margin-top:4px;">Coach: ${this._esc(s.coach_notes)}</div>` : ''}</td>
      <td>${s.duration_min ?? '—'} min</td>
      <td>${s.distance_km ?? '—'} km</td>
      <td>${s.dplus_m ?? '—'} m</td>
      <td>${this._esc(s.intensity_target || '')}${s.hr_zone_target ? `<div style="font-size:12px;color:#64748b;">${this._esc(s.hr_zone_target)}</div>` : ''}</td>
      <td><span style="color:${statusColor};font-weight:600;">${this._esc(STATUS_LABELS[s.status] || s.status)}</span>${s.locked ? ' 🔒' : ''}</td>
      <td style="font-size:12px;">${this._esc(actualText)}</td>
      <td><button class="btn btn-secondary" data-action="toggle-session-lock" data-session-id="${s.id}" data-locked="${s.locked ? '1':'0'}" style="padding:4px 8px;font-size:12px;">${s.locked ? 'Déverrouiller' : 'Verrouiller'}</button></td>
    </tr>`;
  }

  _renderAdaptations(adaptations) {
    if (!adaptations.length) return '<p>Aucune modification enregistrée pour le moment.</p>';
    return `<div style="display:flex;flex-direction:column;gap:10px;">
      ${adaptations.map(a => `
        <div style="border:1px solid #e5e7eb;border-radius:8px;padding:10px;">
          <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
            <strong>${this._esc(a.trigger_type)}</strong>
            <span style="color:#64748b;font-size:12px;">${this._dateTime(a.created_at)} · ${this._esc(a.trigger_source || 'system')}</span>
          </div>
          <div style="margin-top:6px;">${this._esc(a.reason)}</div>
          ${(a.before_json && Object.keys(a.before_json).length) || (a.after_json && Object.keys(a.after_json).length) ? `<details style="margin-top:6px;"><summary>Voir avant / après</summary><pre style="white-space:pre-wrap;font-size:12px;background:#f8fafc;padding:8px;border-radius:6px;">AVANT:\n${this._esc(JSON.stringify(a.before_json || {}, null, 2))}\n\nAPRÈS:\n${this._esc(JSON.stringify(a.after_json || {}, null, 2))}</pre></details>` : ''}
        </div>`).join('')}
    </div>`;
  }

  _bind() {
    this.element.querySelectorAll('[data-week-id]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.getAttribute('data-week-id'));
      if (id) { this.selectedWeekId = id; this._render(); }
    }));
    const refresh = this.element.querySelector('[data-action="refresh-plan"]');
    if (refresh) refresh.addEventListener('click', async () => { await this.reload(); this._render(); });
    const gen = this.element.querySelector('[data-action="generate-plan"]');
    if (gen) gen.addEventListener('click', async () => {
      const replace = this.plan ? window.confirm('Régénérer le plan 2027 ? Le plan actif actuel sera archivé et un nouveau plan sera généré à partir des objectifs et de l’historique Garmin.') : true;
      if (!replace) return;
      gen.disabled = true; gen.textContent = 'Génération...';
      try {
        await generateTrainingPlan({ season_year: 2027, availability_hours_min: 6, availability_hours_max: 8, run_sessions_per_week: 4, strength_sessions_per_week: 2, replace_existing: !!this.plan });
        this.message = 'Plan 2027 généré.'; await this.reload();
      } catch (e) { this.message = e.data?.detail || e.message || 'Erreur génération plan.'; }
      finally { this._render(); }
    });
    const adapt = this.element.querySelector('[data-action="adapt-plan"]');
    if (adapt) adapt.addEventListener('click', async () => {
      adapt.disabled = true; adapt.textContent = 'Adaptation...';
      try {
        const res = await adaptTrainingPlan(this.plan.id, { trigger_type: 'manual', reason: 'Recalcul manuel demandé depuis la page Plan.' });
        this.plan = res.plan || this.plan;
        this.message = `Adaptation terminée (${res.changes_count || 0} changement(s)).`;
        await this.reload();
      } catch (e) { this.message = e.data?.detail || e.message || 'Erreur adaptation.'; }
      finally { this._render(); }
    });
    this.element.querySelectorAll('[data-action="toggle-session-lock"]').forEach(btn => btn.addEventListener('click', async () => {
      const id = Number(btn.getAttribute('data-session-id'));
      const locked = btn.getAttribute('data-locked') === '1';
      try { await lockTrainingSession(id, !locked); this.message = !locked ? 'Séance verrouillée.' : 'Séance déverrouillée.'; await this.reload(); } catch(e){ this.message = e.data?.detail || e.message; }
      this._render();
    }));
    this.element.querySelectorAll('[data-action="toggle-week-lock"]').forEach(btn => btn.addEventListener('click', async () => {
      const id = Number(btn.getAttribute('data-week-id'));
      const locked = btn.getAttribute('data-locked') === '1';
      try { await lockTrainingWeek(id, !locked); this.message = !locked ? 'Semaine verrouillée.' : 'Semaine déverrouillée.'; await this.reload(); } catch(e){ this.message = e.data?.detail || e.message; }
      this._render();
    }));
  }

  _statCard(label, value, sub) {
    return `<div class="card sport-card"><div class="card-body"><div style="font-size:12px;color:#64748b;text-transform:uppercase;letter-spacing:.04em;">${this._esc(label)}</div><div style="font-size:20px;font-weight:700;margin:6px 0;">${this._esc(value)}</div><div style="font-size:13px;color:#475569;">${this._esc(sub || '')}</div></div></div>`;
  }
  _date(v) { return v ? new Date(v + 'T00:00:00').toLocaleDateString('fr-FR', { weekday:'short', day:'numeric', month:'short' }) : '—'; }
  _shortDate(v) { return v ? new Date(v + 'T00:00:00').toLocaleDateString('fr-FR', { day:'2-digit', month:'2-digit' }) : '—'; }
  _dateTime(v) { return v ? new Date(v).toLocaleString('fr-FR') : '—'; }
  _esc(v) { const d = document.createElement('div'); d.textContent = v ?? ''; return d.innerHTML; }
  destroy() { this.element = null; }
}

export function createSportTrainingPlanPage(router) { return new SportTrainingPlanPage(router); }
