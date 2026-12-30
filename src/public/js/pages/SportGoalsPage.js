import { createSportGoal, deleteSportGoal, getSportSeason, listSportGoals, updateSportGoal, listRoadbooks, createRoadbook as createRoadbookApi, deleteRoadbook as deleteRoadbookApi, getRoadbook as getRoadbookApi, listCheckpoints as listCheckpointsApi, createCheckpoint as createCheckpointApi, updateRoadbook as updateRoadbookApi, listStrategies, updateStrategy, recalculateRoadbook } from '../services/sportApi.js?v=28';
import { openModal } from '../components/Modal.js';
import { openStrategyPanel } from './SportStrategyPanel.js?v=27';

const GOAL_TYPES = [
  { value: 'race', label: 'Course trail/ultra', unit: 'km' },
  { value: 'distance', label: 'Distance', unit: 'km' },
  { value: 'elevation', label: 'Dénivelé positif', unit: 'm' },
  { value: 'duration', label: 'Durée', unit: 'min' },
  { value: 'activities', label: "Nombre d'activités", unit: 'activités' },
];

const STATUSES = ['active', 'achieved', 'cancelled'];
const STATUS_LABELS = { active: 'Actif', achieved: 'Atteint', cancelled: 'Annulé', planned: 'Actif', done: 'Atteint', missed: 'Annulé', completed: 'Atteint' };

// Roadbook slope categories (mapping SlopeCategory)
const SLOPE_CATEGORIES = [
  { key: 'PLAT', label: 'Plat', range: '0%' },
  { key: 'MONT_0_3', label: 'Montée 0-3%', range: '0-3%' },
  { key: 'MONT_3_5', label: 'Montée 3-5%', range: '3-5%' },
  { key: 'MONT_5_9', label: 'Montée 5-9%', range: '5-9%' },
  { key: 'MONT_9_PLUS', label: 'Montée 9%+', range: '9%+' },
  { key: 'DESCENTE_0_3', label: 'Descente 0-3%', range: '0-3%' },
  { key: 'DESCENTE_3_5', label: 'Descente 3-5%', range: '3-5%' },
  { key: 'DESCENTE_5_PLUS', label: 'Descente 5%+', range: '5%+' },
];

