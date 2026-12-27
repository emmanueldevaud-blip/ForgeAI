import { createSportGoal, deleteSportGoal, getSportSeason, listSportGoals, updateSportGoal } from '../services/sportApi.js?v=28';
import { openModal } from '../components/Modal.js';

const GOAL_TYPES = [
  { value: 'race', label: 'Course trail/ultra', unit: 'km' },
  { value: 'distance', label: 'Distance', unit: 'km' },
  { value: 'elevation', label: 'Dénivelé positif', unit: 'm' },
  { value: 'duration', label: 'Durée', unit: 'min' },
  { value: 'activities', label: "Nombre d'activités", unit: 'activités' },
];

const STATUSES = ['active', 'planned', 'done', 'achieved', 'missed', 'cancelled'];
const STATUS_LABELS = { active: 'Actif', planned: 'Planifié', done: 'Terminé', achieved: 'Atteint', missed: 'Manqué', cancelled: 'Annulé' };

export class SportGoalsPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.goals = [];
    this.season = null;
    this.year = new Date().getFullYear() + 1;
    this.error = null;
    this.message = null;
    this.saving = false;
  }

  async initialize() {
    this.error = null;
    try {
      const [goals, season] = await Promise.all([
        listSportGoals(),
        getSportSeason(this.year),
      ]);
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
    const recent28 = season.recent_28d || {};
    const risks = season.risks || [];

    this.element.innerHTML = `
      <div class="page-header sport-dashboard-header">
        <div class="page-header-left">
          <span class="sport-kicker">FORGEAI SPORT · SAISON ${this.year}</span>
          <h1>Objectifs ${this.year}</h1>
        </div>
        <div class="page-header-actions" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <button type="button" class="btn btn-primary" data-goal-new>Nouveau objectif</button>
          <label style="font-size:13px;">Saison <select data-season-year class="form-control" style="width:110px;display:inline-block;">${this._seasonList().map(y => `<option value="${y}" ${y === this.year ? 'selected' : ''}>${y}</option>`).join('')}</select></label>
        </div>
      </div>
      ${this.error ? '<div class="card" role="alert"><div class="card-body">Impossible de charger les objectifs.</div></div>' : ''}
      ${this.message ? `<div class="card sport-card" style="margin-bottom:16px;" role="status"><div class="card-body" data-goal-message style="font-size:14px;">${this._esc(this.message)}</div></div>` : ''}

      <div class="sport-dashboard-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:16px;">
        ${this._stat(`Volume réalisé ${this.year}`, `${realized.distance_km ?? 0} km`, `Projection année: ${projected.distance_km != null ? projected.distance_km + ' km' : 'n/d'}${projected.basis === 'recent_28d' ? ' (base : 28 derniers jours)' : ''}`)}
        ${this._stat('28 derniers jours', `${recent28.distance_km ?? 0} km`, `D+ ${recent28.dplus_m ?? 0} m · ${recent28.duration_hours ?? 0} h · ${recent28.activities_count ?? 0} activités · ${recent28.active_days ?? 0} jours actifs`)}
        ${this._stat(`D+ réalisé ${this.year}`, `${realized.dplus_m ?? 0} m`, `Projection année: ${projected.dplus_m != null ? projected.dplus_m + ' m' : 'n/d'}${projected.basis === 'recent_28d' ? ' (base : 28 derniers jours)' : ''}`)}
        ${this._stat('Temps / charge', `${realized.duration_hours ?? 0} h`, `${realized.activities_count ?? 0} activités · ${realized.active_days ?? 0} jours actifs`)}
        ${this._stat('Risques', (risks[0]?.level || 'ok').toUpperCase(), risks.slice(0,2).map(r => this._esc(r.message)).join(' · ') || 'Aucun risque détecté')}
      </div>

      <div class="card sport-card" style="margin-bottom:16px;">
        <div class="card-header"><div><span class="sport-eyebrow">GESTION DES OBJECTIFS</span><h2>Créer, modifier ou supprimer un objectif</h2></div></div>
        <div class="card-body">
          <p style="margin:0;font-size:14px;color:#475569;">Crée un objectif avec le bouton <strong>Nouveau objectif</strong> en haut de la page, puis gère chaque objectif avec les boutons <strong>Modifier</strong> et <strong>Supprimer</strong> sur sa carte. Les changements peuvent réévaluer le plan d'entraînement actif.</p>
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
          : `<div class="card sport-card"><div class="card-body">${this._empty('Aucun objectif', `Crée tes courses A/B/C pour la saison ${this.year} avec le bouton « Nouveau objectif ».`)}</div></div>`}
      </div>
    `;
    this._bindEvents();
  }

  _bindEvents() {
    const yearInput = this.element.querySelector('[data-season-year]');
    if (yearInput) yearInput.addEventListener('change', async () => { this.year = Number(yearInput.value) || this.year; await this.initialize(); this._renderContent(); });

    this.element.querySelector('[data-goal-new]')?.addEventListener('click', () => this._openNewGoalModal());

    // Goal edit/delete
    this.element.querySelectorAll('[data-goal-edit]').forEach(btn => {
      btn.addEventListener('click', () => this._openEditModal(Number(btn.getAttribute('data-goal-edit'))));
    });
    this.element.querySelectorAll('[data-goal-delete]').forEach(btn => {
      btn.addEventListener('click', () => this._openDeleteModal(Number(btn.getAttribute('data-goal-delete'))));
    });

    this.element.querySelectorAll('[data-goal-strategy]').forEach(btn => {
      btn.addEventListener('click', () => this._openStrategyModal(Number(btn.getAttribute('data-goal-strategy'))));
    });

    // Goal status
    this.element.querySelectorAll('[data-goal-status]').forEach(select => {
      select.addEventListener('change', async () => {
        const id = Number(select.getAttribute('data-goal-status'));
        try {
          await updateSportGoal(id, { status: select.value });
          this.message = 'Objectif mis à jour. Le plan a été réévalué si nécessaire.';
          await this.initialize(); this._renderContent();
        } catch (e) { this.message = e.data?.detail || e.message; this._renderContent(); }
      });
    });
  }

  // ---------- Modals Goal ----------

  _openNewGoalModal() {
    this.message = null;
    const modal = openModal({
      title: `Nouvel objectif ${this.year}`,
      content: this._goalFormHtml(null),
      footer: `
        <button type="button" class="btn btn-secondary" data-modal-close>Annuler</button>
        <button type="submit" form="goal-modal-form" class="btn btn-primary" data-goal-submit>Créer l’objectif</button>`,
      size: 'md',
    });
    this._bindModalForm(modal, null);
  }

  _openEditModal(goalId = null) {
    this.message = null;
    const goals = this._editableGoals();
    if (!goals.length) {
      openModal({
        title: 'Modifier un objectif',
        content: '<p style="margin:0">Aucun objectif à modifier. Crée d’abord un objectif avec “Nouveau objectif”.</p>',
        footer: '<button type="button" class="btn btn-secondary" data-modal-close>Fermer</button>',
        size: 'sm',
      });
      return;
    }
    const initial = this._goalById(goalId) || goals[0];
    const modal = openModal({
      title: 'Modifier un objectif',
      content: `
        <label style="display:block;margin-bottom:12px;"><span>Objectif</span>
          <select class="form-control" data-goal-select>
            ${goals.map(g => `<option value="${g.id}" ${Number(g.id) === Number(initial.id) ? 'selected' : ''}>${this._esc(g.name)}${g.target_date ? ` · ${this._date(g.target_date)}` : ''}</option>`).join('')}
          </select>
        </label>
        <div data-goal-form-slot></div>`,
      footer: `
        <button type="button" class="btn btn-secondary" data-modal-close>Annuler</button>
        <button type="submit" form="goal-modal-form" class="btn btn-primary" data-goal-submit>Enregistrer</button>`,
      size: 'md',
    });
    const select = modal.element.querySelector('[data-goal-select]');
    const slot = modal.element.querySelector('[data-goal-form-slot]');
    const bind = (goal) => {
      slot.innerHTML = this._goalFormHtml(goal);
      this._bindModalForm(modal, goal);
    };
    bind(initial);
    select.addEventListener('change', () => {
      const goal = this._goalById(select.value);
      if (goal) bind(goal);
    });
  }

  _openDeleteModal(goalId = null) {
    this.message = null;
    const goals = this._editableGoals();
    if (!goals.length) {
      openModal({
        title: 'Supprimer un objectif',
        content: '<p style="margin:0">Aucun objectif à supprimer.</p>',
        footer: '<button type="button" class="btn btn-secondary" data-modal-close>Fermer</button>',
        size: 'sm',
      });
      return;
    }
    const initial = this._goalById(goalId) || goals[0];
    const modal = openModal({
      title: 'Supprimer un objectif',
      content: `
        <label style="display:block;margin-bottom:12px;"><span>Objectif à supprimer</span>
          <select class="form-control" data-goal-select>
            ${goals.map(g => `<option value="${g.id}" ${Number(g.id) === Number(initial.id) ? 'selected' : ''}>${this._esc(g.name)}${g.target_date ? ` · ${this._date(g.target_date)}` : ''}</option>`).join('')}
          </select>
        </label>
        <div class="card" style="margin:0 0 10px;"><div class="card-body" data-delete-summary style="font-size:13px;">${this._deleteSummary(initial)}</div></div>
        <p style="font-size:13px;color:#b91c1c;margin:0;">Action définitive : l’objectif sera retiré de la saison. Les séances du plan ne sont pas supprimées.</p>
        <span data-delete-message role="status" style="display:block;margin-top:8px;font-size:13px;color:#b91c1c;"></span>`,
      footer: `
        <button type="button" class="btn btn-secondary" data-modal-close>Annuler</button>
        <button type="button" class="btn btn-danger" data-goal-confirm-delete>Supprimer</button>`,
      size: 'sm',
    });
    const select = modal.element.querySelector('[data-goal-select]');
    const summary = modal.element.querySelector('[data-delete-summary]');
    const msgEl = modal.element.querySelector('[data-delete-message]');
    select.addEventListener('change', () => {
      const goal = this._goalById(select.value);
      if (goal) summary.innerHTML = this._deleteSummary(goal);
    });
    modal.element.querySelector('[data-goal-confirm-delete]').addEventListener('click', async (event) => {
      const btn = event.currentTarget;
      const goal = this._goalById(select.value);
      if (!goal || this.saving) return;
      this.saving = true;
      btn.disabled = true;
      btn.textContent = 'Suppression…';
      try {
        await deleteSportGoal(goal.id);
      } catch (error) {
        msgEl.textContent = error.data?.detail || error.message || 'Erreur lors de la suppression.';
        btn.disabled = false;
        btn.textContent = 'Supprimer';
        this.saving = false;
        return;
      }
      this.saving = false;
      this.message = `Objectif « ${goal.name} » supprimé. Le plan reste en place et sera réévalué à la prochaine adaptation.`;
      modal.close();
      await this.initialize();
      this._renderContent();
    });
  }

  _goalFormHtml(goal = null) {
    const g = goal || {};
    const meta = g.metadata_json || {};
    const dateVal = g.target_date ? String(g.target_date).slice(0, 10) : '';
    const esc = (v) => this._esc(v ?? '');
    const sel = (actual, expected) => (actual === expected ? 'selected' : '');
    const priority = g.priority || '';
    return `
      <form id="goal-modal-form" data-goal-modal-form>
        <div class="form-row">
          <label><span>Nom</span><input class="form-control" name="name" maxlength="200" placeholder="UTPMA 2027" required value="${esc(g.name || '')}"></label>
          <label><span>Type</span><select class="form-control" name="goal_type">${GOAL_TYPES.map(type => `<option value="${type.value}" ${sel(g.goal_type || 'race', type.value)}>${type.label}</option>`).join('')}</select></label>
          <label><span>Priorit├®</span><select class="form-control" name="priority">
            <option value="A" ${sel(priority, 'A')}>A (objectif principal)</option>
            <option value="B" ${sel(priority, 'B')}>B</option>
            <option value="C" ${sel(priority, 'C')}>C</option>
            <option value="" ${priority ? '' : 'selected'}>Non d├®finie</option>
          </select></label>
        </div>
        <div class="form-row">
          <label><span>Saison</span><select class="form-control" name="season_year">${this._seasonList().map(y => `<option value="${y}" ${Number((goal && goal.season_year) || this.year) === y ? 'selected' : ''}>${y}</option>`).join('')}</select></label>
          <label><span>Date cible / course</span><input class="form-control" name="target_date" type="date" value="${esc(dateVal)}"></label>
          <label><span>Type course</span><select class="form-control" name="race_type">
            <option value="ultra" ${sel(g.race_type || 'ultra', 'ultra')}>Ultra-trail</option>
            <option value="trail" ${sel(g.race_type, 'trail')}>Trail</option>
            <option value="road" ${sel(g.race_type, 'road')}>Route</option>
            <option value="other" ${sel(g.race_type, 'other')}>Autre</option>
          </select></label>
          <label><span>Objectif</span><select class="form-control" name="objective_kind">
            <option value="performance" ${sel(g.objective_kind || 'performance', 'performance')}>Performance</option>
            <option value="preparation" ${sel(g.objective_kind, 'preparation')}>Pr├®paration</option>
            <option value="finish" ${sel(g.objective_kind, 'finish')}>Finir / gestion</option>
          </select></label>
        </div>
        <div class="form-row">
          <label><span>Distance (km)</span><input class="form-control" name="distance_km" type="number" min="0" step="0.1" placeholder="105" value="${g.distance_km ?? ''}"></label>
          <label><span>D+ (m)</span><input class="form-control" name="elevation_gain_m" type="number" min="0" step="10" placeholder="5000" value="${g.elevation_gain_m ?? ''}"></label>
          <label><span>D- (m)</span><input class="form-control" name="elevation_loss_m" type="number" min="0" step="10" placeholder="5000" value="${g.elevation_loss_m ?? ''}"></label>
        </div>
        <div class="form-row">
          <label><span>Temps cible (hh:mm, optionnel)</span><input class="form-control" name="target_time" type="text" placeholder="18:30" value="${g.target_duration_seconds ? esc(this._timeInput(g.target_duration_seconds)) : ''}"></label>
          <label><span>Strat├®gie course / notes</span><input class="form-control" name="race_strategy" maxlength="300" placeholder="D├®part prudent, marche active en mont├®es, ravitos r├®guliers" value="${esc(meta.race_strategy || '')}"></label>
          <label><span>Statut</span><select class="form-control" name="status">${STATUSES.map(s => `<option value="${s}" ${sel(g.status || 'active', s)}>${STATUS_LABELS[s]}</option>`).join('')}</select></label>
        </div>
        <div class="form-actions">
          <span data-goal-modal-message role="status" style="font-size:13px;color:#b91c1c;"></span>
        </div>
      </form>`;
  }

  _openStrategyModal(goalId) {
    this.message = null;
    const goal = this._goalById(goalId);
    if (!goal) {
      this.message = 'Impossible de retrouver cet objectif. Recharge la page et réessaie.';
      this._renderContent();
      return;
    }
    const strategy = String((goal.metadata_json || {}).race_strategy || '');
    const modal = openModal({
      title: `Stratégie · ${goal.name}`,
      content: `
        <form id="goal-strategy-form">
          <p style="margin:0 0 12px;color:#475569;font-size:14px;">Consulte et mets à jour la stratégie associée à cet objectif.</p>
          <label for="goal-strategy-text">Stratégie de course / notes</label>
          <textarea id="goal-strategy-text" class="form-control" name="race_strategy" rows="6" maxlength="2000" placeholder="Départ prudent, gestion des montées, ravitaillement…">${this._esc(strategy)}</textarea>
          <p style="margin:6px 0 0;color:#64748b;font-size:12px;">Laisser le champ vide efface la stratégie enregistrée.</p>
          <div data-strategy-message role="alert" style="min-height:1.25em;margin-top:8px;font-size:13px;color:#b91c1c;"></div>
        </form>`,
      footer: `
        <button type="button" class="btn btn-secondary" data-modal-close>Fermer</button>
        <button type="submit" form="goal-strategy-form" class="btn btn-primary" data-strategy-submit>Enregistrer</button>`,
      size: 'md',
    });
    const form = modal.element.querySelector('#goal-strategy-form');
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (this.saving) return;
      const message = form.querySelector('[data-strategy-message]');
      const submit = modal.element.querySelector('[data-strategy-submit]');
      const raceStrategy = String(new FormData(form).get('race_strategy') || '').trim();
      const metadata = { ...(goal.metadata_json || {}), race_strategy: raceStrategy };
      this.saving = true;
      message.textContent = '';
      submit.disabled = true;
      submit.textContent = 'Enregistrement…';
      try {
        await updateSportGoal(goal.id, { metadata_json: metadata });
        this.message = raceStrategy ? 'Stratégie enregistrée.' : 'Stratégie effacée.';
        modal.close();
        await this.initialize();
        this._renderContent();
      } catch (error) {
        message.textContent = error.data?.detail || error.message || 'Erreur lors de l’enregistrement de la stratégie.';
        submit.disabled = false;
        submit.textContent = 'Enregistrer';
      } finally {
        this.saving = false;
      }
    });
  }

  _bindModalForm(modal, goal) {
    const form = modal.element.querySelector('#goal-modal-form');
    if (!form) return;
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (this.saving) return;
      const payload = this._goalPayload(form, goal);
      if (!payload.name) return;
      this.saving = true;
      const msgEl = form.querySelector('[data-goal-modal-message]');
      const submitBtn = modal.element.querySelector('[data-goal-submit]');
      if (msgEl) msgEl.textContent = '';
      if (submitBtn) { submitBtn.disabled = true; submitBtn.textContent = 'EnregistrementÔÇª'; }
      try {
        if (goal) {
          await updateSportGoal(goal.id, payload);
          this.message = `Objectif mis ├á jour (saison ${payload.season_year}). Le plan a ├®t├® r├®├®valu├® si n├®cessaire.`;
        } else {
          await createSportGoal(payload);
          this.message = `Objectif cr├®├® pour la saison ${payload.season_year}. Si un plan actif existe, il sera r├®├®valu├®.`;
        }
        // suit la saison de l'objectif : cr├®er/├®diter pour une autre saison
        // bascule la page sur cette saison pour afficher l'objectif
        if (Number(payload.season_year) && Number(payload.season_year) !== this.year) {
          this.year = Number(payload.season_year);
        }
        modal.close();
      } catch (error) {
        if (msgEl) msgEl.textContent = error.data?.detail || error.message || 'Erreur lors de lÔÇÖenregistrement.';
        if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = goal ? 'Enregistrer' : 'Cr├®er lÔÇÖobjectif'; }
        this.saving = false;
        return;
      }
      this.saving = false;
      await this.initialize();
      this._renderContent();
    });
  }

  _goalPayload(form, goal = null) {
    const data = Object.fromEntries(new FormData(form).entries());
    const targetSeconds = this._parseDuration(data.target_time);
    return {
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
      season_year: Number(data.season_year) || this.year,
      status: data.status || 'active',
      metadata_json: { ...(goal ? (goal.metadata_json || {}) : {}), race_strategy: (data.race_strategy || '').trim() },
    };
  }

  _deleteSummary(goal) {
    const target = [goal.distance_km ? `${goal.distance_km} km` : null, goal.elevation_gain_m ? `D+ ${goal.elevation_gain_m} m` : null].filter(Boolean).join(' ┬À ')
      || (goal.target_value != null ? `${goal.target_value} ${goal.unit || ''}` : 'ÔÇö');
    return `<strong>${this._esc(goal.name)}</strong><br>Date : ${goal.target_date ? this._esc(this._date(goal.target_date)) : 'ÔÇö'} ┬À Cible : ${this._esc(target)} ┬À Statut : ${this._esc(goal.status || 'ÔÇö')}`;
  }

  _seasonList() {
    // Saisons propos├®es : ann├®e courante +2, saison de la page, et toutes les
    // saisons port├®es par des objectifs existants (GET /goals renvoie tout).
    const nowYear = new Date().getFullYear();
    const set = new Set([nowYear, nowYear + 1, nowYear + 2, this.year]);
    for (const g of (Array.isArray(this.goals) ? this.goals : [])) {
      const sy = Number(g.season_year);
      if (sy) set.add(sy);
      const ty = g.target_date ? Number(String(g.target_date).slice(0, 4)) : 0;
      if (ty) set.add(ty);
    }
    if (this.season && this.season.season_year) set.add(Number(this.season.season_year));
    return [...set].filter(y => y >= 2020 && y <= 2100).sort((a, b) => a - b);
  }

  _editableGoals() {
    if (Array.isArray(this.goals) && this.goals.length) return this.goals;
    return (this.season && Array.isArray(this.season.goals)) ? this.season.goals : [];
  }

  _goalById(id) {
    return this._editableGoals().find(g => Number(g.id) === Number(id)) || null;
  }

  _goalCard(goal) {
    const recent = goal.recent_28d || {};
    const badge = goal.priority ? `Priorit├® ${goal.priority}` : 'Priorit├® n/d';
    const target = [goal.distance_km ? `${goal.distance_km} km` : null, goal.elevation_gain_m ? `D+ ${goal.elevation_gain_m} m` : null].filter(Boolean).join(' ┬À ') || (goal.target_value != null ? `${goal.target_value} ${goal.unit || ''}` : 'ÔÇö');
    const time = goal.target_duration_seconds ? this._fmtDuration(goal.target_duration_seconds) : null;
    const progress = goal.progress_status || 'on_track';
    const progressLabel = {on_track:'En trajectoire', at_risk:'├Ç risque', late:'En retard', approaching:'Approche objectif'}[progress] || progress;
    return `
      <article class="card sport-card">
        <div class="card-header"><div><span class="sport-eyebrow">${this._esc(badge)} ┬À ${this._esc(goal.race_type || goal.goal_type || 'objectif')}</span><h2>${this._esc(goal.name)}</h2></div></div>
        <div class="card-body">
          <div class="sport-goal-row"><span>Date / ├®ch├®ance</span><strong>${goal.target_date ? this._date(goal.target_date) : 'ÔÇö'} ${goal.days_remaining != null ? `(${goal.days_remaining} j)` : ''}</strong></div>
          <div class="sport-goal-row"><span>Cible</span><strong>${this._esc(target)}${time ? ` ┬À ${time}` : ''}</strong></div>
          <div class="sport-goal-row"><span>Type d'objectif</span><strong>${this._esc(goal.objective_kind || 'ÔÇö')}</strong></div>
          <div class="sport-goal-row"><span>R├®alis├® 28 jours</span><strong>${recent.distance_km ?? 0} km ┬À D+ ${recent.dplus_m ?? 0} m ┬À ${recent.duration_hours ?? 0} h</strong></div>
          <div class="sport-goal-row"><span>Statut progression</span><strong>${this._esc(progressLabel)}</strong></div>
          <div class="sport-goal-row"><span>Strat├®gie / notes</span><strong>${this._esc((goal.metadata_json || {}).race_strategy || 'ÔÇö')}</strong></div>
          ${(goal.reasons || []).length ? `<div style="margin-top:8px;font-size:13px;color:#475569;">${goal.reasons.map(r => `<div>┬À ${this._esc(r)}</div>`).join('')}</div>` : ''}
          <div style="margin-top:10px;">
            <label style="font-size:13px;">Statut
              <select class="form-control" data-goal-status="${goal.id}">
                ${STATUSES.map(s => `<option value="${s}" ${goal.status===s?'selected':''}>${STATUS_LABELS[s]}</option>`).join('')}
              </select>
            </label>
          </div>
          <div style="margin-top:10px;display:flex;gap:8px;">
            <button type="button" class="btn btn-secondary" data-goal-strategy="${goal.id}">Stratégie</button>
            <button type="button" class="btn btn-secondary" data-goal-edit="${goal.id}">Modifier</button>
            <button type="button" class="btn btn-danger" data-goal-delete="${goal.id}">Supprimer</button>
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
  _timeInput(seconds) { const h = Math.floor(seconds/3600); const m = Math.round((seconds%3600)/60); return `${h}:${String(m).padStart(2,'0')}`; }
  _date(value) { return value ? new Date(value).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : ''; }
  _stat(label, value, sub) { return `<div class="card sport-card"><div class="card-body"><div style="font-size:12px;color:#64748b;text-transform:uppercase;letter-spacing:.04em;">${this._esc(label)}</div><div style="font-size:20px;font-weight:700;margin:6px 0;">${this._esc(String(value))}</div><div style="font-size:13px;color:#475569;">${sub || ''}</div></div></div>`; }
  _empty(title, message) { return `<div class="sport-empty"><span class="sport-empty-mark">?</span><strong>${title}</strong><p>${message}</p></div>`; }
  _esc(value) { const d = document.createElement('div'); d.textContent = value ?? ''; return d.innerHTML; }
  destroy() { this.element = null; }
}

export function createSportGoalsPage(router) { return new SportGoalsPage(router); }
