import { createSportGoal, getSportSeason, listSportGoals, updateSportGoal } from '../services/sportApi.js?v=27';

const GOAL_TYPES = [
  { value: 'race', label: 'Course trail/ultra', unit: 'km' },
  { value: 'distance', label: 'Distance', unit: 'km' },
  { value: 'elevation', label: 'Dénivelé positif', unit: 'm' },
  { value: 'duration', label: 'Durée', unit: 'min' },
  { value: 'activities', label: "Nombre d'activités", unit: 'activités' },
];

export class SportGoalsPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.goals = [];
    this.season = null;
    this.year = 2027;
    this.error = null;
    this.message = null;
    this.saving = false;
  }

  async initialize() {
    this.error = null;
    try {
      const [goals, season] = await Promise.all([listSportGoals(), getSportSeason(this.year)]);
      this.goals = Array.isArray(goals) ? goals : [];
      this.season = season || null;
    } catch (error) {
      console.error('Erreur chargement objectifs:', error);
      this.error = error;
      this.goals = []; this.season = null;
    }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content sport-goals';
    this._renderContent();
    return this.element;
  }

  _renderContent() {
    if (!this.element) return;
    const season = this.season || {};
    const goals = season.goals || this.goals.map(g => ({...g, recent_28d: {}}));
    const realized = season.realized || {};
    const projected = season.projected || {};
    const risks = season.risks || [];
    this.element.innerHTML = `
      <div class="page-header sport-dashboard-header">
        <div class="page-header-left">
          <span class="sport-kicker">FORGEAI SPORT · SAISON ${this.year}</span>
          <h1>Objectifs ${this.year}</h1>
          <p class="page-subtitle">Saison trail/ultra : courses A/B/C, progression annuelle, comparaison prévu/réalisé Garmin et risques. Un changement d'objectif peut déclencher l'adaptation du plan.</p>
        </div>
        <div class="page-header-actions" style="display:flex;gap:8px;align-items:center;">
          <label style="font-size:13px;">Saison <input data-season-year type="number" min="2024" max="2100" value="${this.year}" class="form-control" style="width:100px;display:inline-block;"></label>
        </div>
      </div>
      ${this.error ? '<div class="card" role="alert"><div class="card-body">Impossible de charger les objectifs.</div></div>' : ''}

      <div class="sport-dashboard-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:16px;">
        ${this._stat('Volume réalisé', `${realized.distance_km ?? 0} km`, `Projection année: ${projected.distance_km ?? 'n/d'} km`)}
        ${this._stat('D+ réalisé', `${realized.dplus_m ?? 0} m`, `Projection année: ${projected.dplus_m ?? 'n/d'} m`)}
        ${this._stat('Temps / charge', `${realized.duration_hours ?? 0} h`, `${realized.activities_count ?? 0} activités · ${realized.active_days ?? 0} jours actifs`)}
        ${this._stat('Risques', (risks[0]?.level || 'ok').toUpperCase(), risks.slice(0,2).map(r => this._esc(r.message)).join(' · ') || 'Aucun risque détecté')}
      </div>

      <div class="card sport-card" style="margin-bottom:16px;">
        <div class="card-header"><div><span class="sport-eyebrow">NOUVEL OBJECTIF / COURSE</span><h2>Ajouter un objectif 2027</h2></div></div>
        <div class="card-body">
          <form data-goal-form>
            <div class="form-row">
              <label><span>Nom</span><input class="form-control" name="name" maxlength="200" placeholder="UTPMA 2027" required></label>
              <label><span>Type</span><select class="form-control" name="goal_type">${GOAL_TYPES.map(type => `<option value="${type.value}" ${type.value==='race'?'selected':''}>${type.label}</option>`).join('')}</select></label>
              <label><span>Priorité</span><select class="form-control" name="priority"><option value="A">A (objectif principal)</option><option value="B">B</option><option value="C">C</option><option value="">Non définie</option></select></label>
            </div>
            <div class="form-row">
              <label><span>Date cible / course</span><input class="form-control" name="target_date" type="date"></label>
              <label><span>Type course</span><select class="form-control" name="race_type"><option value="ultra">Ultra-trail</option><option value="trail">Trail</option><option value="road">Route</option><option value="other">Autre</option></select></label>
              <label><span>Objectif</span><select class="form-control" name="objective_kind"><option value="performance">Performance</option><option value="preparation">Préparation</option><option value="finish">Finir / gestion</option></select></label>
            </div>
            <div class="form-row">
              <label><span>Distance (km)</span><input class="form-control" name="distance_km" type="number" min="0" step="0.1" placeholder="105"></label>
              <label><span>D+ (m)</span><input class="form-control" name="elevation_gain_m" type="number" min="0" step="10" placeholder="5000"></label>
              <label><span>D- (m)</span><input class="form-control" name="elevation_loss_m" type="number" min="0" step="10" placeholder="5000"></label>
            </div>
            <div class="form-row">
              <label><span>Temps cible (hh:mm, optionnel)</span><input class="form-control" name="target_time" type="text" placeholder="18:30"></label>
              <label><span>Stratégie course / notes</span><input class="form-control" name="race_strategy" maxlength="300" placeholder="Départ prudent, marche active en montées, ravitos réguliers"></label>
              <label><span>Statut</span><select class="form-control" name="status"><option value="active">Actif</option><option value="planned">Planifié</option><option value="done">Terminé</option></select></label>
            </div>
            <div class="form-actions">
              <button class="btn btn-primary" type="submit" ${this.saving ? 'disabled' : ''}>${this.saving ? 'Enregistrement…' : 'Créer l’objectif'}</button>
              <span data-goal-message role="status">${this._esc(this.message || '')}</span>
            </div>
          </form>
        </div>
      </div>

      <div class="card sport-card" style="margin-bottom:16px;">
        <div class="card-header"><div><span class="sport-eyebrow">VISION SAISON</span><h2>Progression annuelle & risques</h2></div></div>
        <div class="card-body">
          ${(risks || []).length ? `<ul>${risks.map(r => `<li><strong>${this._esc(r.level || '')}</strong> · ${this._esc(r.message || '')}</li>`).join('')}</ul>` : '<p>Aucun risque identifié.</p>'}
          <p style="font-size:13px;color:#64748b;">Comparaison prévu/réalisé basée sur les activités Garmin synchronisées. Les métriques absentes ne sont pas inventées.</p>
        </div>
      </div>

      <div class="sport-dashboard-grid sport-dashboard-grid--main">
        ${goals.length
          ? goals.map(goal => this._goalCard(goal)).join('')
          : `<div class="card sport-card"><div class="card-body">${this._empty('Aucun objectif', 'Crée tes courses A/B/C pour la saison 2027.')}</div></div>`}
      </div>
    `;
    this._bindEvents();
  }

  _bindEvents() {
    const yearInput = this.element.querySelector('[data-season-year]');
    if (yearInput) yearInput.addEventListener('change', async () => { this.year = Number(yearInput.value || 2027); await this.initialize(); this._renderContent(); });

    const form = this.element.querySelector('[data-goal-form]');
    if (!form) return;
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (this.saving) return;
      const data = Object.fromEntries(new FormData(form).entries());
      const targetSeconds = this._parseDuration(data.target_time);
      const payload = {
        name: (data.name || '').trim(),
        goal_type: data.goal_type || 'race',
        target_value: data.distance_km ? Number(data.distance_km) : null,
        unit: data.distance_km ? 'km' : (data.elevation_gain_m ? 'm' : null),
        target_date: data.target_date || null,
        priority: data.priority || null,
        race_type: data.race_type || null,
        distance_km: data.distance_km ? Number(data.distance_km) : null,
        elevation_gain_m: data.elevation_gain_m ? Number(data.elevation_gain_m) : null,
        elevation_loss_m: data.elevation_loss_m ? Number(data.elevation_loss_m) : null,
        target_duration_seconds: targetSeconds,
        objective_kind: data.objective_kind || null,
        season_year: this.year,
        status: data.status || 'active',
        metadata_json: { race_strategy: (data.race_strategy || '').trim() }
      };
      if (!payload.name) return;
      this.saving = true; this.message = null;
      const button = form.querySelector('button[type="submit"]');
      if (button) { button.disabled = true; button.textContent = 'Enregistrement…'; }
      try {
        await createSportGoal(payload);
        this.message = 'Objectif créé. Si un plan actif existe, il sera réévalué.';
      } catch (error) {
        this.message = error.data?.detail || error.message || 'Erreur lors de la création.';
      } finally { this.saving = false; }
      await this.initialize();
      this._renderContent();
    });

    this.element.querySelectorAll('[data-goal-status]').forEach(select => {
      select.addEventListener('change', async () => {
        const id = Number(select.getAttribute('data-goal-status'));
        try {
          await updateSportGoal(id, { status: select.value, season_year: this.year });
          this.message = 'Objectif mis à jour. Le plan a été réévalué si nécessaire.';
          await this.initialize(); this._renderContent();
        } catch (e) { this.message = e.data?.detail || e.message; this._renderContent(); }
      });
    });
  }

  _goalCard(goal) {
    const recent = goal.recent_28d || {};
    const badge = goal.priority ? `Priorité ${goal.priority}` : 'Priorité n/d';
    const target = [goal.distance_km ? `${goal.distance_km} km` : null, goal.elevation_gain_m ? `D+ ${goal.elevation_gain_m} m` : null].filter(Boolean).join(' · ') || (goal.target_value != null ? `${goal.target_value} ${goal.unit || ''}` : '—');
    const time = goal.target_duration_seconds ? this._fmtDuration(goal.target_duration_seconds) : null;
    const progress = goal.progress_status || 'on_track';
    const progressLabel = {on_track:'En trajectoire', at_risk:'À risque', late:'En retard', approaching:'Approche objectif'}[progress] || progress;
    return `
      <article class="card sport-card">
        <div class="card-header"><div><span class="sport-eyebrow">${this._esc(badge)} · ${this._esc(goal.race_type || goal.goal_type || 'objectif')}</span><h2>${this._esc(goal.name)}</h2></div></div>
        <div class="card-body">
          <div class="sport-goal-row"><span>Date / échéance</span><strong>${goal.target_date ? this._date(goal.target_date) : '—'} ${goal.days_remaining != null ? `(${goal.days_remaining} j)` : ''}</strong></div>
          <div class="sport-goal-row"><span>Cible</span><strong>${this._esc(target)}${time ? ` · ${time}` : ''}</strong></div>
          <div class="sport-goal-row"><span>Type d'objectif</span><strong>${this._esc(goal.objective_kind || '—')}</strong></div>
          <div class="sport-goal-row"><span>Réalisé 28 jours</span><strong>${recent.distance_km ?? 0} km · D+ ${recent.dplus_m ?? 0} m · ${recent.duration_hours ?? 0} h</strong></div>
          <div class="sport-goal-row"><span>Statut progression</span><strong>${this._esc(progressLabel)}</strong></div>
          <div class="sport-goal-row"><span>Stratégie / notes</span><strong>${this._esc((goal.metadata_json || {}).race_strategy || '—')}</strong></div>
          ${(goal.reasons || []).length ? `<div style="margin-top:8px;font-size:13px;color:#475569;">${goal.reasons.map(r => `<div>· ${this._esc(r)}</div>`).join('')}</div>` : ''}
          <div style="margin-top:10px;">
            <label style="font-size:13px;">Statut
              <select class="form-control" data-goal-status="${goal.id}">
                ${['active','planned','done','achieved','missed','cancelled'].map(s => `<option value="${s}" ${goal.status===s?'selected':''}>${s}</option>`).join('')}
              </select>
            </label>
          </div>
        </div>
      </article>`;
  }

  _parseDuration(value) {
    if (!value) return null;
    const m = String(value).trim().match(/^(\d{1,2}):(\d{2})$/);
    if (!m) return null;
    return (Number(m[1]) * 60 + Number(m[2])) * 60;
  }
  _fmtDuration(seconds) { const h = Math.floor(seconds/3600); const m = Math.round((seconds%3600)/60); return `${h}h${String(m).padStart(2,'0')}`; }
  _date(value) { return value ? new Date(value).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : ''; }
  _stat(label, value, sub) { return `<div class="card sport-card"><div class="card-body"><div style="font-size:12px;color:#64748b;text-transform:uppercase;letter-spacing:.04em;">${this._esc(label)}</div><div style="font-size:20px;font-weight:700;margin:6px 0;">${this._esc(String(value))}</div><div style="font-size:13px;color:#475569;">${sub || ''}</div></div></div>`; }
  _empty(title, message) { return `<div class="sport-empty"><span class="sport-empty-mark">?</span><strong>${title}</strong><p>${message}</p></div>`; }
  _esc(value) { const d = document.createElement('div'); d.textContent = value ?? ''; return d.innerHTML; }
  destroy() { this.element = null; }
}

export function createSportGoalsPage(router) { return new SportGoalsPage(router); }