export class SportGoalsPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.goals = [];
    this.roadbooks = [];
    this.season = null;
    this.year = new Date().getFullYear();
    this.showAll = false;
    this.error = null;
    this.message = null;
    this.saving = false;
    this.loading = false;
    this._loaded = false;
  }

  async initialize() {
    this.error = null;
    this.loading = true;
    try {
      // Load goals + season in parallel (roadbooks are embedded in goals).
      const [goals, season] = await Promise.all([
        listSportGoals(),
        getSportSeason(this.year),
      ]);
      this.goals = Array.isArray(goals) ? goals : [];
      this.season = season || null;
      this.roadbooks = this.goals.flatMap(g => Array.isArray(g.roadbooks) ? g.roadbooks : []);
      this._loaded = true;
      this.loading = false;
      if (this.element) this._renderContent();
      // Fallback: only fetch roadbooks separately if goals payload had none embedded.
      if (!this.roadbooks.length) {
        listRoadbooks().then((roadbooks) => {
          this.roadbooks = Array.isArray(roadbooks) ? roadbooks : [];
          if (this.element && this.roadbooks.length) this._renderContent();
        }).catch((e) => console.warn('Roadbooks load failed:', e));
      }
    } catch (error) {
      console.error('Erreur chargement objectifs/roadbooks:', error);
      this.error = error;
      this.goals = []; this.season = null; this.roadbooks = [];
      this.loading = false;
    }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content sport-page sport-goals';
    this._renderContent();
    return this.element;
  }

  _renderContent() {
    if (!this.element) return;
    if (this.loading && !this._loaded) {
      this.element.innerHTML = `
        <div class="page-header sport-dashboard-header">
          <div class="page-header-left">
            <span class="sport-kicker">FORGEAI SPORT · MES COURSES</span>
            <h1>Mes courses</h1>
          </div>
        </div>
        <div class="card sport-card"><div class="card-body"><p class="strategy-muted" style="margin:0">Chargement des courses…</p></div></div>`;
      return;
    }
    const season = this.season || {};
    const seasonGoals = Array.isArray(season.goals) ? season.goals : [];
    const allGoals = Array.isArray(this.goals) ? this.goals : [];
    const byId = new Map();
    for (const g of allGoals) byId.set(Number(g.id), { ...g, recent_28d: g.recent_28d || {} });
    for (const g of seasonGoals) byId.set(Number(g.id), { ...(byId.get(Number(g.id)) || {}), ...g, recent_28d: g.recent_28d || (byId.get(Number(g.id)) || {}).recent_28d || {} });
    const allMerged = Array.from(byId.values()).sort((a, b) => {
      const da = a.target_date || '9999-12-31';
      const db = b.target_date || '9999-12-31';
      if (da !== db) return String(da).localeCompare(String(db));
      return Number(a.id || 0) - Number(b.id || 0);
    });
    const goals = this.showAll ? allMerged : allMerged.filter(g => {
      const y = g.season_year != null ? Number(g.season_year) : (g.target_date ? Number(String(g.target_date).slice(0,4)) : null);
      return y === Number(this.year);
    });
    const realized = season.realized || {};
    const projected = season.projected || {};
    const recent28 = season.recent_28d || {};
    const risks = season.risks || [];

    const st = (g) => String(g.status || '').toLowerCase();
    const done = goals.filter(g => ['done', 'completed', 'achieved'].includes(st(g)));
    const active = goals.filter(g => ['active', 'in_progress', 'planned'].includes(st(g)));
    const cancelled = goals.filter(g => ['cancelled', 'missed'].includes(st(g)));
    const future = goals.filter(g => !['done', 'completed', 'achieved', 'active', 'in_progress', 'planned', 'cancelled', 'missed'].includes(st(g)));
    const section = (eyebrow, title, subtitle, items, emptyText) => `
      <div class="card sport-card" style="margin-bottom:16px;">
        <div class="card-header"><div><span class="sport-eyebrow">${eyebrow}</span><h2>${title}</h2>${subtitle ? `<p class="strategy-muted" style="margin:6px 0 0">${subtitle}</p>` : ''}</div></div>
        <div class="card-body">
          ${items.length
            ? `<div class="sport-dashboard-grid" style="grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;">${items.map(goal => this._courseCard(goal)).join('')}</div>`
            : `<p class="strategy-muted" style="margin:0">${this._esc(emptyText)}</p>`}
        </div>
      </div>`;

    this.element.innerHTML = `
      <div class="page-header sport-dashboard-header">
        <div class="page-header-left">
          <span class="sport-kicker">FORGEAI SPORT · MES COURSES</span>
          <h1>Mes courses</h1>
        </div>
        <div class="page-header-actions" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <button type="button" class="btn btn-primary" data-goal-new>Nouvel objectif</button>
          <label style="font-size:13px;">Saison <select data-season-year class="form-control" style="width:130px;display:inline-block;"><option value="all" ${this.showAll ? 'selected' : ''}>Toutes</option>${this._seasonList().map(y => `<option value="${y}" ${(!this.showAll && y === this.year) ? 'selected' : ''}>${y}</option>`).join('')}</select></label>
        </div>
      </div>
      ${this.error ? '<div class="card" role="alert"><div class="card-body">Impossible de charger les objectifs.</div></div>' : ''}
      ${this.message ? `<div class="card sport-card" style="margin-bottom:16px;" role="status"><div class="card-body" data-goal-message style="font-size:14px;">${this._esc(this.message)}</div></div>` : ''}

            <div class="sport-dashboard-grid" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-bottom:16px;">
        ${this._stat(`Volume réalisé ${this.year}`, `${realized.distance_km ?? 0} km`, `Projection année: ${projected.distance_km != null ? projected.distance_km + ' km' : 'n/d'}${projected.basis === 'recent_28d' ? ' (base : 28 derniers jours)' : ''}`)}
        ${this._stat('28 derniers jours', `${recent28.distance_km ?? 0} km`, `D+ ${recent28.dplus_m ?? 0} m · ${recent28.duration_hours ?? 0} h · ${recent28.activities_count ?? 0} activités · ${recent28.active_days ?? 0} jours actifs`)}
        ${this._stat(`D+ réalisé ${this.year}`, `${realized.dplus_m ?? 0} m`, `Projection année: ${projected.dplus_m != null ? projected.dplus_m + ' m' : 'n/d'}${projected.basis === 'recent_28d' ? ' (base : 28 derniers jours)' : ''}`)}
        ${this._stat('Temps / charge', `${realized.duration_hours ?? 0} h`, `${realized.activities_count ?? 0} activités · ${realized.active_days ?? 0} jours actifs`)}
      </div>

      <div class="card sport-card" style="margin-bottom:16px;">
        <div class="card-header"><div><span class="sport-eyebrow">VISION SAISON</span><h2>Progression annuelle & risques</h2></div></div>
        <div class="card-body">
          ${(() => {
            const pct = (value, target) => {
              const v = Number(value);
              const t = Number(target);
              if (!Number.isFinite(v) || !Number.isFinite(t) || t <= 0) return null;
              return Math.max(0, Math.min(100, Math.round((v / t) * 100)));
            };
            const bar = (label, value, target, unit, color) => {
              const p = pct(value, target);
              const safeValue = Number(value || 0);
              const safeTarget = (target != null && Number.isFinite(Number(target))) ? Number(target) : null;
              const status = p == null ? 'n/d' : `${p}%`;
              return `
                <div style="padding:12px;border:1px solid #e5e7eb;border-radius:12px;background:#fff;">
                  <div style="display:flex;justify-content:space-between;gap:12px;align-items:baseline;margin-bottom:8px;">
                    <div style="font-weight:600;color:#0f172a;">${this._esc(label)}</div>
                    <div style="font-size:12px;color:#64748b;">${this._esc(String(safeValue))}${unit} / ${safeTarget != null ? this._esc(String(safeTarget)) + unit : 'n/d'}</div>
                  </div>
                  <div style="height:10px;background:#e5e7eb;border-radius:999px;overflow:hidden;">
                    <div style="height:100%;width:${p ?? 0}%;background:${color};border-radius:999px;transition:width .2s ease;"></div>
                  </div>
                  <div style="margin-top:6px;font-size:12px;color:#475569;">${status}${projected.basis === 'recent_28d' ? ' · projection base 28 jours' : ''}</div>
                </div>`;
            };
            const riskColor = (level) => ({ high: '#dc2626', medium: '#d97706', low: '#2563eb', ok: '#16a34a' }[String(level || '').toLowerCase()] || '#64748b');
            const riskBg = (level) => ({ high: '#fef2f2', medium: '#fffbeb', low: '#eff6ff', ok: '#f0fdf4' }[String(level || '').toLowerCase()] || '#f8fafc');
            const riskLabel = (level) => ({ high: 'Élevé', medium: 'Modéré', low: 'Faible', ok: 'OK' }[String(level || '').toLowerCase()] || (level || 'Info'));
            const riskItems = Array.isArray(risks) ? risks : [];
            return `
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;margin-bottom:14px;">
                ${bar('Distance', realized.distance_km ?? 0, projected.distance_km, ' km', '#2563eb')}
                ${bar('Dénivelé +', realized.dplus_m ?? 0, projected.dplus_m, ' m', '#16a34a')}
                ${bar('Temps', realized.duration_hours ?? 0, projected.duration_hours, ' h', '#f59e0b')}
              </div>
              <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;">
                ${riskItems.length ? riskItems.map(r => `
                  <div style="display:flex;gap:10px;align-items:flex-start;padding:12px;border:1px solid ${riskColor(r.level)}22;border-left:4px solid ${riskColor(r.level)};border-radius:10px;background:${riskBg(r.level)};">
                    <span style="display:inline-flex;align-items:center;justify-content:center;min-width:54px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;color:${riskColor(r.level)};background:#fff;border:1px solid ${riskColor(r.level)}33;">${this._esc(riskLabel(r.level))}</span>
                    <div style="font-size:13px;color:#334155;line-height:1.4;">${this._esc(r.message || '')}</div>
                  </div>`).join('') : `
                  <div style="display:flex;gap:10px;align-items:flex-start;padding:12px;border:1px solid #16a34a22;border-left:4px solid #16a34a;border-radius:10px;background:#f0fdf4;">
                    <span style="display:inline-flex;align-items:center;justify-content:center;min-width:54px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;color:#16a34a;background:#fff;border:1px solid #16a34a33;">OK</span>
                    <div style="font-size:13px;color:#334155;line-height:1.4;">Aucun risque détecté.</div>
                  </div>`}
              </div>`;
          })()}
        </div>
      </div>      ${section('COURSE ACTIVE / PRIORITAIRE', 'Objectif prioritaire', '', active, 'Aucune course active.')}
      ${section('COURSES TERMINÉES', 'Historique et références', '', done, 'Aucune course terminée.')}
    `;
    this._bindEvents();
  }

  _courseCard(goal) {
    const g = goal || {};
    const rbs = Array.isArray(g.roadbooks) ? g.roadbooks : [];
    const rb = rbs[0] || null;
    const hasRoadbook = !!rb;
    const hasStrategy = !!(rb && ((rb.strategies_count || 0) > 0 || rb.selected_strategy_name));
    const status = String(g.status || 'planned').toLowerCase();
    const statusLabel = ({done:'Terminée', completed:'Terminée', achieved:'Atteinte', active:'Active', in_progress:'En cours', planned:'Planifiée', cancelled:'Annulée', missed:'Annulée'})[status] || g.status || 'Planifiée';
    const isDone = (status === 'achieved' || status === 'done' || status === 'completed');
    const isMissed = (status === 'missed' || status === 'cancelled');
    const isPast = (() => { if (!g.target_date) return false; const d = new Date(String(g.target_date).slice(0,10)+'T00:00:00'); const now=new Date(); now.setHours(0,0,0,0); return d < now; })();
    const priority = g.priority ? `Priorité ${this._esc(g.priority)}` : 'Priorité —';
    const date = g.target_date ? this._esc(String(g.target_date).slice(0,10)) : 'Date non définie';
    const dist = g.distance_km != null ? `${Number(g.distance_km).toLocaleString('fr-FR')} km` : 'Distance —';
    const dplus = g.elevation_gain_m != null ? `D+ ${Math.round(Number(g.elevation_gain_m)).toLocaleString('fr-FR')} m` : 'D+ —';
    const year = g.season_year || (g.target_date ? String(g.target_date).slice(0,4) : '—');
    const badge = (ok, label) => `<span style="display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;background:${ok?'#dcfce7':'#f1f5f9'};color:${ok?'#166534':'#475569'}">${ok?'✓':'○'} ${label}</span>`;
    const note = g.metadata_json?.actual_result?.finish_time ? `Résultat réel: ${this._esc(g.metadata_json.actual_result.finish_time)}` : '';
    return `
      <article class="card sport-card" style="min-height:180px;border-left:4px solid ${status==='active'||status==='in_progress' ? '#2563eb' : (status==='done'||status==='completed' ? '#16a34a' : '#94a3b8')};">
        <div class="card-header" style="align-items:flex-start;gap:10px;">
          <div>
            <span class="sport-eyebrow">${this._esc(String(year))} · ${this._esc(statusLabel)}</span>
            <h2 style="margin-bottom:4px">${this._esc(g.name || 'Course')}</h2>
            <div class="strategy-muted">${priority} · ${date}</div>
          </div>
        </div>
        <div class="card-body">
          <div style="font-size:14px;margin-bottom:8px;"><strong>${dist}</strong> · ${dplus}</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;">
            ${badge(hasRoadbook,'Roadbook')}
            ${badge(hasStrategy,'Stratégie')}
          </div>
          ${note ? `<div class="strategy-muted" style="margin-bottom:10px">${note}</div>` : ''}
          <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
            <button type="button" class="btn btn-primary btn-sm" data-course-open="${g.id}">Ouvrir la course</button>
            ${hasRoadbook && (isPast || isDone || isMissed) ? `<button type="button" class="btn btn-secondary btn-sm" data-course-analyse="${g.id}">Analyser</button>` : ''}
            <button type="button" class="btn btn-secondary btn-sm" data-goal-edit="${g.id}">Modifier</button>
            <button type="button" class="btn btn-secondary btn-sm" data-goal-delete="${g.id}" style="color:#b91c1c">Supprimer</button>
          </div>
          ${!hasRoadbook ? `<div class="strategy-muted" style="margin-top:8px;font-size:12px">Aucun roadbook lié. "Ouvrir la course" proposera d'en créer un.</div>` : ''}
        </div>
      </article>`;
  }

  _roadbookSummary() {
    const totalSegments = this.roadbooks.reduce((sum, rb) => sum + (rb.segments ? rb.segments.length : 0), 0);
    const totalCheckpoints = this.roadbooks.reduce((sum, rb) => sum + (rb.checkpoints ? rb.checkpoints.length : 0), 0);
    const totalStrategies = this.roadbooks.reduce((sum, rb) => sum + (rb.strategies ? rb.strategies.length : 0), 0);
    return `
      <div class="card sport-card" style="flex:0 0 200px;">
        <div class="card-header"><span class="sport-eyebroad">Roadbooks</span></div>
        <div class="card-body">
          <p>${this.roadbooks.length} roadbooks</p>
          <p>${totalCheckpoints} checkpoints</p>
          <p>${totalSegments} segments</p>
          <p>${totalStrategies} stratégies</p>
        </div>
      </div>
    `;
  }

  _roadbookStats() {
    if (!this.roadbooks || this.roadbooks.length === 0) return '';
    const totalSegments = this.roadbooks.reduce((sum, rb) => sum + (rb.segments ? rb.segments.length : 0), 0);
    const totalCheckpoints = this.roadbooks.reduce((sum, rb) => sum + (rb.checkpoints ? rb.checkpoints.length : 0), 0);
    return `${totalCheckpoints} Ck, ${totalSegments} Seg`;
  }

  _roadbookCards() {
    return this.roadbooks.map(rb => this._roadbookCard(rb)).join('');
  }

  _roadbookCard(rb) {
    const rp = rb || {};
    const segCount = rp.segments ? rp.segments.length : 0;
    const cpCount = rp.checkpoints ? rp.checkpoints.length : 0;
    const stCount = rp.strategies ? rp.strategies.length : 0;
    const nbHtml = rb.nom_course ? this._esc(rb.nom_course) : 'Roadbook';
    const targetHtml = rp.objectif_chrono ? this._esc(rp.objectif_chrono) : '';
    return `
      <article class="card sport-card" style="min-height:180px;">
        <div class="card-header"><div><span class="sport-eyebrow">Roadbook</span><h2>${rp.nom_course || nbHtml}</h2></div></div>
        <div class="card-body">
          <div style="font-size:13px;color:#64748b;margin-bottom:8px;">${targetHtml} · ${cpCount} checkpoints · ${segCount} segments · ${stCount} stratégies</div>
          <div style="font-size:12px;color:#888;margin-top:4px;">ID: ${rp.id || '—'}</div>
          <div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="btn btn-primary btn-sm" data-roadbook-strategy="${rp.id}">Stratégie</button>
            <button type="button" class="btn btn-secondary btn-sm" data-roadbook-edit="${rp.id}">Modifier</button>
            <button type="button" class="btn btn-danger btn-sm" data-roadbook-delete="${rp.id}">Supprimer</button>
          </div>
        </div>
      </article>
    `;
  }

  _bindEvents() {
    const yearInput = this.element.querySelector('[data-season-year]');
    if (yearInput) yearInput.addEventListener('change', async () => {
      const v = yearInput.value;
      this.showAll = (v === 'all');
      if (!this.showAll) this.year = Number(v) || this.year;
      await this.initialize(); this._renderContent();
    });

    this.element.querySelector('[data-goal-new]')?.addEventListener('click', () => this._openNewGoalModal());
    this.element.querySelector('[data-roadbook-new]')?.addEventListener('click', () => this._openNewRoadbookModal());

    // Goal edit/delete
    this.element.querySelectorAll('[data-goal-edit]').forEach(btn => {
      btn.addEventListener('click', () => this._openEditModal(Number(btn.getAttribute('data-goal-edit'))));
    });
    this.element.querySelectorAll('[data-goal-delete]').forEach(btn => {
      btn.addEventListener('click', () => this._openDeleteModal(Number(btn.getAttribute('data-goal-delete'))));
    });

    // Course fiche (objectif -> roadbook -> stratégie)
    this.element.querySelectorAll('[data-course-open]').forEach(btn => {
      btn.addEventListener('click', () => this._openCourse(Number(btn.getAttribute('data-course-open'))));
    });
    this.element.querySelectorAll('[data-course-analyse]').forEach(btn => {
      btn.addEventListener('click', () => this._openCourse(Number(btn.getAttribute('data-course-analyse')), 'analyse'));
    });

    // Legacy roadbook actions (kept for compatibility)
    this.element.querySelectorAll('[data-roadbook-edit]').forEach(btn => {
      btn.addEventListener('click', () => this._openEditRoadbookModal(Number(btn.getAttribute('data-roadbook-edit'))));
    });
    this.element.querySelectorAll('[data-roadbook-delete]').forEach(btn => {
      btn.addEventListener('click', () => this._openDeleteRoadbookModal(Number(btn.getAttribute('data-roadbook-delete'))));
    });
    this.element.querySelectorAll('[data-roadbook-strategy]').forEach(btn => {
      btn.addEventListener('click', () => this._openStrategyPanel(Number(btn.getAttribute('data-roadbook-strategy'))));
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

  // ---------- Roadbook Modals ----------

  _openNewRoadbookModal() {
    this.message = null;
    const modal = openModal({
      title: `Nouveau roadbook ${this.year}`,
      content: this._roadbookFormHtml(null),
      footer: `
        <button type="button" class="btn btn-secondary" data-modal-close>Annuler</button>
        <button type="submit" form="roadbook-modal-form" class="btn btn-primary" data-roadbook-submit>Créer le roadbook</button>`,
      size: 'md',
    });
    this._bindRoadbookModalForm(modal, null);
  }

  _openEditRoadbookModal(roadbookId = null) {
    this.message = null;
    const roadbooks = this.roadbooks.filter(r => r.id !== undefined);
    if (!roadbooks.length) {
      openModal({
        title: 'Modifier un roadbook',
        content: '<p style="margin:0">Aucun roadbook à modifier. Crée d’abord un roadbook avec “Nouveau roadbook”.</p>',
        footer: '<button type="button" class="btn btn-secondary" data-modal-close>Fermer</button>',
        size: 'sm',
      });
      return;
    }
    const initial = this._roadbookById(roadbookId) || roadbooks[0];
    const modal = openModal({
      title: 'Modifier un roadbook',
      content: `
        <label style="display:block;margin-bottom:12px;"><span>Roadbook</span>
          <select class="form-control" data-roadbook-select>
            ${roadbooks.map(r => `<option value="${r.id}" ${Number(r.id) === Number(initial.id) ? 'selected' : ''}>${this._esc(r.nom_course || 'Roadbook ' + r.id)}</option>`).join('')}
          </select>
        </label>
        <div data-roadbook-form-slot></div>`,
      footer: `
        <button type="button" class="btn btn-secondary" data-modal-close>Annuler</button>
        <button type="submit" form="roadbook-modal-form" class="btn btn-primary" data-roadbook-submit>Enregistrer</button>`,
      size: 'md',
    });
    const select = modal.element.querySelector('[data-roadbook-select]');
    const slot = modal.element.querySelector('[data-roadbook-form-slot]');
    const bind = (roadbook) => {
      slot.innerHTML = this._roadbookFormHtml(roadbook);
      this._bindRoadbookModalForm(modal, roadbook);
    };
    bind(initial);
    select.addEventListener('change', () => {
      const roadbook = this._roadbookById(select.value);
      if (roadbook) bind(roadbook);
    });
  }

  _openDeleteRoadbookModal(roadbookId = null) {
    this.message = null;
    const roadbooks = this.roadbooks.filter(r => r.id !== undefined);
    if (!roadbooks.length) {
      openModal({
        title: 'Supprimer un roadbook',
        content: '<p style="margin:0">Aucun roadbook à supprimer.</p>',
        footer: '<button type="button" class="btn btn-secondary" data-modal-close>Fermer</button>',
        size: 'sm',
      });
      return;
    }
    const initial = this._roadbookById(roadbookId) || roadbooks[0];
    const modal = openModal({
      title: 'Supprimer un roadbook',
      content: `
        <label style="display:block;margin-bottom:12px;"><span>Roadbook à supprimer</span>
          <select class="form-control" data-roadbook-select>
            ${roadbooks.map(r => `<option value="${r.id}" ${Number(r.id) === Number(initial.id) ? 'selected' : ''}>${this._esc(r.nom_course || 'Roadbook ' + r.id)}</option>`).join('')}
          </select>
        </label>
        <div class="card" style="margin:0 0 10px;"><div class="card-body" data-delete-summary style="font-size:13px;">${this._roadbookDeleteSummary(initial)}</div></div>
        <p style="font-size:13px;color:#b91c1c;margin:0;">Action définitive : le roadbook sera retiré. Les segments, checkpoints, stratégies et nutrition ne sont pas supprimés.</p>
        <span data-delete-message role="status" style="display:block;margin-top:8px;font-size:13px;color:#b91c1c;"></span>`,
      footer: `
        <button type="button" class="btn btn-secondary" data-modal-close>Annuler</button>
        <button type="button" class="btn btn-danger" data-roadbook-confirm-delete>Supprimer</button>`,
      size: 'sm',
    });
    const select = modal.element.querySelector('[data-roadbook-select]');
    const summary = modal.element.querySelector('[data-delete-summary]');
    const msgEl = modal.element.querySelector('[data-delete-message]');
    select.addEventListener('change', () => {
      const roadbook = this._roadbookById(select.value);
      if (roadbook) summary.innerHTML = this._roadbookDeleteSummary(roadbook);
    });
    modal.element.querySelector('[data-roadbook-confirm-delete]').addEventListener('click', async (event) => {
      const btn = event.currentTarget;
      const roadbook = this._roadbookById(select.value);
      if (!roadbook || this.saving) return;
      this.saving = true;
      btn.disabled = true;
      btn.textContent = 'Suppression…';
      try {
        await deleteRoadbookApi(roadbook.id);
      } catch (error) {
        msgEl.textContent = error.data?.detail || error.message || 'Erreur lors de la suppression.';
        btn.disabled = false;
        btn.textContent = 'Supprimer';
        this.saving = false;
        return;
      }
      this.saving = false;
      this.message = `Roadbook « ${roadbook.nom_course || '—'} » supprimé.`;
      modal.close();
      await this.initialize();
      this._renderContent();
    });
  }

  async _openCourse(goalId, initialTab = 'roadbook') {
    const goal = (Array.isArray(this.goals) ? this.goals : []).find(g => Number(g.id) === Number(goalId));
    if (!goal) return;
    const roadbooks = Array.isArray(goal.roadbooks) ? goal.roadbooks : [];
    const rb = roadbooks[0] || null;
    if (!rb) {
      const create = window.confirm(`Aucun roadbook lié à "${goal.name}".\n\nCréer un roadbook brouillon pour cette course ? (aucune donnée existante ne sera modifiée)`);
      if (!create) return;
      try {
        const payload = {
          name: goal.name || 'Roadbook',
          goal_id: goal.id,
          distance_totale_km: goal.distance_km ?? null,
          dplus_totaux_m: goal.elevation_gain_m ?? null,
          dminus_totaux_m: goal.elevation_loss_m ?? null,
          date_heure_depart: goal.target_date ? `${String(goal.target_date).slice(0,10)}T06:00:00` : null,
          objectif_chrono: null,
          strategie_principale: 'equilibre',
          strategie_secondaire: null,
        };
        const created = await createRoadbookApi(payload);
        await this.initialize();
        this._renderContent();
        if (created && created.id) {
          await this._openStrategyPanel(created.id, { initialTab });
        }
      } catch (e) {
        const detail = e?.data?.detail;
        const msg = Array.isArray(detail)
          ? detail.map(d => d?.msg || d?.message || JSON.stringify(d)).join(' ; ')
          : (typeof detail === 'string' ? detail : (detail?.msg || detail?.message || e?.message || 'Erreur lors de la création du roadbook.'));
        this.message = msg;
        this._renderContent();
      }
      return;
    }
    await this._openStrategyPanel(rb.id, { initialTab });
  }

  async _openStrategyPanel(roadbookId, options = {}) {
    const roadbook = this._roadbookById(roadbookId);
    if (!roadbook) return;
    const goal = (this.goals || []).find(g => Number(g.id) === Number(roadbook.goal_id)) || null;
    await openStrategyPanel({
      roadbook,
      goal,
      initialTab: options.initialTab || 'roadbook',
      goals: this.goals || [],
      season: this.season,
      onChanged: async () => { await this.initialize(); this._renderContent(); },
    });
  }

  _roadbookFormHtml(roadbook = null) {
    const r = roadbook || {};
    const meta = r.metadata_json || {};
    const segCount = r.segments ? r.segments.length : 0;
    const cpCount = r.checkpoints ? r.checkpoints.length : 0;
    const stCount = r.strategies ? r.strategies.length : 0;
    const targetHtml = r.objectif_chrono || '';
    const segHtml = segCount > 0 ? `<p>${segCount} segments${targetHtml ? ' · ' + targetHtml : ''}</p>` : '';
    const cpHtml = cpCount > 0 ? `<p>${cpCount} checkpoints</p>` : '';
    const stHtml = stCount > 0 ? `<p>${stCount} stratégies</p>` : '';
    const esc = (v) => this._esc(v ?? '');
    const sel = (actual, expected) => (actual === expected ? 'selected' : '');
    return `
      <form id="roadbook-modal-form" data-roadbook-modal-form>
        <div class="form-row">
          <label><span>Nom course</span><input class="form-control" name="nom_course" maxlength="200" placeholder="Course de montagne" required value="${esc(r.nom_course || '')}"></label>
          <label><span>Goal ID</span><input class="form-control" name="goal_id" type="number" min="1" value="${esc(r.goal_id || '')}"></label>
        </div>
        <div class="form-row">
          <label><span>Distance totale (km)</span><input class="form-control" name="distance_totale_km" type="number" min="0" step="0.1" placeholder="42.195" value="${esc(r.distance_totale_km != null ? r.distance_totale_km : '')}"></label>
          <label><span>D+ totaux (m)</span><input class="form-control" name="dplus_totaux_m" type="number" min="0" step="1" placeholder="1500" value="${esc(r.dplus_totaux_m != null ? String(r.dplus_totaux_m) : '')}"></label>
        </div>
        <div class="form-row">
          <label><span>D- totaux (m)</span><input class="form-control" name="dminus_totaux_m" type="number" min="0" step="1" placeholder="500" value="${esc(r.dminus_totaux_m != null ? String(r.dminus_totaux_m) : '')}"></label>
        </div>
        <div class="form-row">
          <label><span>Stratégie principale</span><input class="form-control" name="strategie_principale" placeholder="prudente" value="${esc(r.strategie_principale || '')}"></label>
          <label><span>Stratégie secondaire</span><input class="form-control" name="strategie_secondaire" placeholder="ambitieuse" value="${esc(r.strategie_secondaire || '')}"></label>
        </div>
        <div class="form-row">
          <label><span>Date heure départ</span><input class="form-control" name="date_heure_depart" type="datetime-local" value="${esc(r.date_heure_depart ? new Date(r.date_heure_depart).toISOString().slice(0, 16) : '')}"></label>
        </div>
        <div class="form-row">
          <label><span>Segments (${segCount})</span>${segHtml}</div>
          <div><label><span>Checkpoints (${cpCount})</span>${cpHtml}</label></div>
          <div><label><span>Stratégies (${stCount})</span>${stHtml}</label></div>
        </div>
        <input type="hidden" name="id" value="${esc(r.id || '')}">
        <div class="form-actions">
          <span data-roadbook-modal-message role="status" style="font-size:13px;color:#b91c1c;"></span>
        </div>
      </form>`;
  }

  _bindRoadbookModalForm(modal, roadbook = null) {
    const form = modal.element.querySelector('#roadbook-modal-form');
    if (!form) return;
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (this.saving) return;
      const payload = this._roadbookPayload(form, roadbook);
      if (!payload.nom_course) return;
      this.saving = true;
      const msgEl = form.querySelector('[data-roadbook-modal-message]');
      const submitBtn = modal.element.querySelector('[data-roadbook-submit]');
      if (msgEl) msgEl.textContent = '';
      if (submitBtn) { submitBtn.disabled = true; submitBtn.textContent = 'Enregistrement...'; }
      try {
        if (roadbook) {
          await updateRoadbookApi(roadbook.id, payload);
          this.message = `Roadbook mis à jour pour la saison ${payload.season_year || this.year}.`;
        } else {
          await createRoadbookApi(payload);
          this.message = `Roadbook créé pour la saison ${payload.season_year || this.year}.`;
        }
        modal.close();
      } catch (error) {
        if (msgEl) msgEl.textContent = error.data?.detail || error.message || "Erreur lors de l'enregistrement.";
        if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = roadbook ? 'Enregistrer' : 'Créer le roadbook'; }
        this.saving = false;
        return;
      }
      this.saving = false;
      await this.initialize();
      this._renderContent();
      if (savedGoal?.id && payload.start_lat != null && payload.start_lon != null) {
        try { await this._autoNightFromGoalLatLon(savedGoal.id, payload.start_lat, payload.start_lon); } catch (e) { console.warn('Auto night calc failed:', e); }
      }
    });
  }

  _roadbookPayload(form, roadbook = null) {
    const data = Object.fromEntries(new FormData(form).entries());
    return {
      nom_course: (data.nom_course || '').trim(),
      goal_id: data.goal_id ? Number(data.goal_id) : null,
      distance_totale_km: data.distance_totale_km ? Number(data.distance_totale_km) : null,
      dplus_totaux_m: data.dplus_totaux_m ? Number(data.dplus_totaux_m) : null,
      dminus_totaux_m: data.dminus_totaux_m ? Number(data.dminus_totaux_m) : null,
      date_heure_depart: data.date_heure_depart || null,
      objectif_chrono: data.objectif_chrono || null,
      strategie_principale: data.strategie_principale || null,
      strategie_secondaire: data.strategie_secondaire || null,
      season_year: Number(data.season_year) || this.year,
      metadata_json: { ...(roadbook ? (roadbook.metadata_json || {}) : {}), created_from: 'sport-goals-page' },
    };
  }

  _roadbookById(id) {
    return this.roadbooks.find(r => Number(r.id) === Number(id)) || null;
  }

  _roadbookDeleteSummary(roadbook) {
    const target = roadbook.objectif_chrono ? `${roadbook.objectif_chrono}` : '—';
    return `<strong>${this._esc(roadbook.nom_course || '—')}</strong><br>Checkpoints: ${roadbook.checkpoints ? roadbook.checkpoints.length : 0} · Segments: ${roadbook.segments ? roadbook.segments.length : 0} · Stratégies: ${roadbook.strategies ? roadbook.strategies.length : 0} · Cible: ${this._esc(target)}`;
  }


  _calcSunTimes(date, lat, lon) {
    const toRad = (d) => d * Math.PI / 180;
    const toDeg = (r) => r * 180 / Math.PI;
    const dayOfYear = Math.floor((Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()) - Date.UTC(date.getUTCFullYear(), 0, 0)) / 86400000);
    const gamma = 2 * Math.PI / 365 * (dayOfYear - 1 + ((date.getUTCHours() + date.getUTCMinutes()/60) / 24));
    const eqTime = 229.18 * (0.000075 + 0.001868*Math.cos(gamma) - 0.032077*Math.sin(gamma) - 0.014615*Math.cos(2*gamma) - 0.040849*Math.sin(2*gamma));
    const decl = 0.006918 - 0.399912*Math.cos(gamma) + 0.070257*Math.sin(gamma) - 0.006758*Math.cos(2*gamma) + 0.000907*Math.sin(2*gamma) - 0.002697*Math.cos(3*gamma) + 0.00148*Math.sin(3*gamma);
    const ha = Math.acos(Math.cos(toRad(90.833)) / (Math.cos(toRad(lat)) * Math.cos(decl)) - Math.tan(toRad(lat)) * Math.tan(decl));
    if (!Number.isFinite(ha)) return null;
    const haDeg = toDeg(ha);
    const sunriseMin = 720 - 4 * (lon + haDeg) - eqTime;
    const sunsetMin = 720 - 4 * (lon - haDeg) - eqTime;
    const mk = (mins) => { const d = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate(), 0, 0, 0)); d.setUTCMinutes(Math.round(mins)); return d; };
    return { sunrise: mk(sunriseMin), sunset: mk(sunsetMin) };
  }

  async _autoNightFromGoalLatLon(goalId, lat, lon) {
    const goal = (this.goals || []).find(g => Number(g.id) === Number(goalId));
    if (!goal) return;
    const roadbooks = Array.isArray(goal.roadbooks) ? goal.roadbooks : [];
    for (const rb of roadbooks) {
      if (!rb?.id || !rb.date_heure_depart) continue;
      const dep = new Date(rb.date_heure_depart);
      if (Number.isNaN(dep.getTime())) continue;
      const sun = this._calcSunTimes(dep, Number(lat), Number(lon));
      if (!sun) continue;
      const nightStartHour = sun.sunset.getUTCHours();
      const nightEndHour = sun.sunrise.getUTCHours();
      let strategies = [];
      try { strategies = await listStrategies(rb.id); } catch (_) { continue; }
      for (const strat of (strategies || [])) {
        if (!['equilibre','ambitieux'].includes(strat.scenario_type)) continue;
        try {
          await updateStrategy(rb.id, strat.id, {
            parameters_json: {
              ...(strat.parameters_json && typeof strat.parameters_json === 'object' ? strat.parameters_json : {}),
              night_start_hour: nightStartHour,
              night_end_hour: nightEndHour,
              night_window: [nightStartHour, nightEndHour],
              night_enabled: true,
            }
          });
        } catch (e) { console.warn('Auto night update failed', rb.id, strat.id, e); }
      }
    }
  }
  _goalFormHtml(goal = null) {
    const g = goal || {};
    const meta = g.metadata_json || {};
    const dateVal = g.target_date ? String(g.target_date).slice(0, 10) : '';
    const linkedRoadbook = (this.roadbooks || []).find(r => Number(r.goal_id) === Number(g.id)) || null;
    const depRaw = linkedRoadbook?.date_heure_depart || '';
    let depVal = '';
    if (depRaw) {
      // Wall-clock: keep stored hour as-is (no browser timezone conversion).
      const m = String(depRaw).match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
      if (m) {
        depVal = `${m[1]}T${m[2]}`;
      } else {
        const d = new Date(depRaw);
        if (!Number.isNaN(d.getTime())) {
          const pad = (n) => String(n).padStart(2,'0');
          depVal = `${d.getUTCFullYear()}-${pad(d.getUTCMonth()+1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
        }
      }
    } else if (dateVal) {
      // Fallback: keep existing target date visible/editable in the single datetime field.
      depVal = `${dateVal}T00:00`;
    }
    const esc = (v) => this._esc(v ?? '');
    const sel = (actual, expected) => (actual === expected ? 'selected' : '');
    const priority = g.priority || '';
    return `
      <form id="goal-modal-form" data-goal-modal-form">
        <input type="hidden" name="goal_type" value="${esc(g.goal_type || 'race')}">
        <div style="margin-bottom:14px">
          <div class="sport-eyebrow" style="margin-bottom:8px">Informations générales</div>
          <div class="form-row">
            <label><span>Saison</span><select class="form-control" name="season_year">${this._seasonList().map(y => `<option value="${y}" ${Number((goal && goal.season_year) || this.year) === y ? 'selected' : ''}>${y}</option>`).join('')}</select></label>
            <label><span>Priorité</span><select class="form-control" name="priority">
              <option value="A" ${sel(priority, 'A')}>A (objectif principal)</option>
              <option value="B" ${sel(priority, 'B')}>B</option>
              <option value="C" ${sel(priority, 'C')}>C</option>
              <option value="" ${priority ? '' : 'selected'}>Non définie</option>
            </select></label>
            <label><span>Statut</span><select class="form-control" name="status">${(() => { const cur = g.status || 'active'; const opts = [...STATUSES]; if (cur && !opts.includes(cur)) opts.push(cur); return opts.map(s => `<option value="${s}" ${sel(cur, s)}>${STATUS_LABELS[s] || s}</option>`).join(''); })()}</select></label>
          </div>
        </div>

        <div style="margin-bottom:14px">
          <div class="sport-eyebrow" style="margin-bottom:8px">Course</div>
          <div class="form-row">
            <label><span>Nom</span><input class="form-control" name="name" maxlength="200" required value="${esc(g.name || '')}"></label>
            <label><span>Date et heure de départ</span><input class="form-control" name="roadbook_departure" type="datetime-local" value="${esc(depVal)}"></label>
            <label><span>Type course</span><select class="form-control" name="race_type">
              <option value="ultra" ${sel(g.race_type || 'ultra', 'ultra')}>Ultra-trail</option>
              <option value="trail" ${sel(g.race_type, 'trail')}>Trail</option>
              <option value="road" ${sel(g.race_type, 'road')}>Route</option>
              <option value="other" ${sel(g.race_type, 'other')}>Autre</option>
            </select></label>
          </div>
          <div class="form-row">
            <label><span>Distance (km)</span><input class="form-control" name="distance_km" type="number" min="0" step="0.1" value="${g.distance_km ?? ''}"></label>
            <label><span>D+ (m)</span><input class="form-control" name="elevation_gain_m" type="number" min="0" step="10" value="${g.elevation_gain_m ?? ''}"></label>
            <label><span>D- (m)</span><input class="form-control" name="elevation_loss_m" type="number" min="0" step="10" value="${g.elevation_loss_m ?? ''}"></label>
          </div>
        </div>

        <div style="margin-bottom:4px">
          <div class="sport-eyebrow" style="margin-bottom:8px">Départ / Arrivée</div>
          <div class="form-row">
            <label><span>Latitude départ</span><input class="form-control" name="start_lat" type="number" step="0.0001" min="-90" max="90" value="${g.start_lat ?? ''}"></label>
            <label><span>Longitude départ</span><input class="form-control" name="start_lon" type="number" step="0.0001" min="-180" max="180" value="${g.start_lon ?? ''}"></label>
          </div>
          <label style="display:flex;align-items:center;gap:8px;margin:8px 0 10px;font-size:13px;">
            <input type="checkbox" name="different_arrival" data-goal-different-arrival ${((g.end_lat != null && g.end_lat !== '') || (g.end_lon != null && g.end_lon !== '')) ? 'checked' : ''} />
            <span>Arrivée différente du départ</span>
          </label>
          <div class="form-row" data-goal-arrival-row style="${((g.end_lat != null && g.end_lat !== '') || (g.end_lon != null && g.end_lon !== '')) ? '' : 'display:none;'}">
            <label><span>Latitude arrivée</span><input class="form-control" name="end_lat" type="number" step="0.0001" min="-90" max="90" value="${g.end_lat ?? ''}"></label>
            <label><span>Longitude arrivée</span><input class="form-control" name="end_lon" type="number" step="0.0001" min="-180" max="180" value="${g.end_lon ?? ''}"></label>
          </div>

        </div>

        <div class="form-actions">
          <span data-goal-modal-message role="status" style="font-size:13px;color:#b91c1c;"></span>
        </div>
      </form>`;
  }

  _bindModalForm(modal, goal) {
    const form = modal.element.querySelector('#goal-modal-form');
    if (!form) return;
    const diff = form.querySelector('[data-goal-different-arrival]');
    const arrivalRow = form.querySelector('[data-goal-arrival-row]');
    if (diff && arrivalRow) diff.addEventListener('change', () => {
      arrivalRow.style.display = diff.checked ? '' : 'none';
      if (!diff.checked) {
        const a = form.querySelector('[name="end_lat"]');
        const b = form.querySelector('[name="end_lon"]');
        if (a) a.value = '';
        if (b) b.value = '';
      }
    });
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
      let savedGoal = goal || null;
      try {
        if (goal) {
          savedGoal = await updateSportGoal(goal.id, payload);
          this.message = `Objectif mis à jour (saison ${payload.season_year}).`;
        } else {
          savedGoal = await createSportGoal(payload);
          this.message = `Objectif créé pour la saison ${payload.season_year}.`;
        }
        if (Number(payload.season_year) && Number(payload.season_year) !== this.year) {
          this.year = Number(payload.season_year);
        }
        // Sync departure time to linked roadbook (used by strategy ETA / night calc)
        const depInput = form.querySelector('[name="roadbook_departure"]');
        const depVal = depInput ? depInput.value : '';
        const goalId = Number((savedGoal || goal || {}).id);
        const linkedRoadbook = (this.roadbooks || []).find(r => Number(r.goal_id) === goalId);
        const depIso = depVal ? (depVal.length === 16 ? `${depVal}:00` : depVal) : null;
        if (linkedRoadbook) {
          try {
            // Send wall-clock time without browser timezone conversion.
            await updateRoadbookApi(linkedRoadbook.id, { date_heure_depart: depIso });
          } catch (e) {
            console.warn('Mise a jour heure depart roadbook echouee', e);
          }
        } else if (goalId && depIso) {
          try {
            await createRoadbookApi({
              goal_id: goalId,
              nom_course: (savedGoal || goal || {}).name || data.name || 'Roadbook',
              date_heure_depart: depIso,
              distance_totale_km: data.distance_km ?? null,
              dplus_totaux_m: data.elevation_gain_m ?? null,
              dminus_totaux_m: data.elevation_loss_m ?? null,
            });
          } catch (e) {
            console.warn('Creation roadbook pour heure depart echouee', e);
          }
        }
        modal.close();
      } catch (error) {
        if (msgEl) msgEl.textContent = error.data?.detail || error.message || "Erreur lors de l'enregistrement.";
        if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = goal ? 'Enregistrer' : 'Créer lÔÇÖobjectif'; }
        this.saving = false;
        return;
      }
      this.saving = false;
      await this.initialize();
      this._renderContent();
      // Auto-calc night hours + refresh roadbook/segments after goal save (lat/lon/departure/elevation)
      const goalId = (savedGoal || goal || {}).id;
      if (goalId) {
        try { await this._autoNightFromGoalLatLon(goalId, payload.start_lat ?? savedGoal?.start_lat, payload.start_lon ?? savedGoal?.start_lon); } catch (e) { console.warn('Auto night calc failed:', e); }
        const linkedRb = (this.roadbooks || []).find(r => Number(r.goal_id) === Number(goalId));
        if (linkedRb?.id) {
          try { await recalculateRoadbook(linkedRb.id, { persist: true }); this.message = (this.message || '') + ' Altitude/stratégie mises à jour.'; await this.initialize(); this._renderContent(); } catch (e) { console.warn('Recalc after goal save failed', e); }
        }
      }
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
      target_date: (data.roadbook_departure ? String(data.roadbook_departure).slice(0, 10) : (data.target_date || null)),
      priority: data.priority || null,
      race_type: data.race_type || null,
      distance_km: data.distance_km ? Number(data.distance_km) : null,
      elevation_gain_m: data.elevation_gain_m ? Number(data.elevation_gain_m) : null,
      elevation_loss_m: data.elevation_loss_m ? Number(data.elevation_loss_m) : null,
      target_duration_seconds: targetSeconds,
      objective_kind: data.objective_kind || null,
      season_year: Number(data.season_year) || this.year,
      status: data.status || 'active',
      start_lat: data.start_lat !== '' && data.start_lat != null ? Number(data.start_lat) : null,
      start_lon: data.start_lon !== '' && data.start_lon != null ? Number(data.start_lon) : null,
      end_lat: (data.different_arrival && data.end_lat !== '' && data.end_lat != null) ? Number(data.end_lat) : null,
      end_lon: (data.different_arrival && data.end_lon !== '' && data.end_lon != null) ? Number(data.end_lon) : null,
      metadata_json: { ...(goal ? (goal.metadata_json || {}) : {}) },
    };
  }

  _deleteSummary(goal) {
    const target = [goal.distance_km ? `${goal.distance_km} km` : null, goal.elevation_gain_m ? `D+ ${goal.elevation_gain_m} m` : null].filter(Boolean).join(' ┬À ')
      || (goal.target_value != null ? `${goal.target_value} ${goal.unit || ''}` : 'ÔÇö');
    return `<strong>${this._esc(goal.name)}</strong><br>Date : ${goal.target_date ? this._esc(this._date(goal.target_date)) : 'ÔÇö'} ┬À Cible : ${this._esc(target)} ┬À Statut : ${this._esc(goal.status || 'ÔÇö')}`;
  }

  _seasonList() {
    // Saisons proposées : année courante +2, saison de la page, et toutes les
    // saisons portées par des objectifs existants (GET /goals renvoie tout).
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
    const badge = goal.priority ? `Priorité ${goal.priority}` : 'Priorité n/d';
    const target = [goal.distance_km ? `${goal.distance_km} km` : null, goal.elevation_gain_m ? `D+ ${goal.elevation_gain_m} m` : null].filter(Boolean).join(' ┬À ') || (goal.target_value != null ? `${goal.target_value} ${goal.unit || ''}` : 'ÔÇö');
    const time = goal.target_duration_seconds ? this._fmtDuration(goal.target_duration_seconds) : null;
    const progress = goal.progress_status || 'on_track';
    const progressLabel = {on_track:'En trajectoire', at_risk:'À risque', late:'En retard', approaching:'Approche objectif'}[progress] || progress;
    return `
      <article class="card sport-card">
        <div class="card-header"><div><span class="sport-eyebrow">${this._esc(badge)} ┬À ${this._esc(goal.race_type || goal.goal_type || 'objectif')}</span><h2>${this._esc(goal.name)}</h2></div></div>
        <div class="card-body">
          <div class="sport-goal-row"><span>Date / échéance</span><strong>${goal.target_date ? this._date(goal.target_date) : 'ÔÇö'} ${goal.days_remaining != null ? `(${goal.days_remaining} j)` : ''}</strong></div>
          <div class="sport-goal-row"><span>Cible</span><strong>${this._esc(target)}${time ? ` ┬À ${time}` : ''}</strong></div>
          <div class="sport-goal-row"><span>Réalisé 28 jours</span><strong>${recent.distance_km ?? 0} km ┬À D+ ${recent.dplus_m ?? 0} m ┬À ${recent.duration_hours ?? 0} h</strong></div>
          <div class="sport-goal-row"><span>Statut progression</span><strong>${this._esc(progressLabel)}</strong></div>
          ${(goal.reasons || []).length ? `<div style="margin-top:8px;font-size:13px;color:#475569;">${goal.reasons.map(r => `<div>┬À ${this._esc(r)}</div>`).join('')}</div>` : ''}
          ${this._goalRoadbooksHtml(goal)}
          <div style="margin-top:10px;">
            <label style="font-size:13px;">Statut
              <select class="form-control" data-goal-status="${goal.id}">
                ${(() => { const cur = goal.status || 'active'; const opts = [...STATUSES]; if (cur && !opts.includes(cur)) opts.push(cur); return opts.map(s => `<option value="${s}" ${cur===s?'selected':''}>${STATUS_LABELS[s] || s}</option>`).join(''); })()}
              </select>
            </label>
          </div>
          <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-secondary" data-goal-edit="${goal.id}">Modifier</button>
            <button type="button" class="btn btn-danger" data-goal-delete="${goal.id}">Supprimer</button>
          </div>
        </div>
      </article>`;
  }

  _goalRoadbooksHtml(goal) {
    const roadbooks = Array.isArray(goal.roadbooks) ? goal.roadbooks : [];
    if (!roadbooks.length) {
      return `<div style="margin-top:10px;padding:10px;border:1px dashed #cbd5e1;border-radius:8px;font-size:13px;color:#64748b;">
        <strong>Roadbook / stratégie</strong><div style="margin-top:4px;">Aucun roadbook lié à cet objectif.</div>
      </div>`;
    }
    const meta = goal.metadata_json || {};
    const actual = meta.actual_result || null;
    const actualLine = actual ? `<div style="margin-top:6px;font-size:12px;color:#334155;"><strong>Résultat réel :</strong> ${this._esc([actual.distance_km != null ? `${actual.distance_km} km` : null, actual.dplus_m != null ? `D+ ${actual.dplus_m} m` : null, actual.finish_time ? `temps ${actual.finish_time}` : null].filter(Boolean).join(' · ') || 'renseigné')}${actual.source ? ` <span style="color:#64748b;">(${this._esc(actual.source)})</span>` : ''}</div>` : '';
    return `<div style="margin-top:10px;padding:10px;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;">
      <div style="font-size:12px;color:#64748b;text-transform:uppercase;letter-spacing:.04em;">Roadbook & stratégie liés</div>
      ${actualLine}
      ${roadbooks.map(rb => {
        const when = rb.date_heure_depart ? this._date(rb.date_heure_depart) : '';
        const src = rb.reference_source ? ` · source: ${this._esc(rb.reference_source)}` : '';
        const strat = rb.selected_strategy_name ? ` · stratégie: ${this._esc(rb.selected_strategy_name)}` : (rb.strategies_count ? ` · ${rb.strategies_count} scénario(s)` : '');
        return `<div style="margin-top:8px;padding-top:8px;border-top:1px solid #e2e8f0;">
          <div style="font-size:13px;"><strong>${this._esc(rb.nom_course || ('Roadbook #' + rb.id))}</strong></div>
          <div style="font-size:12px;color:#475569;">${[when, rb.distance_totale_km != null ? `${rb.distance_totale_km} km` : null, rb.dplus_totaux_m != null ? `D+ ${rb.dplus_totaux_m} m` : null].filter(Boolean).join(' · ')}${strat}${src}</div>
          <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="btn btn-primary btn-sm" data-roadbook-strategy="${rb.id}">Ouvrir stratégie</button>
          </div>
        </div>`;
      }).join('')}
    </div>`;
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
