import {
  listCheckpoints,
  createCheckpoint,
  updateCheckpoint,
  deleteCheckpoint,
  listSegments,
  updateSegment,
  listNutritionSegments,
  createNutritionSegment,
  updateNutritionSegment,
  recalculateRoadbook,
  compareRoadbookStrategies,
  listStrategies,
  selectStrategy,
  updateStrategy,
  updateAthletePaceDefaults,
  updateRoadbook,
  listNutritionProducts,
  createNutritionProduct,
  updateNutritionProduct,
  deleteNutritionProduct,
  listSportActivities,
  analyzeRoadbookActivity,
} from '../services/sportApi.js?v=2';
import { sendAIMessage, getAIConversation, listAIConversations } from '../services/aiApi.js';

function esc(value) {
  return String(value ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function num(v, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '-';
  const n = Number(v);
  return n.toFixed(digits).replace(/\.0+$/, '').replace(/(\.\d*?)0+$/, '$1');
}
function km(v) { return v == null ? '-' : `${num(v, 2)} km`; }
function m(v) { return v == null ? '-' : `${Math.round(Number(v))} m`; }
function minToHhmm(v) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '-';
  const total = Math.max(0, Math.round(Number(v)));
  const h = Math.floor(total / 60); const mm = total % 60;
  return `${String(h).padStart(2,'0')}:${String(mm).padStart(2,'0')}`;
}

function hhmmToMin(v) {
  if (v === null || v === undefined) return null;
  const s = String(v).trim();
  if (!s) return null;
  const m = s.match(/^(\d{1,3}):([0-5]\d)$/);
  return m ? Number(m[1]) * 60 + Number(m[2]) : null;
}
function barrierClockToMinFromStart(clockValue, departureIso, dayOffset = 0) {
  // clockValue = "HH:MM" wall-clock barrier time; convert to minutes from start.
  const m = String(clockValue || '').trim().match(/^(\d{1,2}):([0-5]\d)$/);
  if (!m) return hhmmToMin(clockValue);
  const barrierMinOfDay = Number(m[1]) * 60 + Number(m[2]);
  const dep = String(departureIso || '');
  const dm = dep.match(/[T ](\d{2}):(\d{2})/);
  if (!dm) return barrierMinOfDay + (Number(dayOffset) || 0) * 24 * 60;
  const depMinOfDay = Number(dm[1]) * 60 + Number(dm[2]);
  let diff = barrierMinOfDay - depMinOfDay;
  if (diff < 0) diff += 24 * 60; // crosses midnight
  diff += (Number(dayOffset) || 0) * 24 * 60;
  return diff;
}
function barrierMinFromStartToClock(minFromStart, departureIso) {
  const n = Number(minFromStart);
  if (!Number.isFinite(n)) return '';
  const dep = String(departureIso || '');
  const dm = dep.match(/[T ](\d{2}):(\d{2})/);
  if (!dm) {
    const total = Math.max(0, Math.round(n));
    const h = Math.floor(total / 60); const mm = total % 60;
    return `${String(h).padStart(2,'0')}:${String(mm).padStart(2,'0')}`;
  }
  const depMinOfDay = Number(dm[1]) * 60 + Number(dm[2]);
  const total = ((depMinOfDay + Math.round(n)) % (24 * 60) + (24 * 60)) % (24 * 60);
  const h = Math.floor(total / 60); const mm = total % 60;
  return `${String(h).padStart(2,'0')}:${String(mm).padStart(2,'0')}`;
}
function barrierDayOffset(minFromStart, departureIso) {
  const n = Number(minFromStart);
  if (!Number.isFinite(n)) return 0;
  const dep = String(departureIso || '');
  const dm = dep.match(/[T ](\d{2}):(\d{2})/);
  if (!dm) return 0;
  const depMinOfDay = Number(dm[1]) * 60 + Number(dm[2]);
  const abs = depMinOfDay + Math.round(n);
  // day offset beyond the first calendar-day crossing already handled by clock wrap
  // offset 0 = same/next calendar day as computed by diff; +1 = +24h more etc.
  // base diff without extra offset:
  const clockMin = ((abs % (24*60)) + (24*60)) % (24*60);
  let base = clockMin - depMinOfDay;
  if (base < 0) base += 24*60;
  const extra = Math.round(n) - base;
  return Math.max(0, Math.round(extra / (24*60)));
}
function barrierInputValue(v, departureIso) {
  if (v === null || v === undefined || v === '') return '';
  return barrierMinFromStartToClock(v, departureIso);
}
function fmtEtaClock(v) {
  if (!v) return null;
  const s = String(v);
  const m = s.match(/[T ](\d{2}:\d{2})/);
  if (m) return m[1];
  return null;
}
function fmtDateTime(v) {
  if (!v) return '-';
  const s = String(v);
  // Wall-clock display: show stored value as-is (no timezone conversion).
  const m = s.match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/);
  if (m) return `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}`;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleString('fr-FR', { timeZone: 'UTC', year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit' });
}
function fmtDate(v) {
  if (!v) return '-';
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return String(v);
  return d.toLocaleDateString('fr-FR');
}
function paceMinSec(v) {
  if (v == null || !Number.isFinite(Number(v))) return '-';
  const totalSec = Math.round(Number(v) * 60);
  const sign = totalSec < 0 ? '-' : '';
  const abs = Math.abs(totalSec);
  const m = Math.floor(abs / 60);
  const s = abs % 60;
  return `${sign}${m}:${String(s).padStart(2,'0')}`;
}
function parsePaceMinSec(str) {
  if (str == null) return NaN;
  const s = String(str).trim().replace(',', '.');
  if (!s) return NaN;
  if (s.includes(':')) {
    const parts = s.split(':');
    if (parts.length !== 2) return NaN;
    const m = Number(parts[0]);
    const sec = Number(parts[1]);
    if (!Number.isFinite(m) || !Number.isFinite(sec)) return NaN;
    return m + (sec / 60);
  }
  // accept decimal minutes as fallback
  const n = Number(s);
  return Number.isFinite(n) ? n : NaN;
}
function fmtPaceInput(v) {
  if (v == null || v === '' || !Number.isFinite(Number(v))) return '';
  return paceMinSec(Number(v));
}
function pace(v) { return v == null ? '-' : `${paceMinSec(v)} min/km`; }
function fmtPaceDelta(v) {
  if (v == null || !Number.isFinite(Number(v))) return '-';
  const totalSec = Math.round(Number(v) * 60);
  const sign = totalSec > 0 ? '+' : (totalSec < 0 ? '-' : '+');
  const abs = Math.abs(totalSec);
  const m = Math.floor(abs / 60);
  const s = abs % 60;
  return `${sign}${m}:${String(s).padStart(2,'0')} min/km`;
}
function pct(v) { return v == null ? '-' : `${num(v, 2)} %`; }
function valOrNull(v) { if (v === '' || v === null || v === undefined) return null; const n = Number(v); return Number.isFinite(n) ? n : null; }
function strOrNull(v) { const s = String(v ?? '').trim(); return s === '' ? null : s; }

function svgLineChart({ title, points, yLabel, color = '#2563eb', valueFmt = (v) => String(v), height = 180 }) {
  const w = 520; const h = height; const pad = { l: 42, r: 12, t: 18, b: 28 };
  const xs = points.map(p => p.x); const ys = points.map(p => p.y);
  const minX = Math.min(...xs, 0); const maxX = Math.max(...xs, 1);
  const minY = Math.min(...ys, 0); const maxY = Math.max(...ys, 1);
  const spanX = (maxX - minX) || 1; const spanY = (maxY - minY) || 1;
  const sx = (x) => pad.l + ((x - minX) / spanX) * (w - pad.l - pad.r);
  const sy = (y) => h - pad.b - ((y - minY) / spanY) * (h - pad.t - pad.b);
  const path = points.map((p,i)=>`${i===0?'M':'L'} ${sx(p.x).toFixed(1)} ${sy(p.y).toFixed(1)}`).join(' ');
  const yTicks = 4;
  const ticks = Array.from({length:yTicks+1}, (_,i)=> minY + (spanY*i/yTicks));
  return `
    <div class="strategy-chart">
      <div class="strategy-chart-title">${esc(title)}</div>
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="${esc(title)}">
        <line x1="${pad.l}" y1="${h-pad.b}" x2="${w-pad.r}" y2="${h-pad.b}" stroke="#cbd5e1" />
        <line x1="${pad.l}" y1="${pad.t}" x2="${pad.l}" y2="${h-pad.b}" stroke="#cbd5e1" />
        ${ticks.map(t => {
          const y = sy(t); return `<g><line x1="${pad.l}" y1="${y.toFixed(1)}" x2="${w-pad.r}" y2="${y.toFixed(1)}" stroke="#e2e8f0" /><text x="${pad.l-6}" y="${(y+4).toFixed(1)}" text-anchor="end" font-size="10" fill="#64748b">${esc(valueFmt(t))}</text></g>`;
        }).join('')}
        <path d="${path}" fill="none" stroke="${color}" stroke-width="2.2" />
        ${points.map(p=>`<circle cx="${sx(p.x).toFixed(1)}" cy="${sy(p.y).toFixed(1)}" r="2.8" fill="${color}"><title>${esc(p.label||'')}: ${esc(valueFmt(p.y))}</title></circle>`).join('')}
        <text x="${(w/2).toFixed(0)}" y="${h-4}" text-anchor="middle" font-size="10" fill="#64748b">Segments</text>
        <text x="12" y="${(h/2).toFixed(0)}" transform="rotate(-90 12 ${(h/2).toFixed(0)})" text-anchor="middle" font-size="10" fill="#64748b">${esc(yLabel)}</text>
      </svg>
    </div>`;
}
function svgBarChart({ title, items, valueFmt = (v)=>String(v), color='#0f766e' }) {
  const w = 520; const h = 180; const pad = {l:42,r:12,t:18,b:34};
  const max = Math.max(...items.map(i=>i.value), 1);
  const bw = (w - pad.l - pad.r) / Math.max(items.length,1) * 0.65;
  const gap = (w - pad.l - pad.r) / Math.max(items.length,1);
  return `<div class="strategy-chart"><div class="strategy-chart-title">${esc(title)}</div>
  <svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="${esc(title)}">
    <line x1="${pad.l}" y1="${h-pad.b}" x2="${w-pad.r}" y2="${h-pad.b}" stroke="#cbd5e1" />
    ${items.map((it,i)=>{ const x = pad.l + i*gap + (gap-bw)/2; const bh = ((it.value||0)/max)*(h-pad.t-pad.b); const y = h-pad.b-bh; return `<g><rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1,bh).toFixed(1)}" fill="${it.color||color}" rx="3"><title>${esc(it.label)}: ${esc(valueFmt(it.value))}</title></rect><text x="${(x+bw/2).toFixed(1)}" y="${h-10}" text-anchor="middle" font-size="10" fill="#475569">${esc(it.label)}</text><text x="${(x+bw/2).toFixed(1)}" y="${Math.max(12,y-4).toFixed(1)}" text-anchor="middle" font-size="10" fill="#334155">${esc(valueFmt(it.value))}</text></g>`; }).join('')}
  </svg></div>`;
}
function scenarioLabel(name) { return ({prudent:'Prudent',equilibre:'Équilibre',ambitieux:'Ambitieux'})[name] || name || 'Scénario'; }
function scenarioColor(name) { return ({prudent:'#0f766e',equilibre:'#2563eb',ambitieux:'#dc2626'})[name] || '#475569'; }

export async function openStrategyPanel({ roadbook, goal = null, goals = [], season = null, onChanged = null, initialTab = 'roadbook' }) {
  const state = {
    roadbook: { ...roadbook },
    checkpoints: [], segments: [], nutrition: [], strategies: [], nutritionProducts: [],
    comparison: null, loading: true, error: null, busy: false,
    selectedScenario: null, segmentMsg: null, nutritionMsg: null,
    activeTab: (['strategie','nutrition','nutrition_analyse','params','analyse'].includes(initialTab)) ? initialTab : 'roadbook',
    productSelectionDirty: false,
    analysis: { loading: false, error: null, activities: [], selectedActivityId: null, applied: '', segmentLoading: false, segmentError: null, segmentAnalysis: null, segmentActivityId: null },
    coach: { messages: [], loading: false, sending: false, error: null, conversationId: null, draft: '', autoKey: null, autoLoading: false, open: false },
    nutActualMsg: null,
    nutActualDetail: {},
  };

  const modal = document.createElement('div');
  modal.className = 'modal show strategy-modal';
  modal.innerHTML = `
    <div class="modal-overlay" data-close="1"></div>
    <div class="modal-content strategy-modal-content" role="dialog" aria-modal="true" aria-labelledby="strategy-panel-title" tabindex="-1" style="max-width:1380px;width:min(98vw,1380px);max-height:92vh;overflow:auto">
      <div class="modal-header">
        <div>
          <div class="sport-eyebrow">Fiche course</div>
          <h2 class="modal-title" id="strategy-panel-title" style="margin-bottom:4px">${esc(roadbook.nom_course || 'Course')}</h2>
          
        </div>
        <button type="button" class="modal-close" data-close="1" aria-label="Fermer">&times;</button>
      </div>
      <div class="modal-body" id="strategy-panel-root"><p class="strategy-muted">Chargement…</p></div>
    </div>`;
  const previousFocus = document.activeElement;
  let modalClosed = false;
  const closeModal = () => {
    if (modalClosed) return;
    modalClosed = true;
    if (state._recalcTimer) clearTimeout(state._recalcTimer);
    modal.remove();
    if (previousFocus?.isConnected && typeof previousFocus.focus === 'function') previousFocus.focus();
  };
  document.body.appendChild(modal);
  modal.querySelectorAll('[data-close]').forEach(el => el.addEventListener('click', closeModal));
  modal.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      if (state.coach?.open) { state.coach.open = false; render(); return; }
      closeModal();
      return;
    }
    if (e.key !== 'Tab') return;
    const focusable = Array.from(modal.querySelectorAll('button:not([disabled]):not([tabindex="-1"]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'))
      .filter(el => !el.closest('[hidden], [aria-hidden="true"]'));
    if (!focusable.length) { e.preventDefault(); modal.querySelector('[role="dialog"]')?.focus(); return; }
    const first = focusable[0]; const last = focusable[focusable.length - 1];
    if (e.shiftKey && (document.activeElement === first || !modal.contains(document.activeElement))) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && (document.activeElement === last || !modal.contains(document.activeElement))) { e.preventDefault(); first.focus(); }
  });
  const root = modal.querySelector('#strategy-panel-root');
  modal.querySelector('[role="dialog"]')?.focus();

  async function load(compare = false, silent = false) {
    if (!silent) { state.loading = true; state.error = null; render(); }
    else { state.error = null; }
    try {
      const [cps, segs, strs, nutrs, cmp, products] = await Promise.all([
        listCheckpoints(roadbook.id),
        listSegments(roadbook.id).catch(() => []),
        listStrategies(roadbook.id).catch(() => []),
        listNutritionSegments(roadbook.id).catch(() => []),
        (compare || !state.comparison) ? compareRoadbookStrategies(roadbook.id).catch(() => null) : Promise.resolve(state.comparison),
        (state.nutritionProducts && state.nutritionProducts.length) ? Promise.resolve(state.nutritionProducts) : listNutritionProducts().catch(() => state.nutritionProducts || []),
      ]);
      state.checkpoints = Array.isArray(cps) ? cps : (cps?.items || []);
      state.segments = Array.isArray(segs) ? segs : (segs?.items || []);
      state.strategies = Array.isArray(strs) ? strs : (strs?.items || []);
      state.nutrition = Array.isArray(nutrs) ? nutrs : (nutrs?.items || []);
      state.nutritionProducts = Array.isArray(products) ? products : (products?.items || []);
      state.comparison = cmp || state.comparison;
      const selected = (state.strategies || []).find(s => s.is_selected);
      state.selectedScenario = selected?.scenario_type || state.selectedScenario || state.comparison?.selected_scenario || 'equilibre';
      state.loading = false;
      render();
    } catch (e) {
      state.loading = false;
      state.error = e?.data?.detail || e?.message || 'Erreur de chargement stratégie';
      render();
    }
  }

  function getSelectedResult() {
    const cmp = state.comparison;
    if (!cmp?.comparison?.scenarios) return null;
    return cmp.comparison.scenarios.find(s => s.scenario === state.selectedScenario)
      || cmp.comparison.scenarios.find(s => s.scenario === cmp.selected_scenario)
      || cmp.comparison.scenarios[0] || null;
  }

  function coherenceBlock() {
    const issues = state.comparison?.coherence || [];
    if (!issues.length) return '';
    const color = (lvl) => lvl === 'error' ? '#dc2626' : (lvl === 'warning' ? '#b45309' : '#475569');
    return `<div class="card" style="margin-bottom:12px"><div class="card-body"><div class="sport-eyebrow">Controles coherence</div>
      <ul style="margin:8px 0 0;padding-left:18px;line-height:1.7">${issues.map(i => `<li style="color:${color(i.level)}"><strong>${esc(i.level || 'info')}</strong> - ${esc(i.message || i.code || '')}</li>`).join('')}</ul>
    </div></div>`;
  }
  function _activityPaceMinPerKm(a) {
    if (!a) return null;
    if (a.avg_pace_sec_km && Number(a.avg_pace_sec_km) > 0) return Number(a.avg_pace_sec_km) / 60;
    const distKm = Number(a.distance_m || 0) / 1000;
    const durMin = Number(a.duration_seconds || 0) / 60;
    if (distKm > 0 && durMin > 0) return durMin / distKm;
    return null;
  }
  function _fmtDur(sec) {
    const s = Math.max(0, Math.round(Number(sec) || 0));
    const h = Math.floor(s / 3600); const m = Math.floor((s % 3600) / 60);
    return `${h}h${String(m).padStart(2,'0')}`;
  }
  function _pickClosestActivity(activities, goalDateStr) {
    if (!activities.length) return null;
    const target = goalDateStr ? new Date(String(goalDateStr).slice(0,10) + 'T12:00:00Z').getTime() : null;
    const scored = activities.map(a => {
      const t = a.started_at ? new Date(a.started_at).getTime() : NaN;
      const distDays = (target != null && Number.isFinite(t)) ? Math.abs(t - target) / 86400000 : 9999;
      const type = String(a.sport_type || '').toLowerCase();
      const isRun = /run|trail|hike|walk|course|randonn/.test(type) ? 0 : 1;
      return { a, distDays, isRun };
    }).sort((x,y) => x.isRun - y.isRun || x.distDays - y.distDays || (new Date(y.a.started_at||0) - new Date(x.a.started_at||0)));
    return scored[0]?.a || activities[0];
  }

  async function loadCoachHistory(force = false) {
    if (state.coach.loading) return;
    if (!force && state.coach._loaded) return;
    state.coach.loading = true;
    state.coach.error = null;
    render();
    try {
      const raw = await listAIConversations({ module: 'coach' });
      const convs = Array.isArray(raw) ? raw : (Array.isArray(raw?.conversations) ? raw.conversations : (Array.isArray(raw?.items) ? raw.items : []));
      const coachConv = convs.find(c => c.module === 'coach') || convs[0] || null;
      if (coachConv) {
        state.coach.conversationId = coachConv.id;
        const full = await getAIConversation(coachConv.id);
        const rawMsgs = Array.isArray(full?.messages) ? full.messages : (Array.isArray(full) ? full : []);
        const msgs = rawMsgs.slice(-20).map(m => ({ role: m.role, content: m.content, model: m.model }));
        state.coach.messages = msgs;
      } else {
        state.coach.messages = [];
        state.coach.conversationId = null;
      }
      state.coach._loaded = true;
    } catch (e) {
      state.coach.error = e?.data?.detail || e?.message || "Impossible de charger l'historique coach";
      state.coach._loaded = true; // prevent infinite auto-retry loop (e.g. 429)
    } finally {
      state.coach.loading = false;
      render();
    }
  }

  async function sendCoachMessage(text, { auto = false } = {}) {
    const message = String(text || '').trim();
    if (!message || state.coach.sending || state.coach.autoLoading) return;
    if (auto) state.coach.autoLoading = true; else state.coach.sending = true;
    state.coach.error = null;
    if (!auto) state.coach.draft = '';
    if (!auto) state.coach.messages = [...(state.coach.messages || []), { role: 'user', content: message }];
    render();
    try {
      const payload = {
        message,
        module: 'coach',
        conversation_id: state.coach.conversationId || undefined,
        agent: 'Coach sportif',
        focus_goal_id: goal?.id || state.roadbook?.sport_goal_id || undefined,
        focus_roadbook_id: state.roadbook?.id || undefined,
        focus_activity_id: state.analysis?.segmentAnalysis?.real_activity?.activity_id || state.analysis?.selectedActivityId || undefined,
      };
      const res = await sendAIMessage(payload);
      if (res?.conversation_id) state.coach.conversationId = res.conversation_id;
      const answer = res?.response || '';
      const next = [...(state.coach.messages || [])];
      if (auto) next.push({ role: 'user', content: message, _auto: true });
      next.push({ role: 'assistant', content: answer, _auto: auto });
      state.coach.messages = next.slice(-30);
      state.coach._loaded = true;
    } catch (e) {
      state.coach.error = e?.data?.detail || e?.message || "Erreur coach IA";
    } finally {
      state.coach.sending = false;
      state.coach.autoLoading = false;
      render();
    }
  }

  async function maybeAutoCoachSummary() {
    const tab = (['strategie','nutrition','nutrition_analyse','params','analyse'].includes(state.activeTab)) ? state.activeTab : 'roadbook';
    if (!['analyse', 'strategie', 'params'].includes(tab)) return;
    const goalId = goal?.id || state.roadbook?.sport_goal_id || null;
    const roadbookId = state.roadbook?.id || null;
    const activityId = state.analysis?.segmentAnalysis?.real_activity?.activity_id || state.analysis?.selectedActivityId || null;
    if (!roadbookId) return;
    const key = `${goalId || 0}:${roadbookId}:${activityId || 0}`;
    if (state.coach.autoKey === key || state.coach.loading || state.coach.sending || state.coach.autoLoading) return;
    if ((state.coach.messages || []).some(m => m._auto && m._autoKey === key)) { state.coach.autoKey = key; return; }
    state.coach.autoKey = key;
    const before = (state.coach.messages || []).length;
    const prompt = activityId
      ? "Fais-moi un resume coach proactif de cette course (objectif, strategie prevue, resultat reel, principaux ecarts allure/ravitos/pentes) puis donne 3 actions prioritaires concretes."
      : "Fais-moi un resume coach proactif de cet objectif/course (etat de la strategie, points de vigilance, 3 actions prioritaires avant la course).";
    await sendCoachMessage(prompt, { auto: true });
    const msgs = state.coach.messages || [];
    for (let i = before; i < msgs.length; i++) { if (msgs[i]._auto) msgs[i]._autoKey = key; }
  }
  async function loadAnalysisIfNeeded() {
    if (state.analysis.loading || state.analysis.activities.length) return;
    state.analysis.loading = true;
    state.analysis.error = null;
    try {
      const res = await listSportActivities({ page: 1, page_size: 100 });
      const items = Array.isArray(res) ? res : (res?.items || []);
      state.analysis.activities = items;
      const goalDate = state.goal?.target_date || (state.roadbook?.date_heure_depart || '').slice(0,10);
      const picked = _pickClosestActivity(items, goalDate);
      state.analysis.selectedActivityId = picked ? Number(picked.id) : null;
    } catch (e) {
      state.analysis.error = e?.data?.detail || e?.message || 'Erreur chargement activités';
    } finally {
      state.analysis.loading = false;
      render();
    }
  }

  async function loadSegmentAnalysisIfNeeded() {
    const actId = state.analysis.selectedActivityId ? Number(state.analysis.selectedActivityId) : null;
    if (!actId) { state.analysis.segmentAnalysis = null; state.analysis.segmentActivityId = null; return; }
    if (state.analysis.segmentLoading) return;
    if (state.analysis.segmentActivityId === actId && state.analysis.segmentAnalysis) return;
    state.analysis.segmentLoading = true;
    state.analysis.segmentError = null;
    try {
      const res = await analyzeRoadbookActivity(state.roadbook.id, actId);
      state.analysis.segmentAnalysis = res;
      state.analysis.segmentActivityId = actId;
    } catch (e) {
      state.analysis.segmentError = e?.data?.detail || e?.message || 'Erreur analyse segment par segment';
      state.analysis.segmentAnalysis = null;
      state.analysis.segmentActivityId = actId;
    } finally {
      state.analysis.segmentLoading = false;
      render();
    }
  }

  function coachChatSectionHtml() {
    const goalId = goal?.id || state.roadbook?.sport_goal_id || null;
    const roadbookId = state.roadbook?.id || null;
    const hasContext = !!(goalId || roadbookId);
    const msgs = state.coach?.messages || [];
    const loading = !!state.coach?.loading;
    const sending = !!state.coach?.sending;
    const autoLoading = !!state.coach?.autoLoading;
    const error = state.coach?.error;
    const draft = state.coach?.draft || '';
    const open = !!state.coach?.open;
    const quick = [
      { label: 'Analyser mes \u00e9carts', prompt: "Analyse mes \u00e9carts principaux sur cette course (allure, ravitos, pentes, fatigue) et dis-moi les 3 priorit\u00e9s d'am\u00e9lioration." },
      { label: 'Ajuster la strat\u00e9gie', prompt: "En te basant sur cette analyse, propose des ajustements concrets de strat\u00e9gie (allure de base, pentes mont\u00e9e/descente, gestion des arr\u00eats, nutrition) pour la prochaine \u00e9dition." },
      { label: "Plan d'action", prompt: "Donne-moi un plan d'action simple sur 4 semaines pour corriger les principaux \u00e9carts observ\u00e9s sur cette course." },
    ];
    const lastAssistant = [...msgs].reverse().find(m => m.role !== 'user');
    const badge = autoLoading ? 'R\u00e9sum\u00e9 en cours\u2026' : (sending ? 'R\u00e9ponse en cours\u2026' : (lastAssistant ? 'Coach pr\u00eat' : 'Nouveau'));
    return `
      ${open ? `
      <div data-coach-overlay style="position:fixed;inset:0;z-index:10050;background:transparent;display:flex;justify-content:flex-end;align-items:stretch;padding:0;pointer-events:none">
        <div data-coach-drawer role="dialog" aria-modal="false" aria-label="Chat coach IA" style="width:min(560px,calc(100vw - 24px));max-width:100vw;height:100%;background:#fff;box-shadow:-8px 0 32px rgba(0,0,0,.18);display:flex;flex-direction:column;pointer-events:auto;border-left:1px solid #e2e8f0">
          <div style="padding:14px 16px;border-bottom:1px solid #e2e8f0;display:flex;justify-content:space-between;gap:10px;align-items:flex-start">
            <div>
              <div class="sport-eyebrow">Coach IA</div>
              <div style="font-weight:700;font-size:16px;color:#0f172a;margin-top:2px">Objectif & analyse</div>
              <div class="strategy-muted" style="margin-top:4px;font-size:12px">${esc((goal?.name || state.roadbook?.name || state.roadbook?.nom_course || 'Course'))}${state.analysis?.segmentAnalysis ? ' \u00b7 analyse s\u00e9lectionn\u00e9e' : ''}</div>
            </div>
            <div style="display:flex;gap:8px;align-items:center">
              <button type="button" class="btn btn-secondary btn-sm" data-coach-refresh ${loading||sending||autoLoading ? 'disabled' : ''}>Recharger</button>
              <button type="button" class="btn btn-secondary btn-sm" data-coach-close aria-label="Fermer le chat">Fermer</button>
            </div>
          </div>
          <div style="padding:10px 16px;border-bottom:1px solid #e2e8f0;display:flex;gap:8px;flex-wrap:wrap">
            ${quick.map(q => `<button type="button" class="btn btn-secondary btn-sm" data-coach-quick="${esc(q.prompt)}" ${sending||autoLoading ? 'disabled' : ''}>${esc(q.label)}</button>`).join('')}
            <button type="button" class="btn btn-secondary btn-sm" data-coach-auto ${sending||autoLoading || !hasContext ? 'disabled' : ''}>${autoLoading ? 'Analyse coach\u2026' : 'R\u00e9sum\u00e9 auto'}</button>
          </div>
          ${error ? `<div style="padding:8px 16px;color:#b91c1c;font-size:13px;border-bottom:1px solid #fee2e2;background:#fef2f2">${esc(error)}</div>` : ''}
          <div data-coach-messages style="flex:1 1 auto;min-height:120px;overflow:auto;padding:14px 16px;background:#f8fafc;display:flex;flex-direction:column;gap:10px">
            ${loading ? '<p class="strategy-muted">Chargement de l\u2019historique coach\u2026</p>' : ''}
            ${!loading && !msgs.length ? '<p class="strategy-muted">Pas encore de message. Pose une question ou lance le r\u00e9sum\u00e9 coach.</p>' : ''}
            ${msgs.slice(-30).map(m => {
              const mine = m.role === 'user';
              return `<div style="align-self:${mine?'flex-end':'flex-start'};max-width:92%;background:${mine?'#dbeafe':'#ffffff'};border:1px solid ${mine?'#bfdbfe':'#e2e8f0'};border-radius:12px;padding:10px 12px;box-shadow:0 1px 2px rgba(0,0,0,.03)">
                <div style="font-size:11px;color:#64748b;margin-bottom:4px">${mine?'Moi':'Coach IA'}${m._auto ? ' \u00b7 auto' : ''}</div>
                <div style="white-space:pre-wrap;font-size:13px;line-height:1.55;color:#0f172a">${esc(m.content || '')}</div>
              </div>`;
            }).join('')}
          </div>
          <div style="padding:12px 16px;border-top:1px solid #e2e8f0;background:#fff">
            <div style="display:flex;gap:8px;align-items:flex-end">
              <textarea data-coach-input rows="3" placeholder="Pose ta question au coach..." style="flex:1 1 auto;min-width:0;padding:10px;border:1px solid #cbd5e1;border-radius:10px;font:inherit;font-size:13px;resize:vertical">${esc(draft)}</textarea>
              <button type="button" class="btn btn-primary" data-coach-send ${sending||autoLoading ? 'disabled' : ''}>${sending ? 'Envoi\u2026' : 'Envoyer'}</button>
            </div>
            <div class="strategy-muted" style="margin-top:6px;font-size:11px">Ctrl+Entr\u00e9e pour envoyer. R\u00e9ponses IA bas\u00e9es sur tes donn\u00e9es ForgeAI (contexte compact).</div>
          </div>
        </div>
      </div>` : ''}
    `;
  }

  function analysisSectionHtml() {
    if (!state.analysis) state.analysis = { loading:false,error:null,activities:[],selectedActivityId:null,applied:'',segmentLoading:false,segmentError:null,segmentAnalysis:null,segmentActivityId:null };
    const aState = state.analysis;
    const goalDate = state.goal?.target_date || (state.roadbook?.date_heure_depart || '').slice(0,10) || null;
    const activities = Array.isArray(aState.activities) ? aState.activities : [];
    const selected = activities.find(a => Number(a.id) === Number(aState.selectedActivityId)) || null;
    const planned = (state.comparison?.comparison?.scenarios || []).find(s => s.scenario === (state.comparison?.selected_scenario || state.selectedScenario)) || (state.comparison?.comparison?.scenarios || [])[0] || null;
    const realPace = _activityPaceMinPerKm(selected);
    const realDistKm = selected?.distance_m != null ? Number(selected.distance_m) / 1000 : null;
    const realDurMin = selected?.duration_seconds != null ? Number(selected.duration_seconds) / 60 : null;
    const realDplus = selected?.elevation_gain_m != null ? Number(selected.elevation_gain_m) : null;
    const plannedPace = (planned?.distance_km && planned?.total_time_min) ? (planned.total_time_min / Math.max(0.001, planned.distance_km)) : null;
    const paceDelta = (realPace != null && plannedPace != null) ? (realPace - plannedPace) : null;
    const suggestedBasePace = realPace != null ? (Math.round(realPace * 100) / 100) : null; // base from real race pace

    const options = activities
      .slice()
      .sort((a,b) => new Date(b.started_at||0) - new Date(a.started_at||0))
      .slice(0, 100)
      .map(a => {
        const pace = _activityPaceMinPerKm(a);
        const dist = a.distance_m != null ? (Number(a.distance_m)/1000).toFixed(1) + ' km' : '-';
        const when = a.started_at ? fmtDateTime(a.started_at) : '-';
        const label = `${when} — ${esc(a.sport_type || 'activité')} — ${dist}${pace ? ' — ' + paceMinSec(pace) + ' min/km' : ''}`;
        return `<option value="${esc(a.id)}" ${Number(a.id)===Number(aState.selectedActivityId)?'selected':''}>${label}</option>`;
      }).join('');

    const segA = state.analysis.segmentAnalysis;
    const segRows = (segA && Array.isArray(segA.segments)) ? segA.segments : [];
    const SLOPE_KEYS = ['lt3','b3_6','b6_10','b10_15','b15_plus'];
    const SLOPE_LABELS = {lt3:'< 3 %', b3_6:'3-6 %', b6_10:'6-10 %', b10_15:'10-15 %', b15_plus:'> 15 %'};
    const slopeBucket = (g) => (g < 3 ? 'lt3' : g < 6 ? 'b3_6' : g < 10 ? 'b6_10' : g < 15 ? 'b10_15' : 'b15_plus');
    const slopeAnalysis = (() => {
      const up = { lt3:[], b3_6:[], b6_10:[], b10_15:[], b15_plus:[] };
      const desc = { lt3:[], b3_6:[], b6_10:[], b10_15:[], b15_plus:[] };
      for (const r of segRows) {
        const dist = Number(r.distance_km || 0);
        const dplus = Number(r.dplus_m || 0);
        const dminus = Number(r.dminus_m || 0);
        const pace = Number(r.real_moving_pace_min_per_km ?? r.real_pace_min_per_km);
        const planned = Number(r.planned_pace_min_per_km);
        if (!Number.isFinite(dist) || dist <= 0.05 || !Number.isFinite(pace) || pace <= 0) continue;
        const gradeUp = (dplus / dist) * 100.0 / 1000.0; // same formula as strategy_engine
        const gradeDown = (dminus / dist) * 100.0 / 1000.0;
        const isDesc = gradeDown >= 3 && gradeDown > gradeUp;
        const grade = isDesc ? gradeDown : gradeUp;
        const key = slopeBucket(grade);
        (isDesc ? desc : up)[key].push({ pace, dist, planned: (Number.isFinite(planned) && planned > 0) ? planned : null });
      }
      const avgPace = (arr) => arr.length ? (arr.reduce((s,x)=>s+x.pace*x.dist,0) / arr.reduce((s,x)=>s+x.dist,0)) : null;
      const avgRatio = (arr) => {
        const valid = arr.filter(x => Number.isFinite(x.planned) && x.planned > 0);
        return valid.length ? (valid.reduce((s,x)=>s+(x.pace/x.planned)*x.dist,0) / valid.reduce((s,x)=>s+x.dist,0)) : null;
      };
      const out = {
        upReal: Object.fromEntries(SLOPE_KEYS.map(k => [k, avgPace(up[k])])),
        descReal: Object.fromEntries(SLOPE_KEYS.map(k => [k, avgPace(desc[k])])),
        upRatio: Object.fromEntries(SLOPE_KEYS.map(k => [k, avgRatio(up[k])])),
        descRatio: Object.fromEntries(SLOPE_KEYS.map(k => [k, avgRatio(desc[k])])),
      };
      const hasAny = [...Object.values(out.upReal), ...Object.values(out.descReal)].some(v => v!=null);
      return hasAny ? out : null;
    })();
    const slopeSuggestions = slopeAnalysis ? { up: slopeAnalysis.upReal, desc: slopeAnalysis.descReal } : null;
    const segTable = (selected && state.analysis.segmentLoading) ? '<p class="strategy-muted" style="margin-top:10px">Chargement analyse segment par segment…</p>'
      : (selected && state.analysis.segmentError) ? `<p style="margin-top:10px;color:#b91c1c;font-size:13px">${esc(state.analysis.segmentError)}</p>`
      : (selected && segRows.length && Number(state.analysis.segmentActivityId) === Number(selected.id)) ? `
        <div style="margin-top:4px">
          ${segA?.message ? `<p class="strategy-muted" style="margin:6px 0 0">${esc(segA.message)}</p>` : ''}
          <div style="overflow:auto;margin-top:8px"><table class="strategy-table">
            <thead>
              <tr>
                <th rowspan="2">Segment</th><th rowspan="2">Km cum.</th><th rowspan="2">D+ / D-</th><th rowspan="2">Pente</th>
                <th colspan="4" style="text-align:center;border-left:2px solid #cbd5e1">Prévus</th>
                <th colspan="4" style="text-align:center;border-left:2px solid #cbd5e1">Réel</th>
                <th colspan="4" style="text-align:center;border-left:2px solid #cbd5e1">Écarts</th>
              </tr>
              <tr>
                <th style="border-left:2px solid #cbd5e1">Allure</th><th>Temps seg.</th><th>Arrêt</th><th>Temps cum.</th>
                <th style="border-left:2px solid #cbd5e1">Allure mouv.</th><th>Temps seg.</th><th>Arrêt estimé</th><th>Temps cum.</th>
                <th style="border-left:2px solid #cbd5e1">Allure</th><th>Temps seg.</th><th>Arrêt</th><th>Temps cum.</th>
              </tr>
            </thead>
            <tbody>
              ${segRows.map(r => {
                const dSeg = (r.delta_seg_min!=null) ? ((r.delta_seg_min>=0?'+':'') + Math.round(r.delta_seg_min) + ' min') : '-';
                const dCum = (r.delta_cum_min!=null) ? ((r.delta_cum_min>=0?'+':'') + Math.round(r.delta_cum_min) + ' min') : '-';
                const style = (r.delta_cum_min!=null && r.delta_cum_min>0) ? 'color:#b91c1c' : (r.delta_cum_min!=null && r.delta_cum_min<0 ? 'color:#166534' : '');
                const realPaceForCompare = (r.real_moving_pace_min_per_km ?? r.real_pace_min_per_km);
                const paceDeltaSeg = (realPaceForCompare!=null && r.planned_pace_min_per_km!=null) ? (realPaceForCompare - r.planned_pace_min_per_km) : null;
                const paceStyle = paceDeltaSeg!=null ? (paceDeltaSeg>0 ? 'color:#b91c1c' : (paceDeltaSeg<0 ? 'color:#166534' : '')) : '';
                const paceDeltaTxt = paceDeltaSeg!=null ? fmtPaceDelta(paceDeltaSeg) : '-';
                const dist = Number(r.distance_km || 0);
                const dplus = Number(r.dplus_m || 0);
                const dminus = Number(r.dminus_m || 0);
                const gradeUp = dist > 0 ? (dplus / dist) * 100.0 / 1000.0 : null;
                const gradeDown = dist > 0 ? (dminus / dist) * 100.0 / 1000.0 : null;
                const isDesc = gradeDown != null && gradeUp != null && gradeDown >= 3 && gradeDown > gradeUp;
                const slopeLabel = (gradeUp==null && gradeDown==null) ? '-' : (isDesc ? `Desc ${gradeDown.toFixed(1)}%` : `Mont ${ (gradeUp??0).toFixed(1)}%`);
                const plannedStop = r.planned_stop_min!=null ? Number(r.planned_stop_min) : null;
                const realStop = r.real_stop_min!=null ? Number(r.real_stop_min) : null;
                const stopDelta = (realStop!=null && plannedStop!=null) ? (realStop-plannedStop) : (realStop!=null && plannedStop==null ? realStop : null);
                const stopDeltaTxt = stopDelta!=null ? ((stopDelta>=0?'+':'') + Math.round(stopDelta)+' min') : '-';
                const stopStyle = stopDelta!=null ? (stopDelta>0 ? 'color:#b91c1c' : (stopDelta<0 ? 'color:#166534' : '')) : '';
                return `<tr>
                  <td>${esc(r.name || r.checkpoint_name || ('Segment '+((r.ord_idx??0)+1)))}</td>
                  <td>${r.km_cum!=null ? Number(r.km_cum).toFixed(2) : '-'}</td>
                  <td>${r.dplus_m!=null ? '+'+Math.round(Number(r.dplus_m))+'m' : '-'} / ${r.dminus_m!=null ? '-'+Math.round(Number(r.dminus_m))+'m' : '-'}</td>
                  <td>${esc(slopeLabel)}</td>
                  <td style="border-left:2px solid #e2e8f0">${r.planned_pace_min_per_km!=null ? paceMinSec(r.planned_pace_min_per_km)+' min/km' : '-'}</td>
                  <td>${r.planned_seg_min!=null ? minToHhmm(r.planned_seg_min) : '-'}</td>
                  <td>${plannedStop!=null && plannedStop>0 ? Math.round(plannedStop)+' min' : '-'}</td>
                  <td>${r.planned_cum_min!=null ? minToHhmm(r.planned_cum_min) : '-'}</td>
                  <td style="border-left:2px solid #e2e8f0" title="${r.real_pace_min_per_km!=null ? 'Allure avec arrêts: '+paceMinSec(r.real_pace_min_per_km)+' min/km' : ''}">${(r.real_moving_pace_min_per_km ?? r.real_pace_min_per_km)!=null ? paceMinSec(r.real_moving_pace_min_per_km ?? r.real_pace_min_per_km)+' min/km' : '-'}</td>
                  <td>${r.real_seg_min!=null ? minToHhmm(r.real_seg_min) : '-'}</td>
                  <td style="${realStop!=null && realStop>0 ? 'background:#fff7ed;color:#9a3412;font-weight:600' : ''}">${realStop!=null ? Math.round(realStop)+' min' : '-'}</td>
                  <td>${r.real_cum_min!=null ? minToHhmm(r.real_cum_min) : '-'}</td>
                  <td style="border-left:2px solid #e2e8f0;${paceStyle}">${paceDeltaTxt}</td>
                  <td style="${style}">${dSeg}</td>
                  <td style="${stopStyle}">${stopDeltaTxt}</td>
                  <td style="${style}">${dCum}</td>
                </tr>`;
              }).join('')}
            </tbody>
          </table></div>
        </div>` : (selected ? '<p class="strategy-muted" style="margin-top:10px">Analyse segment par segment en attente (points GPS requis).</p>' : '');

    const stops = (segA && segA.stops) ? segA.stops : null;
    const plannedStopMin = (planned?.total_stop_min != null) ? Number(planned.total_stop_min) : (stops?.total_planned_stop_min != null ? Number(stops.total_planned_stop_min) : null);
    const realStopMin = (stops && stops.total_real_stop_min != null) ? Number(stops.total_real_stop_min) : null;
    const stopDelta = (realStopMin != null && plannedStopMin != null) ? (realStopMin - plannedStopMin) : null;
    const stopRowStyle = 'background:#fff7ed;color:#9a3412;font-weight:600';
    const stopDeltaStyle = stopDelta!=null ? (stopDelta>0 ? 'color:#b91c1c' : (stopDelta<0 ? 'color:#166534' : 'color:#9a3412')) : 'color:#9a3412';
    const stopNote = stops?.estimated ? ' <span class="strategy-muted" style="font-weight:400">(estimé GPS)</span>' : '';

    const compRows = selected ? `
      <div style="overflow:auto;margin-top:10px"><table class="strategy-table">
        <thead><tr><th>Indicateur</th><th>Prévu (${esc(scenarioLabel(planned?.scenario || state.selectedScenario))})</th><th>Réel (Garmin)</th><th>Écart</th></tr></thead>
        <tbody>
          <tr><td>Distance</td><td>${planned?.distance_km!=null ? Number(planned.distance_km).toFixed(2)+' km' : '-'}</td><td>${realDistKm!=null ? realDistKm.toFixed(2)+' km' : '-'}</td><td>${(realDistKm!=null && planned?.distance_km!=null) ? ((realDistKm-planned.distance_km)>=0?'+':'') + (realDistKm-planned.distance_km).toFixed(2)+' km' : '-'}</td></tr>
          <tr><td>D+</td><td>${planned?.dplus_m!=null ? Math.round(planned.dplus_m)+' m' : '-'}</td><td>${realDplus!=null ? Math.round(realDplus)+' m' : '-'}</td><td>${(realDplus!=null && planned?.dplus_m!=null) ? ((realDplus-planned.dplus_m)>=0?'+':'') + Math.round(realDplus-planned.dplus_m)+' m' : '-'}</td></tr>
          <tr><td>Temps total</td><td>${planned?.total_time_min!=null ? minToHhmm(planned.total_time_min) : '-'}</td><td>${realDurMin!=null ? minToHhmm(realDurMin) : '-'}</td><td>${(realDurMin!=null && planned?.total_time_min!=null) ? ((realDurMin-planned.total_time_min)>=0?'+':'') + Math.round(realDurMin-planned.total_time_min)+' min' : '-'}</td></tr>
          <tr style="${stopRowStyle}"><td>Arrêts ravito${stopNote}</td><td>${plannedStopMin!=null ? minToHhmm(plannedStopMin) : '-'}</td><td>${realStopMin!=null ? minToHhmm(realStopMin) : '-'}</td><td style="${stopDeltaStyle}">${stopDelta!=null ? ((stopDelta>=0?'+':'') + Math.round(stopDelta)+' min') : '-'}</td></tr>
          <tr><td>Allure moyenne</td><td>${plannedPace!=null ? paceMinSec(plannedPace)+' min/km' : '-'}</td><td>${realPace!=null ? paceMinSec(realPace)+' min/km' : '-'}</td><td>${paceDelta!=null ? fmtPaceDelta(paceDelta) : '-'}</td></tr>
          <tr style="background:#f0fdf4;color:#166534"><td>Allure moyenne mouvement${stopNote}</td><td>${plannedPace!=null ? paceMinSec(plannedPace)+' min/km' : '-'}</td><td>${(realPace!=null && realDurMin!=null && realStopMin!=null && realDistKm>0) ? paceMinSec((realDurMin-realStopMin)/realDistKm)+' min/km' : '-'}</td><td>${(realPace!=null && realDurMin!=null && realStopMin!=null && realDistKm>0 && plannedPace!=null) ? fmtPaceDelta(((realDurMin-realStopMin)/realDistKm)-plannedPace) : '-'}</td></tr>
        </tbody>
      </table></div>
    ` : '<p class="strategy-muted" style="margin-top:8px">Sélectionne une activité Garmin pour voir la comparaison.</p>';

    const currentCoeffs = (() => {
      const s = (state.strategies || []).find(x => x.scenario_type === (state.selectedScenario || 'equilibre')) || (state.strategies || [])[0] || null;
      const p = (s?.parameters_json && typeof s.parameters_json === 'object') ? s.parameters_json : {};
      const c = (p.coeffs_min_per_km && typeof p.coeffs_min_per_km === 'object') ? p.coeffs_min_per_km : {};
      const d = (p.coeffs_desc_min_per_km && typeof p.coeffs_desc_min_per_km === 'object') ? p.coeffs_desc_min_per_km : {};
      const defUp = {lt3:6.75,b3_6:7.5,b6_10:9.5,b10_15:12.0,b15_plus:15.0};
      const defDesc = {lt3:5.5,b3_6:6.0,b6_10:7.0,b10_15:9.0,b15_plus:11.0};
      const pick = (src, key, def) => Number(src[key] ?? (key==='b3_6'?src.lt5:(key==='b6_10'?src.le9:(key==='b10_15'?src.gt9:(key==='b15_plus'?(src.gt15 ?? src.gt9):def)))) ?? def);
      return {
        up: Object.fromEntries(SLOPE_KEYS.map(k => [k, pick(c,k,defUp[k])])),
        desc: Object.fromEntries(SLOPE_KEYS.map(k => [k, pick(d,k,defDesc[k])])),
      };
    })();
    const suggestedCoeffs = slopeAnalysis ? {
      up: Object.fromEntries(SLOPE_KEYS.map(k => {
        const ratio = slopeAnalysis.upRatio[k];
        const cur = currentCoeffs.up[k];
        return [k, (ratio != null && Number.isFinite(ratio) && ratio > 0) ? Math.round(cur * ratio * 100) / 100 : cur];
      })),
      desc: Object.fromEntries(SLOPE_KEYS.map(k => {
        const ratio = slopeAnalysis.descRatio[k];
        const cur = currentCoeffs.desc[k];
        return [k, (ratio != null && Number.isFinite(ratio) && ratio > 0) ? Math.round(cur * ratio * 100) / 100 : cur];
      })),
    } : null;
    const slopeTable = (title, curObj, realObj, propObj, ratioObj) => `
      <div style="margin-top:10px;overflow:auto"><div style="font-size:12px;font-weight:700;color:#334155;margin-bottom:4px">${title}</div>
      <table class="strategy-table" style="max-width:860px">
        <thead><tr><th>Pente</th><th>Allure prévue actuelle</th><th>Allure réelle mesurée (mouvement)</th><th>Proposition (ajustée)</th></tr></thead>
        <tbody>
          ${SLOPE_KEYS.map((key) => {
            const label = SLOPE_LABELS[key];
            const cur = curObj[key];
            const real = realObj ? realObj[key] : null;
            const prop = propObj ? propObj[key] : cur;
            const ratio = ratioObj ? ratioObj[key] : null;
            const realTxt = real!=null ? paceMinSec(real)+' min/km' : '<span class="strategy-muted">pas assez de données</span>';
            const ratioTxt = (ratio != null && Number.isFinite(ratio)) ? ` <span class="strategy-muted">(x${Number(ratio).toFixed(2)})</span>` : '';
            const unchanged = !(ratio != null && Number.isFinite(ratio) && ratio > 0);
            return `<tr><td>${label}</td><td>${paceMinSec(cur)} /km</td><td>${realTxt}</td><td><strong>${paceMinSec(prop)} /km</strong>${ratioTxt}${unchanged && propObj ? ' <span class="strategy-muted">(inchangé)</span>' : ''}</td></tr>`;
          }).join('')}
        </tbody>
      </table></div>`;
    const slopeRows = slopeTable('Montée (D+%)', currentCoeffs.up, slopeSuggestions?.up || null, suggestedCoeffs?.up || null, slopeAnalysis?.upRatio || null)
      + slopeTable('Descentes (D-)', currentCoeffs.desc, slopeSuggestions?.desc || null, suggestedCoeffs?.desc || null, slopeAnalysis?.descRatio || null)
      + `<p class="strategy-muted" style="margin-top:6px">${slopeSuggestions
        ? 'Proposition calculée par ratio (allure réelle mouvement / allure prévue sur ces segments), pondérée par distance. Cela évite de mélanger la fatigue/heure de course dans les coeffs de pente. 5 seaux : <3 / 3-6 / 6-10 / 10-15 / >15%. Montée/descente déterminée comme dans le moteur (descente si D-% >= 3% et D-% > D+%). Les pentes sans données réelles conservent la valeur actuelle.'
        : 'Analyse segment par segment indisponible : les 5 allures montée/descente ne peuvent pas être mesurées sans trackpoints GPS horodatés (proposition = allure de base globale uniquement).'}</p>`;

    const suggestionBlock = (selected && suggestedBasePace != null) ? `
      <div class="card" style="margin-top:12px;border:1px solid #dbeafe;background:#f8fbff"><div class="card-body">
        <div class="sport-eyebrow">Ajustement proposé (appliqué aux 2 scénarios)</div>
        <div style="font-size:13px;line-height:1.7;margin-top:6px">
          <div><strong>Allure de base proposée :</strong> ${paceMinSec(suggestedBasePace)} /km <span class="strategy-muted">(allure réelle moyenne mesurée)</span></div>
          ${slopeRows}
          <div class="strategy-muted" style="margin-top:8px">Les autres paramètres (fatigue, nuit, marche, nutrition) sont conservés. Le recalcul sera lancé après application.</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;align-items:center">
          <button type="button" class="btn btn-primary btn-sm" data-analysis-apply data-pace="${esc(String(suggestedBasePace))}" data-coeffs="${esc(JSON.stringify(suggestedCoeffs?.up || {}))}" data-coeffs-desc="${esc(JSON.stringify(suggestedCoeffs?.desc || {}))}">Appliquer l'ajustement (Équilibré + Ambitieux)</button>
          <span class="strategy-muted" id="analysis-msg">${esc(aState.applied || '')}</span>
        </div>
      </div></div>` : '';

    return `
      <div class="card" data-course-section="analyse" style="margin-bottom:16px"><div class="card-body">
        <div>
          <div class="sport-eyebrow">Analyse post-course</div>
        </div>

        <div style="margin-top:12px;display:grid;gap:10px">
          <label style="display:block">
            <span style="display:block;font-size:13px;font-weight:600;margin-bottom:4px">Activité Garmin (auto : la plus proche de la date de course)</span>
            <select class="form-control" id="analysis-activity-select" ${aState.loading ? 'disabled' : ''}>
              <option value="">${aState.loading ? 'Chargement des activités...' : '— Sélectionner une activité —'}</option>
              ${options}
            </select>
          </label>
          ${aState.error ? `<div style="color:#b91c1c;font-size:13px">${esc(aState.error)}</div>` : ''}
        </div>
      </div></div>

      <div class="card" data-course-section="analyse" style="margin-bottom:16px"><div class="card-body">
        <div class="sport-eyebrow">Comparaison globale</div>
        ${compRows}
      </div></div>

      <div class="card" data-course-section="analyse" style="margin-bottom:16px"><div class="card-body">
        <div class="sport-eyebrow">Comparaison segment</div>
        ${selected ? segTable : '<p class="strategy-muted" style="margin-top:8px">Sélectionne une activité Garmin pour voir le détail par segment.</p>'}
      </div></div>
`;  }

  function render() {
    if (!root) return;
    const _scrollTop = root.scrollTop || 0;
    const _modalBody = root.querySelector('.modal-body');
    const _modalScroll = _modalBody ? _modalBody.scrollTop : 0;
    if (state.loading) { root.innerHTML = '<p class="strategy-muted">Chargement de la fiche course…</p>'; return; }
    const errorHtml = state.error ? `<div class="alert alert-danger" role="alert" style="margin-bottom:12px">${esc(state.error)}</div>` : '';
    const cmp = state.comparison;
    const scenarios = cmp?.comparison?.scenarios || [];
    const selected = getSelectedResult();
    const rb = state.roadbook;
    const nutritionBase = cmp?.nutrition_reference;
    const _selStratForNut = (state.strategies || []).find(s => s.name === (state.selectedScenario || 'equilibre')) || (state.strategies || []).find(s => s.is_selected) || null;
    const _selNutParams = (_selStratForNut?.parameters_json && typeof _selStratForNut.parameters_json === 'object') ? _selStratForNut.parameters_json : {};
    const _nutHours = (selected?.total_time_min != null) ? (Number(selected.total_time_min) / 60) : (nutritionBase?.hours ?? null);
    const _waterPerH = Number(_selNutParams.target_water_ml_per_h ?? nutritionBase?.target_water_ml_per_h ?? (_nutHours ? (Number(nutritionBase?.water_ml||0)/_nutHours) : 0)) || 0;
    const _carbsPerH = Number(_selNutParams.target_carbs_g_per_h ?? nutritionBase?.target_carbs_g_per_h ?? (_nutHours ? (Number(nutritionBase?.carbs_g||0)/_nutHours) : 0)) || 0;
    const _sodiumPerH = Number(_selNutParams.target_sodium_mg_per_h ?? nutritionBase?.target_sodium_mg_per_h ?? (_nutHours ? ((Number(nutritionBase?.sodium_g||0)*1000)/_nutHours) : 0)) || 0;
    const nutrition = (_nutHours != null) ? {
      ...nutritionBase,
      hours: _nutHours,
      water_ml: _waterPerH * _nutHours,
      carbs_g: _carbsPerH * _nutHours,
      sodium_g: (_sodiumPerH * _nutHours) / 1000,
      water_ml_per_h: _waterPerH,
      carbs_g_per_h: _carbsPerH,
      sodium_mg_per_h: _sodiumPerH,
    } : nutritionBase;
    const goalDateIso = state.goal?.goal_date || rb?.date_heure_depart || rb?.date || null;
    const isFutureCourse = (() => {
      if (!goalDateIso) return false;
      const s = String(goalDateIso).slice(0, 10);
      const d = new Date(s + 'T23:59:59');
      return !Number.isNaN(d.getTime()) && d.getTime() > Date.now();
    })();
    const isCourseDone = ['done','completed','achieved'].includes(String(goal?.status || state.roadbook?.status || '').toLowerCase());
  const allowedTabs = ['strategie','nutrition']
    .concat(isCourseDone ? ['nutrition_analyse'] : [])
    .concat(['params'])
    .concat(isFutureCourse ? [] : ['analyse']);
    const tab = allowedTabs.includes(state.activeTab) ? state.activeTab : 'roadbook';
    const tabBtn = (key, label) => `<button type="button" id="course-tab-${key}" class="tab-button ${tab===key?'tab-button--active':''}" data-course-tab="${key}" role="tab" aria-controls="course-panel-${key}" aria-selected="${tab===key?'true':'false'}" tabindex="${tab===key?'0':'-1'}">${label}</button>`;

    root.innerHTML = `
      <style>
        .strategy-print-root { max-width:100%; overflow-x:hidden; }
        .strategy-print-root .card { min-width:0; max-width:100%; }
        .strategy-grid { display:grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,220px),1fr)); gap:12px; margin-bottom:16px; }
        .strategy-kpi { border:1px solid #e2e8f0; border-radius:10px; padding:12px; background:#fff; min-width:0; overflow:hidden; }
        .strategy-kpi .label{font-size:12px;color:#64748b;margin-bottom:4px}
        .strategy-kpi .value{font-size:20px;font-weight:700;color:#0f172a}
        .strategy-kpi .sub{font-size:12px;color:#64748b;margin-top:4px}
        .strategy-muted{color:#64748b;font-size:13px}
        .strategy-table{width:100%;border-collapse:collapse;font-size:12px}
        .strategy-table th,.strategy-table td{padding:6px 8px;border-bottom:1px solid #e2e8f0;vertical-align:top;text-align:left}
        .strategy-table th{font-size:11px;color:#475569;text-transform:uppercase;letter-spacing:.03em;background:#f8fafc;position:sticky;top:0}
        .strategy-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0 16px}
        .strategy-pill{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;background:#eff6ff;color:#1d4ed8}
        .strategy-pill.ok{background:#ecfdf5;color:#047857}.strategy-pill.warn{background:#fff7ed;color:#c2410c}.strategy-pill.bad{background:#fef2f2;color:#b91c1c}
        .strategy-charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:12px;margin:12px 0 16px}
        .strategy-chart{border:1px solid #e2e8f0;border-radius:10px;padding:10px;background:#fff}
        .strategy-chart-title{font-size:12px;font-weight:600;color:#334155;margin-bottom:6px}
        .strategy-warn{background:#fff7ed;border:1px solid #fed7aa;color:#9a3412;padding:10px 12px;border-radius:8px;font-size:12px;line-height:1.5}
        .strategy-editor input[type="number"], .strategy-editor input[type="text"]{width:100%;min-width:64px;padding:4px 6px;border:1px solid #cbd5e1;border-radius:6px;font-size:12px}
        .strategy-editor select{width:100%;min-width:72px;padding:4px 6px;border:1px solid #cbd5e1;border-radius:6px;font-size:12px}
        .strategy-editor td{min-width:72px}
        @media (max-width: 640px) {
          .param-row { grid-template-columns: 1fr !important; gap:6px !important; }
          .param-row > div:last-child { justify-self:stretch !important; width:100% !important; }
          .param-row-controls { width:100% !important; justify-content:space-between !important; }
          .param-row-controls input { width:auto !important; flex:1 1 0 !important; }
          .strategy-grid { grid-template-columns: 1fr; }
          .strategy-charts { grid-template-columns: 1fr; }
          .strategy-kpi .value { font-size: 18px; }
          .strategy-card { padding: 0; }
          .strategy-table th, .strategy-table td { padding: 6px 4px; font-size: 11px; }
          .strategy-actions { gap: 6px; }
          .strategy-actions .btn { width: 100%; justify-content: center; }
          .strategy-editor input, .strategy-editor select { min-width: 72px; }
        }
        @media print {
          body * { visibility: hidden !important; }
          .strategy-print-root, .strategy-print-root * { visibility: visible !important; }
          .strategy-print-root { position: absolute; left: 0; top: 0; width: 100%; background: #fff; }
          .strategy-no-print { display:none !important; }
        }
        @media (prefers-color-scheme: dark) {
          .strategy-print-root, .strategy-print-root .card, .strategy-print-root .card-body { background:#1e293b !important; color:#e5e7eb !important; }
          .strategy-print-root .strategy-muted { color:#cbd5e1 !important; }
          .strategy-print-root .strategy-kpi, .strategy-print-root .strategy-chart { background:#0f172a !important; border-color:#334155 !important; }
          .strategy-print-root .strategy-kpi .label, .strategy-print-root .strategy-kpi .sub, .strategy-print-root .strategy-chart-title { color:#cbd5e1 !important; }
          .strategy-print-root .strategy-kpi .value { color:#f8fafc !important; }
          .strategy-print-root .strategy-table th { background:#0f172a !important; color:#e2e8f0 !important; }
          .strategy-print-root .strategy-table td, .strategy-print-root .strategy-table th { border-color:#334155 !important; color:#e5e7eb !important; }
          .strategy-print-root input, .strategy-print-root select { background:#0f172a !important; color:#e5e7eb !important; border-color:#475569 !important; }
          .strategy-print-root .btn-secondary { background:#334155 !important; color:#f8fafc !important; border-color:#475569 !important; }
          .strategy-print-root .btn-link { color:#93c5fd !important; }
          .strategy-print-root [data-course-section="params"] div[style*="border-bottom:1px solid #f1f5f9"] { border-bottom-color:#334155 !important; }
        }
      </style>

      ${errorHtml}

            <div class="buildings-tabs" role="tablist" aria-label="Sections de la fiche course" aria-orientation="horizontal" style="margin:0 0 14px 0;border-radius:10px 10px 0 0;">
        ${tabBtn('roadbook','Roadbook')}
          ${tabBtn('strategie','Stratégie de course')}
          ${isFutureCourse ? '' : tabBtn('analyse','Analyse de course')}
          ${tabBtn('nutrition','Stratégie nutritionnelle')}
          ${isCourseDone ? tabBtn('nutrition_analyse','Analyse nutritionnelle') : ''}
          ${tabBtn('params','Paramètres')}
      </div>

      <div class="strategy-print-root">
        <div class="card" data-course-main="1" style="margin-bottom:12px">
          <div class="card-body">
            <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start">
              <div>
                <div class="sport-eyebrow">Course</div>
                <h3 style="margin:4px 0 6px">${esc(rb.nom_course || 'Roadbook')}</h3>
                <div class="strategy-muted">Départ: ${fmtDateTime(rb.date_heure_depart)} · Distance ${km(rb.distance_totale_km)} · D+ ${m(rb.dplus_totaux_m)} · D- ${m(rb.dminus_totaux_m ?? ((state.checkpoints||[]).reduce((a,c)=>a+Number(c.dminus_depuis_precedent||0),0) || null))}</div>
              </div>
              <div class="strategy-no-print" style="text-align:right;display:flex;gap:8px;align-items:center;justify-content:flex-end;flex-wrap:wrap">
                <span class="strategy-pill">Sélectionné: ${esc(scenarioLabel(state.selectedScenario))}</span>
                <button type="button" class="btn btn-primary btn-sm" data-strategy-refresh>Actualiser</button>
                <button type="button" class="btn btn-secondary btn-sm" data-strategy-print>Imprimer / Export PDF</button>
                <button type="button" class="btn btn-primary btn-sm" data-coach-open>Ouvrir le chat</button>
              </div>
            </div>
          </div>
        </div>

        <div data-course-main="1" style="margin-bottom:8px">
          <span class="strategy-muted" id="auto-calc-msg">${esc(state.segmentMsg || '')}</span>
        </div>

        <div data-course-main="1">${coherenceBlock()}</div>

        <div class="strategy-grid" data-course-section="strategie">
          <div class="strategy-kpi"><div class="label">Temps total (${esc(scenarioLabel(selected?.scenario || state.selectedScenario))})</div><div class="value">${minToHhmm(selected?.total_time_min)}</div><div class="sub">Mouvement ${minToHhmm(selected?.total_moving_time_min)} · Arrêts ${minToHhmm(selected?.total_stop_min)}</div></div>
          <div class="strategy-kpi"><div class="label">Arrivée estimée</div><div class="value">${(() => {
            if (!selected) return '-';
            const lastEta = selected?.segments?.length ? selected.segments[selected.segments.length - 1]?.eta : null;
            const etaClock = fmtEtaClock(lastEta);
            if (etaClock) {
              const depDate = rb.date_heure_depart ? String(rb.date_heure_depart).match(/^(\d{4})-(\d{2})-(\d{2})/) : null;
              const etaDate = lastEta ? String(lastEta).match(/^(\d{4})-(\d{2})-(\d{2})/) : null;
              let dayExtra = '';
              if (depDate && etaDate) {
                const d0 = Date.UTC(+depDate[1], +depDate[2]-1, +depDate[3]);
                const d1 = Date.UTC(+etaDate[1], +etaDate[2]-1, +etaDate[3]);
                const dd = Math.round((d1-d0)/86400000);
                if (dd > 0) dayExtra = ` (+${dd}j)`;
              }
              return esc(etaClock + dayExtra);
            }
            if (selected?.total_time_min != null && rb?.date_heure_depart) {
              const m = String(rb.date_heure_depart).match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/);
              if (m) {
                const start = new Date(Date.UTC(+m[1], +m[2]-1, +m[3], +m[4], +m[5]));
                const arr = new Date(start.getTime() + Number(selected.total_time_min) * 60000);
                const hh = String(arr.getUTCHours()).padStart(2,'0');
                const mm = String(arr.getUTCMinutes()).padStart(2,'0');
                const dd = Math.round((Date.UTC(arr.getUTCFullYear(),arr.getUTCMonth(),arr.getUTCDate()) - Date.UTC(+m[1],+m[2]-1,+m[3]))/86400000);
                return esc(`${hh}:${mm}${dd>0?` (+${dd}j)`:''}`);
              }
            }
            return selected?.total_time_min != null ? esc(minToHhmm(selected.total_time_min)) : '-';
          })()}</div><div class="sub">${rb.date_heure_depart ? `Départ ${fmtDateTime(rb.date_heure_depart)}` : 'Date/heure de départ non définie'}</div></div>
          <div class="strategy-kpi"><div class="label">Allure moyenne estimée</div><div class="value">${selected?.distance_km ? pace((selected.total_time_min||0) / Math.max(0.001, selected.distance_km)) : '-'}</div><div class="sub">Inclut arrêts (temps total / distance)</div></div>
          <div class="strategy-kpi"><div class="label">Écarts vs équilibre</div><div class="value">${selected ? (selected.scenario === 'equilibre' ? 'Référence' : `${(cmp?.comparison?.delta_min_vs_equilibre?.[selected.scenario] ?? 0) > 0 ? '+' : ''}${num(cmp?.comparison?.delta_min_vs_equilibre?.[selected.scenario],0)} min`) : '-'}</div><div class="sub">Ambitieux - attendu en général</div></div>
        </div>

        <div class="card" data-course-section="strategie" style="margin-bottom:16px"><div class="card-body">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap">
            <div><div class="sport-eyebrow">Comparaison scénarios</div><h3 style="margin:4px 0 0">Équilibré / Ambitieux</h3></div>
          </div>
          ${scenarios.length ? `
          <div style="overflow:auto;margin-top:10px"><table class="strategy-table">
            <thead><tr><th>Scénario</th><th>Temps total</th><th>Mouvement</th><th>Arrêts</th><th>Écart vs équilibre</th><th>Paramètres clés</th><th class="strategy-no-print">Action</th></tr></thead>
            <tbody>${scenarios.map((s) => { const d = cmp?.comparison?.delta_min_vs_equilibre?.[s.scenario]; const p = s.parameters || {}; const isSel = s.scenario === (cmp?.selected_scenario || state.selectedScenario); return `
              <tr style="${isSel ? 'background:#f8fbff' : ''}">
                <td><strong style="color:${scenarioColor(s.scenario)}">${esc(scenarioLabel(s.scenario))}</strong> ${isSel ? '<span class="strategy-pill ok">sélectionné</span>' : ''}</td>
                <td>${minToHhmm(s.total_time_min)}</td><td>${minToHhmm(s.total_moving_time_min)}</td><td>${minToHhmm(s.total_stop_min)}</td>
                <td>${d == null ? '-' : `${d > 0 ? '+' : ''}${num(d,0)} min`}</td>
                <td class="strategy-muted">pace x${num(p.pace_multiplier,2)} · fatigue ${num(p.fatigue_base_pct_per_hour,2)}%/h + ${num(p.fatigue_dplus_pct_per_1000m,2)}%/1000m D+ · nuit ${num(p.night_slowdown_pct,1)}% · marche ${p.walk_enabled ? `≥${num(p.walk_grade_up_pct_threshold,0)}%` : 'off'}</td>
                <td class="strategy-no-print"><button type="button" class="btn btn-secondary btn-sm" data-strategy-select="${esc(s.scenario)}">Sélectionner</button></td>
              </tr>`; }).join('')}</tbody>
          </table></div>` : '<p class="strategy-muted" style="margin:8px 0 0">Aucune comparaison calculée pour le moment. Le calcul se lance automatiquement après modification.</p>'}
        </div></div>

        <div class="strategy-charts" data-course-section="strategie">
          ${svgBarChart({ title: 'Comparaison temps total (min)', items: scenarios.map(s=>({label:scenarioLabel(s.scenario), value: Number(s.total_time_min||0), color: scenarioColor(s.scenario)})), valueFmt:(v)=>minToHhmm(v) })}
          ${svgLineChart({ title: 'Progression cumulative (temps)', points: (selected?.segments||[]).map((s,i)=>({x:i+1,y:s.cum_time_min,label:s.name})), yLabel:'min', color: scenarioColor(selected?.scenario||'equilibre'), valueFmt:(v)=>minToHhmm(v) })}
        </div>
        <div class="strategy-charts" data-course-section="strategie">
          ${svgLineChart({ title: 'D+ cumulé', points: (selected?.segments||[]).map((s,i)=>({x:i+1,y:s.cum_dplus_m,label:s.name})), yLabel:'m', color:'#7c3aed', valueFmt:(v)=>`${Math.round(v)} m` })}
          ${svgLineChart({ title: 'Fatigue estimée (facteur)', points: (selected?.segments||[]).map((s,i)=>({x:i+1,y:s.fatigue_factor,label:s.name})), yLabel:'x', color:'#b45309', valueFmt:(v)=>num(v,3) })}
        </div>

        <div class="card" data-course-section="roadbook" style="margin-bottom:16px"><div class="card-body">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap">
                 <div><div class="sport-eyebrow">Checkpoints (éditeur)</div></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <button type="button" class="btn btn-primary btn-sm strategy-no-print" data-cp-save-all>Enregistrer</button>
              <button type="button" class="btn btn-secondary btn-sm strategy-no-print" data-cp-add-row>+ Ajouter checkpoint</button>
            </div>
          </div>
          <div style="overflow:auto;margin-top:10px">
          <table class="strategy-table strategy-editor">
            <thead><tr><th class="strategy-no-print" style="width:72px"></th><th>#</th><th>Nom</th><th>Km cum.</th><th>Km seg.</th><th>D+ seg.</th><th>D- seg.</th><th>Ravito</th><th>Arrêt (min)</th><th>Barrière (hh:mm)</th><th class="strategy-no-print">Actions</th></tr></thead>
            <tbody id="cp-tbody">
              ${state.checkpoints.map((cp, idx) => `
                <tr data-cp-row="${cp.id}" data-cp-id="${cp.id}">
                  <td class="strategy-no-print" style="width:72px;text-align:center;white-space:nowrap"><button type="button" class="btn btn-link btn-sm" data-cp-move-up aria-label="Monter checkpoint ${idx+1}">&#8593;</button><button type="button" class="btn btn-link btn-sm" data-cp-move-down aria-label="Descendre checkpoint ${idx+1}">&#8595;</button></td>
                  <td class="cp-idx">${idx+1}</td>
                  <td><input data-cp-field="nom" aria-label="Nom du checkpoint ${idx+1}" type="text" value="${esc(cp.nom || '')}" style="min-width:140px" /></td>
                  <td><input data-cp-field="km_cumule" aria-label="Km cumules au checkpoint ${idx+1}" type="number" step="0.01" value="${cp.km_cumule ?? ''}" /></td>
                  <td><input data-cp-field="km_depuis_precedent" aria-label="Km depuis checkpoint precedent ${idx+1}" type="number" step="0.01" value="${cp.km_depuis_precedent ?? ''}" /></td>
                  <td><input data-cp-field="dplus_depuis_precedent" aria-label="D+ depuis checkpoint precedent ${idx+1}" type="number" step="1" value="${cp.dplus_depuis_precedent ?? ''}" /></td>
                  <td><input data-cp-field="dminus_depuis_precedent" aria-label="D- depuis checkpoint precedent ${idx+1}" type="number" step="1" value="${cp.dminus_depuis_precedent ?? ''}" /></td>
                  <td style="text-align:center"><input data-cp-field="has_ravitaillement" aria-label="Ravitaillement au checkpoint ${idx+1}" type="checkbox" ${cp.has_ravitaillement ? 'checked' : ''} /></td>
                  <td><input data-cp-field="temps_arret_prevu_min" aria-label="Temps arret checkpoint en minutes ${idx+1}" type="number" step="1" value="${cp.temps_arret_prevu_min ?? cp.stop_duration_min ?? ''}" /></td>
                  <td><div style="display:flex;gap:4px;align-items:center"><input data-cp-field="barrier_time_min_from_start" aria-label="Heure de barriere du checkpoint ${idx+1}, format HH:MM" aria-describedby="cp-editor-msg" type="time" value="${barrierInputValue(cp.barrier_time_min_from_start, state.roadbook.date_heure_depart)}" style="min-width:110px" /><select data-cp-field="barrier_day_offset" aria-label="Jour de barriere du checkpoint ${idx+1}" style="width:72px" title="Jour de barrière"><option value="0" ${barrierDayOffset(cp.barrier_time_min_from_start, state.roadbook.date_heure_depart)===0?'selected':''}>J</option><option value="1" ${barrierDayOffset(cp.barrier_time_min_from_start, state.roadbook.date_heure_depart)===1?'selected':''}>J+1</option><option value="2" ${barrierDayOffset(cp.barrier_time_min_from_start, state.roadbook.date_heure_depart)===2?'selected':''}>J+2</option></select></div></td>
                  <td class="strategy-no-print" style="white-space:nowrap">
                    <span class="strategy-muted" data-cp-status="${cp.id}" style="font-size:11px;margin-right:6px"></span>
                    <button type="button" class="btn btn-link btn-sm" data-cp-delete="${cp.id}" aria-label="Supprimer checkpoint ${idx+1}" style="color:#b91c1c">Suppr.</button>
                  </td>
                </tr>`).join('')}
            </tbody>
          </table></div>
          <p class="strategy-muted" id="cp-editor-msg" data-cp-editor-msg role="status" aria-live="polite" style="margin-top:8px"></p>
        </div></div>

        <div class="card" data-course-section="roadbook" style="margin-bottom:16px"><div class="card-body">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap">
            <div><div class="sport-eyebrow">Segments (éditeur complet)</div></div>
          </div>
          ${state.segments.length ? `
          <div style="overflow:auto;margin-top:10px"><table class="strategy-table strategy-editor">
            <thead><tr><th>#</th><th>Nom</th><th>Km</th><th>D+/D-</th><th>Pente D+</th><th>Allure calc.</th><th>Mode</th><th>Terrain</th><th>Difficulté</th><th>Intensité</th><th>Alt. départ</th><th>Alt. arrivée</th><th>Fatigue</th><th>Facteur nuit</th><th>Notes</th><th class="strategy-no-print">Action</th></tr></thead>
            <tbody>
              ${state.segments.map((s, idx) => {
                const dist = (s.km_cumules != null && idx > 0 && state.segments[idx-1]?.km_cumules != null) ? (Number(s.km_cumules) - Number(state.segments[idx-1].km_cumules)) : null;
                return `
                <tr data-seg-row="${s.id}">
                  <td>${idx+1}</td>
                  <td><input data-seg-field="name" aria-label="Nom du segment ${idx+1}" type="text" value="${esc(s.name || '')}" style="min-width:120px" /></td>
                  <td>${dist != null ? km(dist) : (s.km_cumules != null ? km(s.km_cumules) : '-')}</td>
                  <td>${m(s.dplus_cumules != null && idx>0 && state.segments[idx-1]?.dplus_cumules!=null ? (Number(s.dplus_cumules)-Number(state.segments[idx-1].dplus_cumules)) : null)} / ${m(s.dminus_cumules != null && idx>0 && state.segments[idx-1]?.dminus_cumules!=null ? (Number(s.dminus_cumules)-Number(state.segments[idx-1].dminus_cumules)) : null)}</td>
                  <td>${pct(s.pente_moyenne_positive)}</td>
                  <td>${pace(s.allure_estimee_min_per_km)}</td>
                  <td><select data-seg-field="movement_mode" aria-label="Mode de deplacement du segment ${idx+1}"><option value="">auto</option><option value="run" ${s.movement_mode==='run'?'selected':''}>run</option><option value="walk" ${s.movement_mode==='walk'?'selected':''}>walk</option><option value="mixed" ${s.movement_mode==='mixed'?'selected':''}>mixed</option></select></td>
                  <td><input data-seg-field="terrain_type" aria-label="Terrain du segment ${idx+1}" type="text" value="${esc(s.terrain_type || '')}" placeholder="route/sentier..." /></td>
                  <td><select data-seg-field="difficulty" aria-label="Difficulte du segment ${idx+1}"><option value="">—</option><option value="easy" ${s.difficulty==='easy'?'selected':''}>easy</option><option value="moderate" ${s.difficulty==='moderate'?'selected':''}>moderate</option><option value="hard" ${s.difficulty==='hard'?'selected':''}>hard</option><option value="extreme" ${s.difficulty==='extreme'?'selected':''}>extreme</option></select></td>
                  <td><input data-seg-field="intensity" aria-label="Intensite du segment ${idx+1}" type="text" value="${esc(s.intensity || '')}" placeholder="Z1/Z2..." /></td>
                  <td><input data-seg-field="altitude_start_m" aria-label="Altitude depart du segment en metres ${idx+1}" type="number" step="1" value="${s.altitude_start_m ?? ''}" /></td>
                  <td><input data-seg-field="altitude_end_m" aria-label="Altitude arrivee du segment en metres ${idx+1}" type="number" step="1" value="${s.altitude_end_m ?? ''}" /></td>
                  <td><input data-seg-field="fatigue_score" aria-label="Fatigue du segment ${idx+1}" type="number" step="0.1" min="0" max="100" value="${s.fatigue_score ?? ''}" /></td>
                  <td><input data-seg-field="night_factor_applied" aria-label="Facteur de nuit du segment ${idx+1}" type="number" step="0.01" min="0" value="${s.night_factor_applied ?? ''}" /></td>
                  <td><input data-seg-field="notes" aria-label="Notes du segment ${idx+1}" type="text" value="${esc(s.notes || '')}" style="min-width:120px" /></td>
                  <td class="strategy-no-print"><span class="strategy-muted" data-seg-status="${s.id}"></span></td>
                </tr>`;
              }).join('')}
            </tbody>
          </table></div>` : '<p class="strategy-muted" style="margin-top:8px">Aucun segment persisté. Les segments seront générés automatiquement au prochain calcul.</p>'}
          <p class="strategy-muted" id="seg-editor-msg" style="margin-top:8px">${esc(state.segmentMsg || '')}</p>
        </div></div>

        <div class="card" data-course-section="strategie" style="margin-bottom:16px"><div class="card-body">
          <div class="sport-eyebrow">Segments calculés (détail moteur — scénario ${esc(scenarioLabel(selected?.scenario || state.selectedScenario))})</div>
          ${(selected?.segments||[]).length ? `
          <div style="overflow:auto;margin-top:10px"><table class="strategy-table">
            <thead><tr><th>Segment</th><th>Km cum.</th><th>D+/D-</th><th>Pente D+</th><th>Allure</th><th>Temps seg.</th><th>Arrêt</th><th>Temps cum.</th><th>ETA</th><th>Barrière</th><th>Mode</th><th>Fatigue</th><th>Nuit</th></tr></thead>
            <tbody>${selected.segments.map((s)=>`<tr>
              <td>${esc(s.name||'-')}</td><td>${s.cum_distance_km!=null ? Number(s.cum_distance_km).toFixed(2) : '-'}</td><td>${m(s.dplus_m)} / ${m(s.dminus_m)}</td><td>${pct(s.grade_up_pct)}</td><td>${pace(s.pace_min_per_km)}</td>
              <td>${minToHhmm(s.segment_total_min)}</td><td>${(s.stop_min!=null && Number(s.stop_min)>0) ? Math.round(Number(s.stop_min))+' min' : '-'}</td><td>${minToHhmm(s.cum_time_min)}</td>
              <td>${esc(fmtEtaClock(s.eta) || s.eta_hhmm_from_start || '-')}</td>
              <td>${s.barrier_margin_min == null ? '-' : `<span class="strategy-pill ${s.barrier_margin_min >= 0 ? 'ok' : 'bad'}">${s.barrier_margin_min >= 0 ? '+' : ''}${Math.round(s.barrier_margin_min)} min</span>`}</td>
              <td>${esc(s.mode||'-')}</td><td>${num(s.fatigue_factor,3)}x</td><td>${num(s.night_factor,2)}x</td>
            </tr>`).join('')}</tbody>
          </table></div>` : '<p class="strategy-muted" style="margin-top:8px">Aucun détail calculé pour le moment.</p>'}
        </div></div>

        <div class="card" data-course-section="nutrition" style="margin-bottom:16px"><div class="card-body">
          <div class="sport-eyebrow">Nutrition / hydratation</div>
          <h3 style="margin:4px 0 8px">Ravito en ravito</h3>
          ${(() => {
            const cps = [...(state.checkpoints||[])].sort((a,b)=>(Number(a.ord_idx??0)-Number(b.ord_idx??0)));
            const segments = [...(state.segments||[])].sort((a,b)=>(Number(a.ord_idx??0)-Number(b.ord_idx??0)));
            const _selScenario = (state.strategies || []).find(s => s.name === state.selectedScenario) || (state.strategies || []).find(s => s.is_selected) || (state.strategies || [])[0] || null;
            const _selIds = new Set(((_selScenario?.parameters_json?.selected_nutrition_product_ids) || []).map(x => Number(x)));
            const _allProducts = (state.nutritionProducts || []).filter(p => p && p.nom);
            const products = _selIds.size ? _allProducts.filter(p => _selIds.has(Number(p.id))) : _allProducts;
            // build ravito-to-ravito groups
            const groups = [];
            let current = null;
            for (let i=0;i<segments.length;i++) {
              const seg = segments[i];
              const destCp = cps[i+1] || null;
              const fromCp = cps[i] || null;
              const fromName = (i===0) ? (cps[0]?.nom || 'Départ') : (cps[i]?.nom || `CP ${i}`);
              const startKm = (i===0) ? 0 : (Number(fromCp?.km_cumule ?? fromCp?.km_cumules ?? 0) || 0);
              if (!current) current = { from: fromName, to: destCp?.nom || seg.name || `Point ${i+2}`, startKm, segments: [] };
              current.segments.push(seg);
              current.to = destCp?.nom || current.to;
              const isLast = i === segments.length - 1;
              const isRavito = !!destCp?.has_ravitaillement;
              if (isRavito || isLast) { groups.push(current); current = null; }
            }
            const totalCourseKm = Number(rb?.distance_km || (_selScenario?.parameters_json?.distance_km) || (cps.length ? cps[cps.length-1]?.km_cumule : 0) || 0) || 0;
            if (!groups.length) return '<p class="strategy-muted" style="margin-top:8px">Aucun segment disponible. Recalcule d\'abord.</p>';
            const suggestForNeeds = (carbsNeed, waterNeed, sodiumNeed, durMin = 0, startKm = 0, totalCourseKm = 0) => {
              if (!products.length) return { html: '<span class="strategy-muted">Aucun produit sélectionné</span>', text: '', waterMl: 0, carbsG: 0, sodiumMg: 0 };
              const byType = (t) => products.filter(p => String(p.type_produit||'').toLowerCase() === t);
              const others = products.filter(p => !['boisson','gel','solide','barre','capsule'].includes(String(p.type_produit||'').toLowerCase()));
              const picks = [];
              let carbsLeft = carbsNeed;
              const isFruitPaste = (p) => /p[âa]te.*fruit|fruit.*p[âa]te/i.test(String(p.nom||'').normalize('NFD').replace(/[\u0300-\u036f]/g,''));
              const lateLongRace = (Number(totalCourseKm) > 50) && (Number(startKm) >= 50);
              const carbProducts = products.filter(p => Number(p.glucides_g) > 0);
              let carbOrder;
              if (lateLongRace) {
                // Sortie longue >50km et segment >=50km: limiter les aliments solides (type solide), garder gels/barres/pâtes de fruits.
                const gels = byType('gel').filter(p => Number(p.glucides_g) > 0);
                const fruitPastes = carbProducts.filter(p => isFruitPaste(p) && String(p.type_produit||'').toLowerCase() !== 'boisson');
                const bars = byType('barre').filter(p => Number(p.glucides_g) > 0 && !isFruitPaste(p));
                const drinkCarbs = byType('boisson').filter(p => Number(p.glucides_g) > 0);
                const solidsOther = byType('solide').filter(p => Number(p.glucides_g) > 0 && !isFruitPaste(p));
                const othersCarb = others.filter(p => Number(p.glucides_g) > 0 && !isFruitPaste(p));
                const seen = new Set();
                carbOrder = [...gels, ...fruitPastes, ...bars, ...drinkCarbs, ...solidsOther, ...othersCarb].filter(p => {
                  const id = p.id ?? p.nom; if (seen.has(id)) return false; seen.add(id); return true;
                });
              } else {
                carbOrder = [...byType('gel'), ...byType('barre'), ...byType('solide'), ...others.filter(p=>Number(p.glucides_g)>0), ...byType('boisson').filter(p=>Number(p.glucides_g)>0)].filter(p => Number(p.glucides_g) > 0);
              }
              // mix products for diversity (round-robin)
              const carbCounts = new Map();
              let guard = 0;
              while (carbsLeft > 0 && carbOrder.length && guard < 60) {
                for (const p of carbOrder) {
                  if (carbsLeft <= 0) break;
                  const per = Number(p.glucides_g) || 0; if (per <= 0) continue;
                  carbCounts.set(p.id, (carbCounts.get(p.id) || 0) + 1);
                  carbsLeft -= per;
                  guard++;
                  if (guard >= 60) break;
                }
              }
              for (const p of carbOrder) {
                const take = carbCounts.get(p.id) || 0;
                if (take > 0) picks.push({ type: p.type_produit || 'autre', label: `${take}x ${p.nom}`, _id: p.id, _take: take });
              }
              // add selected non-carb foods for diversity (e.g. saucisson/sal?) even if they don't contribute to carb target
              const pickedIds = new Set(picks.map(p => p._id));
              for (const p of [...byType('solide'), ...byType('barre'), ...byType('gel'), ...others]) {
                if (pickedIds.has(p.id)) continue;
                const t = String(p.type_produit||'').toLowerCase();
                if (t === 'boisson' || t === 'capsule') continue;
                if (lateLongRace && !isFruitPaste(p) && t === 'solide') continue; // après 50km: limiter aliments solides (sauf pâtes de fruits) ; barres/gels OK
                picks.push({ type: p.type_produit || 'autre', label: `1x ${p.nom}`, _id: p.id, _take: 1 });
              }
              // 1) Hydratation d'abord (conditionne les boissons d'effort) => sodium prioritaire via boisson d'effort
              if (waterNeed > 0) {
                const isWater = (p) => /eau|water/i.test(String(p.nom||'')) || String(p.type_produit||'').toLowerCase() === 'eau';
                const waterProd = products.find(p => isWater(p) && Number(p.volume_ml) > 0) || { nom: 'Eau', volume_ml: 500, type_produit: 'boisson' };
                const effortDrink = byType('boisson').find(p => !isWater(p) && Number(p.volume_ml) > 0) || byType('boisson').find(p => Number(p.volume_ml) > 0 && p !== waterProd) || null;
                const waterVol = Number(waterProd.volume_ml) || 500;
                const effortVol = Number(effortDrink?.volume_ml) || waterVol;
                // Rule: cover water need with 50/50 split (water > effort when odd), but do not double-count effort drinks already added for carbs.
                const totalPortions = Math.max(1, Math.ceil(waterNeed / waterVol));
                let targetWaterQty = Math.ceil(totalPortions / 2);
                let targetDrinkQty = Math.floor(totalPortions / 2);
                if (targetWaterQty + targetDrinkQty < totalPortions) targetWaterQty = totalPortions - targetDrinkQty;
                if (!effortDrink) { targetWaterQty = Math.max(1, Math.ceil(waterNeed / waterVol)); targetDrinkQty = 0; }
                if (targetDrinkQty > targetWaterQty) { const t = targetDrinkQty; targetDrinkQty = targetWaterQty; targetWaterQty = t; }
                const alreadyEffortQty = effortDrink ? picks.filter(pk => pk._id === effortDrink.id).reduce((a,pk)=>a+(Number(pk._take)||0),0) : 0;
                let drinkQty = Math.max(targetDrinkQty, alreadyEffortQty);
                const effortMl = effortDrink ? drinkQty * (Number(effortDrink.volume_ml) || waterVol) : 0;
                const waterMlNeeded = Math.max(0, waterNeed - effortMl);
                let waterQty = waterMlNeeded > 0 ? Math.ceil(waterMlNeeded / waterVol) : 0;
                if (!effortDrink) { waterQty = Math.max(1, Math.ceil(waterNeed / waterVol)); drinkQty = 0; }
                if (waterQty > 0) picks.push({ type: 'boisson', label: `${waterQty}x ${waterProd.nom}`, _id: waterProd.id || '__water__', _take: waterQty, _volMl: (Number(waterProd.volume_ml)||waterVol), _carbsG: Number(waterProd.glucides_g)||0, _sodiumMg: Number(waterProd.sodium_mg)||0 });
                if (drinkQty > 0 && effortDrink) {
                  const existing = picks.find(pk => pk._id === effortDrink.id);
                  if (existing) {
                    existing._take = Math.max(Number(existing._take)||0, drinkQty);
                    existing.label = `${existing._take}x ${effortDrink.nom}`;
                    existing._volMl = Number(effortDrink.volume_ml)||existing._volMl||0;
                    existing._carbsG = Number(effortDrink.glucides_g)||0;
                    existing._sodiumMg = Number(effortDrink.sodium_mg)||0;
                  } else if (Number(effortDrink.volume_ml) > 0) {
                    picks.push({ type: 'boisson', label: `${drinkQty}x ${effortDrink.nom}`, _id: effortDrink.id, _take: drinkQty, _volMl: Number(effortDrink.volume_ml)||0, _carbsG: Number(effortDrink.glucides_g)||0, _sodiumMg: Number(effortDrink.sodium_mg)||0 });
                  } else {
                    picks.push({ type: 'boisson', label: `${Math.round(drinkQty * effortVol)} ml boisson d'effort`, _id: '__effort__', _take: drinkQty, _volMl: effortVol, _carbsG: Number(effortDrink.carbs_g)||0, _sodiumMg: Number(effortDrink.sodium_mg)||0 });
                  }
                } else if (drinkQty > 0 && !effortDrink) {
                  picks.push({ type: 'boisson', label: `${Math.round(drinkQty * effortVol)} ml boisson d'effort`, _id: '__effort__', _take: drinkQty, _volMl: effortVol, _carbsG: 0, _sodiumMg: 0 });
                }
              }

              // 2) Sodium restant après aliments + boissons d'effort => capsules (max 4/h de course)
              let sodiumLeft = sodiumNeed - picks.reduce((acc,pk)=>{ const prod=products.find(pp=>pp.id===pk._id); return acc + ((prod?Number(prod.sodium_mg)||0:0) * (Number(pk._take)||0)); },0);
              const caps = byType('capsule').filter(p => Number(p.sodium_mg) > 0);
              const capCounts = new Map();
              const maxCapsTotal = Math.max(0, Math.ceil(4 * ((Number(durMin) || 0) / 60)));
              let capsUsed = 0;
              guard = 0;
              while (sodiumLeft > 0 && caps.length && guard < 40 && capsUsed < maxCapsTotal) {
                for (const p of caps) {
                  if (sodiumLeft <= 0 || capsUsed >= maxCapsTotal) break;
                  const per = Number(p.sodium_mg) || 0; if (per <= 0) continue;
                  capCounts.set(p.id, (capCounts.get(p.id) || 0) + 1);
                  sodiumLeft -= per;
                  capsUsed += 1;
                  guard++;
                  if (guard >= 40) break;
                }
              }
              for (const p of caps) {
                const take = capCounts.get(p.id) || 0;
                if (take > 0) picks.push({ type: 'capsule', label: `${take}x ${p.nom}`, _id: p.id, _take: take });
              }

              // 3) Si sodium encore insuffisant, compléter avec autres aliments apportant du sodium
              sodiumLeft = sodiumNeed - picks.reduce((acc,pk)=>{ const prod=products.find(pp=>pp.id===pk._id); return acc + ((prod?Number(prod.sodium_mg)||0:0) * (Number(pk._take)||0)); },0);
              if (sodiumLeft > 0) {
                const sodiumFoods = products.filter(p => {
                  const t = String(p.type_produit||'').toLowerCase();
                  if (t === 'capsule' || t === 'boisson') return false;
                  return (Number(p.sodium_mg) || 0) > 0;
                }).sort((a,b)=>(Number(b.sodium_mg)||0)-(Number(a.sodium_mg)||0));
                guard = 0;
                while (sodiumLeft > 0 && sodiumFoods.length && guard < 40) {
                  for (const p of sodiumFoods) {
                    if (sodiumLeft <= 0) break;
                    const per = Number(p.sodium_mg) || 0; if (per <= 0) continue;
                    const existing = picks.find(pk => pk._id === p.id);
                    if (existing) { existing._take = (Number(existing._take)||0) + 1; existing.label = `${existing._take}x ${p.nom}`; }
                    else picks.push({ type: p.type_produit || 'autre', label: `1x ${p.nom}`, _id: p.id, _take: 1 });
                    sodiumLeft -= per;
                    guard++;
                    if (guard >= 40) break;
                  }
                }
              }
              if (!picks.length) return { html: '<span class="strategy-muted">-</span>', text: '', waterMl: 0, carbsG: 0, sodiumMg: 0 };
              const order = ['gel','barre','solide','boisson','capsule','autre'];
              const groupsByType = {};
              for (const pk of picks) { const k=(pk.type||'autre').toLowerCase(); (groupsByType[k]=groupsByType[k]||[]).push(pk.label); }
              const labelType = {gel:'Gels', barre:'Barres', solide:'Solide', boisson:'Boisson', capsule:'Capsules', autre:'Autres'};
              const lines = order.filter(k=>groupsByType[k]).map(k=>`<div><strong>${labelType[k]||esc(k)}:</strong> ${groupsByType[k].map(esc).join(', ')}</div>`);
              for (const k of Object.keys(groupsByType)) { if (!order.includes(k)) lines.push(`<div><strong>${esc(k)}:</strong> ${groupsByType[k].map(esc).join(', ')}</div>`); }
              // totals from picks
              let totalWaterMl = 0, totalCarbsG = 0, totalSodiumMg = 0;
              for (const pk of picks) {
                const qty = Number(pk._take) || 0;
                const prod = pk._id && pk._id !== '__water__' && pk._id !== '__effort__' ? products.find(pp => pp.id === pk._id) : null;
                const vol = (pk._volMl != null ? Number(pk._volMl) : (Number(prod?.volume_ml) || 0));
                const carbs = (pk._carbsG != null ? Number(pk._carbsG) : (Number(prod?.glucides_g) || 0));
                const sodium = (pk._sodiumMg != null ? Number(pk._sodiumMg) : (Number(prod?.sodium_mg) || 0));
                totalWaterMl += vol * qty;
                totalCarbsG += carbs * qty;
                totalSodiumMg += sodium * qty;
              }
              const text = order.filter(k=>groupsByType[k]).map(k=>`${labelType[k]||k}: ${groupsByType[k].join(', ')}`).concat(Object.keys(groupsByType).filter(k=>!order.includes(k)).map(k=>`${k}: ${groupsByType[k].join(', ')}`)).join('\n');
              return { html: `<div style="font-size:12px;line-height:1.6">${lines.join('')}</div>`, text, waterMl: Math.round(totalWaterMl), carbsG: Math.round(totalCarbsG), sodiumMg: Math.round(totalSodiumMg) };
            };
            return `
            <div style="overflow:auto;margin-top:10px"><table class="strategy-table">
              <thead><tr><th>Tronçon</th><th>Durée est.</th><th>Eau (ml)</th><th>Glucides (g)</th><th>Sodium (mg)</th><th>Aliments à emporter (suggestion)</th></tr></thead>
              ${Number(totalCourseKm) > 50 ? `<caption style="caption-side:bottom;text-align:left;padding:8px 0 0"><span class="strategy-muted" style="font-size:12px">Sortie longue (&gt;50 km) : à partir du 50e km, la suggestion limite les aliments solides (sauf pâtes de fruits) et privilégie gels, barres, pâtes de fruits et boissons glucidiques.</span></caption>` : ''}
              <tbody>
                ${groups.map(g => {
                  let durMin=0, water=0, carbs=0, sodium=0;
                  for (const seg of g.segments) {
                    const n = (state.nutrition || []).find(x => Number(x.segment_id) === Number(seg.id)) || {};
                    const d = Number(n.duree_estimee_min ?? seg.duree_totale_min ?? 0) || 0;
                    durMin += d;
                    water += Number(n.eau_ml ?? ((Number(n.target_water_ml_per_h)||0) * d/60)) || 0;
                    carbs += Number(n.glucides_g ?? ((Number(n.target_carbs_g_per_h)||0) * d/60)) || 0;
                    sodium += Number(n.sodium_mg ?? ((Number(n.target_sodium_mg_per_h)||0) * d/60)) || 0;
                  }
                  const sg = suggestForNeeds(carbs, water, sodium, durMin, g.startKm||0, totalCourseKm);
                  const gKey = `${gi}__${String(g.from||'').slice(0,30)}__${String(g.to||'').slice(0,30)}`;
                  const ovMap = (state._nutSugOverrides || {});
                  const hasOverride = Object.prototype.hasOwnProperty.call(ovMap, gKey);
                  const shownText = hasOverride ? String(ovMap[gKey] ?? '') : (sg.text || '');
                  const suggVal = (v, unit) => `<div style="font-size:11px;color:#0f766e;margin-top:2px">Suggestion: <span data-sug-val-${unit}>${Math.round(v||0)}</span> ${unit}</div>`;
                  const segIds = g.segments.map(s=>Number(s.id)).filter(Boolean).join(',');
                  return `<tr data-sug-row="${esc(gKey)}" data-sug-startkm="${Number(g.startKm||0)}" data-sug-segids="${esc(segIds)}" data-sug-gi="${gi}">
                    <td><strong>${esc(g.from)} → ${esc(g.to)}</strong></td>
                    <td data-sug-dur="${Math.round(durMin)}">${Math.round(durMin)} min</td>
                    <td><div><span data-sug-planned-water="${Math.round(water)}">${Math.round(water)}</span> ml</div><div style="font-size:11px;color:#0f766e;margin-top:2px">Suggestion: <span data-sug-suggested-water>${Math.round(sg.waterMl||0)}</span> ml</div></td>
                    <td><div><span data-sug-planned-carbs="${Math.round(carbs)}">${Math.round(carbs)}</span> g</div><div style="font-size:11px;color:#0f766e;margin-top:2px">Suggestion: <span data-sug-suggested-carbs>${Math.round(sg.carbsG||0)}</span> g</div></td>
                    <td><div><span data-sug-planned-sodium="${Math.round(sodium)}">${Math.round(sodium)}</span> mg</div><div style="font-size:11px;color:#0f766e;margin-top:2px">Suggestion: <span data-sug-suggested-sodium>${Math.round(sg.sodiumMg||0)}</span> mg</div></td>
                    <td>
                      <div style="font-size:11px;color:#64748b;margin-bottom:4px">${hasOverride ? 'Suggestion modifiée (éditable)' : 'Suggestion (éditable)'}${hasOverride ? ` <button type="button" class="btn btn-secondary btn-sm" data-sug-reset="${esc(gKey)}" style="padding:0 6px;font-size:10px">Réinitialiser</button>` : ''}</div>
                      <textarea data-sug-edit="${esc(gKey)}" data-sug-auto="${esc(sg.text || '')}" rows="3" style="width:100%;min-width:220px;font-size:12px;line-height:1.4;padding:6px;border:1px solid #cbd5e1;border-radius:6px;resize:vertical">${esc(shownText)}</textarea>
                      <div class="strategy-muted" data-sug-status="${esc(gKey)}" style="font-size:11px;min-height:1.1em;margin-top:2px"></div>
                    </td>
                  </tr>`;
                }).join('')}
              </tbody>
            </table></div>

            <details open style="margin-top:14px">
              <summary class="strategy-muted" style="cursor:pointer;user-select:none">Détail par segment (édition)</summary>
              <div style="overflow:auto;margin-top:10px"><table class="strategy-table strategy-editor">
                <thead><tr><th>Segment</th><th>Durée est. (min)</th><th>Eau (ml)</th><th>Glucides (g)</th><th>Sodium (mg)</th><th class="strategy-no-print">Action</th></tr></thead>
                <tbody>
                  ${state.segments.map((s) => {
                    const n = (state.nutrition || []).find(x => Number(x.segment_id) === Number(s.id)) || {};
                    return `<tr data-nut-row="${s.id}" data-nut-id="${n.id || ''}">
                      <td>${esc(s.name || `Segment ${s.id}`)}</td>
                      <td><input data-nut-field="duree_estimee_min" aria-label="Duree estimee segment en minutes ${s.id}" type="number" step="1" value="${n.duree_estimee_min ?? (s.duree_totale_min != null ? Math.round(Number(s.duree_totale_min)) : '')}" /></td>
                      <td><input data-nut-field="eau_ml" aria-label="Eau prevue segment en millilitres ${s.id}" type="number" step="10" value="${n.eau_ml ?? ''}" /></td>
                      <td><input data-nut-field="glucides_g" aria-label="Glucides prevus segment en grammes ${s.id}" type="number" step="1" value="${n.glucides_g ?? ''}" /></td>
                      <td>
                        <input data-nut-field="sodium_mg" aria-label="Sodium prevu segment en milligrammes ${s.id}" type="number" step="10" value="${n.sodium_mg ?? ''}" />
                        <input type="hidden" data-nut-field="target_water_ml_per_h" value="${n.target_water_ml_per_h ?? ''}" />
                        <input type="hidden" data-nut-field="target_carbs_g_per_h" value="${n.target_carbs_g_per_h ?? ''}" />
                        <input type="hidden" data-nut-field="target_sodium_mg_per_h" value="${n.target_sodium_mg_per_h ?? ''}" />
                        <input type="hidden" data-nut-field="produits_recommandes" value="${esc(n.produits_recommandes || n.quantites_emporter || '')}" />
                      </td>
                      <td class="strategy-no-print"><button type="button" class="btn btn-secondary btn-sm" data-nut-save="${s.id}">Enregistrer</button></td>
                    </tr>`;
                  }).join('')}
                </tbody>
              </table></div>
            </details>`;
          })()}
          <p class="strategy-muted" id="nut-editor-msg" style="margin-top:8px">${esc(state.nutritionMsg || '')}</p>
          ${nutrition ? `
          <div style="margin-top:10px;font-size:13px;line-height:1.7">
            <div><strong>Référence globale (${esc(scenarioLabel(state.selectedScenario))} · durée totale ${num(nutrition.hours,2)} h) :</strong></div>
            <div>Eau : ${num(nutrition.water_ml,0)} ml (${num((nutrition.water_ml||0)/(nutrition.hours||1),0)} ml/h) · Glucides : ${num(nutrition.carbs_g,0)} g (${num((nutrition.carbs_g||0)/(nutrition.hours||1),0)} g/h) · Sodium (réf.) : ${num(nutrition.sodium_g,2)} g (${num((nutrition.sodium_g||0)/(nutrition.hours||1),2)} g/h)</div>
          </div>` : ''}
        </div></div>
        <div class="card" data-course-section="nutrition_analyse" style="margin-bottom:16px"><div class="card-body">
          ${(() => {
            const cps = [...(state.checkpoints||[])].sort((a,b)=>(Number(a.ord_idx??0)-Number(b.ord_idx??0)));
            const segments = [...(state.segments||[])].sort((a,b)=>(Number(a.ord_idx??0)-Number(b.ord_idx??0)));
            const _selScenario = (state.strategies || []).find(s => s.name === state.selectedScenario) || (state.strategies || []).find(s => s.is_selected) || (state.strategies || [])[0] || null;
            const _selIds = new Set(((_selScenario?.parameters_json?.selected_nutrition_product_ids) || []).map(x => Number(x)));
            const _allProducts = (state.nutritionProducts || []).filter(p => p && p.nom);
            const products = _selIds.size ? _allProducts.filter(p => _selIds.has(Number(p.id))) : _allProducts;
            const groups = [];
            let current = null;
            for (let i=0;i<segments.length;i++) {
              const seg = segments[i];
              const destCp = cps[i+1] || null;
              const fromCp = cps[i] || null;
              const fromName = (i===0) ? (cps[0]?.nom || 'Départ') : (cps[i]?.nom || `CP ${i}`);
              const startKm = (i===0) ? 0 : (Number(fromCp?.km_cumule ?? fromCp?.km_cumules ?? 0) || 0);
              if (!current) current = { from: fromName, to: destCp?.nom || seg.name || `Point ${i+2}`, startKm, segments: [] };
              current.segments.push(seg);
              current.to = destCp?.nom || current.to;
              const isLast = i === segments.length - 1;
              const isRavito = !!destCp?.has_ravitaillement;
              if (isRavito || isLast) { groups.push(current); current = null; }
            }
            const totalCourseKm = Number(rb?.distance_km || (_selScenario?.parameters_json?.distance_km) || (cps.length ? cps[cps.length-1]?.km_cumule : 0) || 0) || 0;
            const typeLabel = {gel:'Gels', barre:'Barres', solide:'Solide', boisson:'Boisson', capsule:'Capsules', autre:'Autres'};
            const typeOrder = ['boisson','gel','barre','solide','capsule','autre'];
            const groupedProducts = {};
            for (const p of products) { const k=(String(p.type_produit||'autre').toLowerCase()); (groupedProducts[k]=groupedProducts[k]||[]).push(p); }
            const typeKeys = [...typeOrder.filter(k=>groupedProducts[k]), ...Object.keys(groupedProducts).filter(k=>!typeOrder.includes(k))];

            const suggestQtyForGroup = (carbsNeed, waterNeed, sodiumNeed, durMin = 0, startKm = 0, totalCourseKm = 0) => {
              const out = new Map();
              if (!products.length) return out;
              const byType = (t) => products.filter(p => String(p.type_produit||'').toLowerCase() === t);
              const others = products.filter(p => !['boisson','gel','solide','barre','capsule'].includes(String(p.type_produit||'').toLowerCase()));
              let carbsLeft = carbsNeed;
              const isFruitPaste = (p) => /p[âa]te.*fruit|fruit.*p[âa]te/i.test(String(p.nom||'').normalize('NFD').replace(/[\u0300-\u036f]/g,''));
              const lateLongRace = (Number(totalCourseKm) > 50) && (Number(startKm) >= 50);
              const carbProducts = products.filter(p => Number(p.glucides_g) > 0);
              let carbOrder;
              if (lateLongRace) {
                // Sortie longue >50km et segment >=50km: limiter les aliments solides (type solide), garder gels/barres/pâtes de fruits.
                const gels = byType('gel').filter(p => Number(p.glucides_g) > 0);
                const fruitPastes = carbProducts.filter(p => isFruitPaste(p) && String(p.type_produit||'').toLowerCase() !== 'boisson');
                const bars = byType('barre').filter(p => Number(p.glucides_g) > 0 && !isFruitPaste(p));
                const drinkCarbs = byType('boisson').filter(p => Number(p.glucides_g) > 0);
                const solidsOther = byType('solide').filter(p => Number(p.glucides_g) > 0 && !isFruitPaste(p));
                const othersCarb = others.filter(p => Number(p.glucides_g) > 0 && !isFruitPaste(p));
                const seen = new Set();
                carbOrder = [...gels, ...fruitPastes, ...bars, ...drinkCarbs, ...solidsOther, ...othersCarb].filter(p => {
                  const id = p.id ?? p.nom; if (seen.has(id)) return false; seen.add(id); return true;
                });
              } else {
                carbOrder = [...byType('gel'), ...byType('barre'), ...byType('solide'), ...others.filter(p=>Number(p.glucides_g)>0), ...byType('boisson').filter(p=>Number(p.glucides_g)>0)].filter(p => Number(p.glucides_g) > 0);
              }
              let guard = 0;
              while (carbsLeft > 0 && carbOrder.length && guard < 60) {
                for (const p of carbOrder) {
                  if (carbsLeft <= 0) break;
                  const per = Number(p.glucides_g) || 0; if (per <= 0) continue;
                  out.set(p.id, (out.get(p.id) || 0) + 1);
                  carbsLeft -= per; guard++; if (guard >= 60) break;
                }
              }
              for (const p of [...byType('solide'), ...byType('barre'), ...byType('gel'), ...others]) {
                const t = String(p.type_produit||'').toLowerCase();
                if (t === 'boisson' || t === 'capsule') continue;
                if (lateLongRace && !isFruitPaste(p) && t === 'solide') continue; // après 50km: limiter aliments solides (sauf pâtes de fruits) ; barres/gels OK
                if (!out.has(p.id)) out.set(p.id, 1);
              }
              // 1) Hydratation d'abord (conditionne les boissons d'effort) => sodium prioritaire via boisson d'effort
              if (waterNeed > 0) {
                const isWater = (p) => /eau|water/i.test(String(p.nom||'')) || String(p.type_produit||'').toLowerCase() === 'eau';
                const waterProd = products.find(p => isWater(p) && Number(p.volume_ml) > 0) || { id: '__water__', nom: 'Eau', volume_ml: 500 };
                const effortDrink = byType('boisson').find(p => !isWater(p) && Number(p.volume_ml) > 0) || byType('boisson').find(p => Number(p.volume_ml) > 0 && p.id !== waterProd.id) || null;
                const waterVol = Number(waterProd.volume_ml) || 500;
                // Rule: cover water need with 50/50 split (water > effort when odd), but do not double-count effort drinks already added for carbs.
                const totalPortions = Math.max(1, Math.ceil(waterNeed / waterVol));
                let targetWaterQty = Math.ceil(totalPortions / 2);
                let targetDrinkQty = Math.floor(totalPortions / 2);
                if (targetWaterQty + targetDrinkQty < totalPortions) targetWaterQty = totalPortions - targetDrinkQty;
                if (!effortDrink) { targetWaterQty = Math.max(1, Math.ceil(waterNeed / waterVol)); targetDrinkQty = 0; }
                if (targetDrinkQty > targetWaterQty) { const t = targetDrinkQty; targetDrinkQty = targetWaterQty; targetWaterQty = t; }
                const alreadyEffortQty = effortDrink ? (out.get(effortDrink.id) || 0) : 0;
                let drinkQty = Math.max(targetDrinkQty, alreadyEffortQty);
                const effortMl = effortDrink ? drinkQty * (Number(effortDrink.volume_ml) || waterVol) : 0;
                const waterMlNeeded = Math.max(0, waterNeed - effortMl);
                let waterQty = waterMlNeeded > 0 ? Math.ceil(waterMlNeeded / waterVol) : 0;
                if (!effortDrink) { waterQty = Math.max(1, Math.ceil(waterNeed / waterVol)); drinkQty = 0; }
                if (waterProd.id !== '__water__' && waterQty > 0) out.set(waterProd.id, (out.get(waterProd.id) || 0) + waterQty);
                if (drinkQty > 0 && effortDrink) out.set(effortDrink.id, Math.max(out.get(effortDrink.id) || 0, drinkQty));
              }

              // 2) Sodium restant après aliments + boissons d'effort => capsules (max 4/h de course)
              let sodiumLeft = sodiumNeed - Array.from(out.entries()).reduce((acc,[id,qty])=>{ const prod=products.find(pp=>pp.id===id); return acc + ((prod?Number(prod.sodium_mg)||0:0)*qty); },0);
              const caps = byType('capsule').filter(p => Number(p.sodium_mg) > 0);
              const maxCapsTotal = Math.max(0, Math.ceil(4 * ((Number(durMin) || 0) / 60)));
              let capsUsed = 0;
              let guard2 = 0;
              while (sodiumLeft > 0 && caps.length && guard2 < 40 && capsUsed < maxCapsTotal) {
                for (const p of caps) {
                  if (sodiumLeft <= 0 || capsUsed >= maxCapsTotal) break;
                  const per = Number(p.sodium_mg) || 0; if (per <= 0) continue;
                  out.set(p.id, (out.get(p.id) || 0) + 1);
                  sodiumLeft -= per; capsUsed += 1; guard2++;
                  if (guard2 >= 40) break;
                }
              }

              // 3) Si sodium encore insuffisant, compléter avec autres aliments apportant du sodium
              sodiumLeft = sodiumNeed - Array.from(out.entries()).reduce((acc,[id,qty])=>{ const prod=products.find(pp=>pp.id===id); return acc + ((prod?Number(prod.sodium_mg)||0:0)*qty); },0);
              if (sodiumLeft > 0) {
                const sodiumFoods = products.filter(p => {
                  const t = String(p.type_produit||'').toLowerCase();
                  if (t === 'capsule' || t === 'boisson') return false;
                  return (Number(p.sodium_mg) || 0) > 0;
                }).sort((a,b)=>(Number(b.sodium_mg)||0)-(Number(a.sodium_mg)||0));
                guard2 = 0;
                while (sodiumLeft > 0 && sodiumFoods.length && guard2 < 40) {
                  for (const p of sodiumFoods) {
                    if (sodiumLeft <= 0) break;
                    const per = Number(p.sodium_mg) || 0; if (per <= 0) continue;
                    out.set(p.id, (out.get(p.id) || 0) + 1);
                    sodiumLeft -= per; guard2++;
                    if (guard2 >= 40) break;
                  }
                }
              }
              return out;
            };

            const groupData = groups.map((g, gi) => {
              const repSeg = g.segments[g.segments.length - 1];
              const repNut = (state.nutrition || []).find(x => Number(x.segment_id) === Number(repSeg.id)) || {};
              const actual = (repNut.actual_plan_json && typeof repNut.actual_plan_json === 'object') ? repNut.actual_plan_json : {};
              const items = (actual.items && typeof actual.items === 'object') ? actual.items : {};
              const hasLegacy = !actual.items && (actual.eau_ml != null || actual.glucides_g != null || actual.sodium_mg != null);
              const entered = Object.keys(items).length > 0 || hasLegacy; // non renseign? si aucun aliment saisi
              let water=0, carbs=0, sodium=0, durMin=0;
              for (const seg of g.segments) {
                const n = (state.nutrition || []).find(x => Number(x.segment_id) === Number(seg.id)) || {};
                const d = Number(n.duree_estimee_min ?? seg.duree_totale_min ?? 0) || 0;
                durMin += d;
                water += Number(n.eau_ml ?? ((Number(n.target_water_ml_per_h)||0) * d/60)) || 0;
                carbs += Number(n.glucides_g ?? ((Number(n.target_carbs_g_per_h)||0) * d/60)) || 0;
                sodium += Number(n.sodium_mg ?? ((Number(n.target_sodium_mg_per_h)||0) * d/60)) || 0;
              }
              const plannedQty = suggestQtyForGroup(carbs, water, sodium, durMin, g.startKm||0, totalCourseKm);
              let actualWater=0, actualCarbs=0, actualSodium=0;
              if (hasLegacy && Object.keys(items).length === 0) {
                actualWater = Number(actual.eau_ml) || 0;
                actualCarbs = Number(actual.glucides_g) || 0;
                actualSodium = Number(actual.sodium_mg) || 0;
              } else {
                for (const p of products) {
                  const hasKey = Object.prototype.hasOwnProperty.call(items, String(p.id)) || Object.prototype.hasOwnProperty.call(items, p.id);
                  if (!hasKey) continue;
                  const qty = Math.max(0, Number(items[String(p.id)] ?? items[p.id] ?? 0) || 0);
                  const pType = String(p.type_produit || '').toLowerCase();
                  const isDrink = pType === 'boisson' || pType === 'eau' || /eau|water/i.test(String(p.nom||''));
                  if (isDrink) actualWater += qty * (Number(p.volume_ml) || 0);
                  actualCarbs += qty * (Number(p.glucides_g) || 0);
                  actualSodium += qty * (Number(p.sodium_mg) || 0);
                }
              }
              return { gi, g, repSeg, repNut, actual, items, entered, water, carbs, sodium, durMin, plannedQty, actualWater, actualCarbs, actualSodium };
            });

            const enteredGroups = groupData.filter(g => g.entered);
            const missingCount = groupData.length - enteredGroups.length;
            const sum = (arr, k) => arr.reduce((a,b)=>a + (Number(b[k])||0), 0);
            const planGroups = (enteredGroups.length > 0 && enteredGroups.length < groupData.length) ? enteredGroups : groupData;
            const totals = {
              waterPlan: sum(planGroups, 'water'), waterReal: sum(enteredGroups, 'actualWater'),
              carbsPlan: sum(planGroups, 'carbs'), carbsReal: sum(enteredGroups, 'actualCarbs'),
              sodiumPlan: sum(planGroups, 'sodium'), sodiumReal: sum(enteredGroups, 'actualSodium'),
              waterPlanAll: sum(groupData, 'water'), carbsPlanAll: sum(groupData, 'carbs'), sodiumPlanAll: sum(groupData, 'sodium'),
            };
            const pct = (real, plan) => plan > 0 ? ((real/plan)*100) : null;
            const gapPct = (real, plan) => plan > 0 ? (((real-plan)/plan)*100) : null;
            const fmtSigned = (v, digits=0) => { if (v==null || !isFinite(v)) return '-'; const s=v>0?'+':''; return s + (digits?Number(v).toFixed(digits):String(Math.round(v))); };
            const statusColor = (gp) => { if (gp==null) return '#94a3b8'; const a=Math.abs(gp); if (a<=10) return '#16a34a'; if (a<=25) return '#d97706'; return '#dc2626'; };
            const statusBg = (gp) => { if (gp==null) return '#f1f5f9'; const a=Math.abs(gp); if (a<=10) return '#dcfce7'; if (a<=25) return '#fef3c7'; return '#fee2e2'; };
            const statusLabel = (gp) => { if (gp==null) return 'Non renseigné'; const a=Math.abs(gp); if (a<=10) return 'Proche'; if (a<=25) return 'À surveiller'; return 'Écart important'; };
            const roadbookCompleted = !isFutureCourse;
            const completionLabel = roadbookCompleted ? 'Course termin?e' : 'Course ? venir';
            const goalDate = state.roadbook?.goal_date || state.roadbook?.date || state.roadbook?.race_date || '';

            const syntheseHtml = () => {
              const cards = [
                { key:'Eau', plan: totals.waterPlan/1000, real: totals.waterReal/1000, unit:'L', digits:2, rawPlan: totals.waterPlan, rawReal: totals.waterReal, rawUnit:'ml' },
                { key:'Glucides', plan: totals.carbsPlan, real: totals.carbsReal, unit:'g', digits:0, rawPlan: totals.carbsPlan, rawReal: totals.carbsReal, rawUnit:'g' },
                { key:'Sodium', plan: totals.sodiumPlan/1000, real: totals.sodiumReal/1000, unit:'g', digits:2, rawPlan: totals.sodiumPlan, rawReal: totals.sodiumReal, rawUnit:'mg', displayPlan: totals.sodiumPlan, displayReal: totals.sodiumReal, displayUnit:'mg' },
              ];
              const summaryCards = cards.map(c => {
                const p = gapPct(c.rawReal, c.rawPlan);
                const color = statusColor(p);
                const bg = statusBg(p);
                const realDisplay = c.displayReal != null ? `${Math.round(c.displayReal)} ${c.displayUnit}` : `${num(c.real,c.digits)} ${c.unit}`;
                const planDisplay = c.displayPlan != null ? `${Math.round(c.displayPlan)} ${c.displayUnit}` : `${num(c.plan,c.digits)} ${c.unit}`;
                const gapDisplay = c.displayReal != null ? `${fmtSigned(c.displayReal - c.displayPlan,0)} ${c.displayUnit}` : `${fmtSigned(c.real-c.plan, c.digits)} ${c.unit}`;
                return `<div style="background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:16px;min-width:220px;flex:1">
                  <div style="font-size:12px;color:#64748b;font-weight:700;text-transform:uppercase;letter-spacing:.04em">${esc(c.key)}</div>
                  <div style="font-size:28px;font-weight:800;color:#0f172a;margin-top:6px">${realDisplay}</div>
                  <div style="font-size:13px;color:#475569;margin-top:4px">Prévu : ${planDisplay}</div>
                  <div style="margin-top:10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                    <span style="background:${bg};color:${color};padding:3px 10px;border-radius:999px;font-size:12px;font-weight:700">${statusLabel(p)}</span>
                    <span style="font-size:12px;color:#475569">Écart : ${gapDisplay}${p!=null?` (${fmtSigned(p,1)} %)`:''}</span>
                  </div>
                </div>`;
              }).join('');

              const bar = (label, real, plan, unit) => {
                const p = pct(real, plan);
                const gp = gapPct(real, plan);
                const color = statusColor(gp);
                const width = p==null ? 0 : Math.max(0, Math.min(140, p));
                const marker = 100;
                return `<div style="margin-top:14px">
                  <div style="display:flex;justify-content:space-between;gap:8px;font-size:13px;margin-bottom:6px"><strong>${esc(label)}</strong><span style="color:#475569">${Math.round(real)} / ${Math.round(plan)} ${unit} (${p!=null?Math.round(p)+'%':'-'})</span></div>
                  <div style="position:relative;height:14px;background:#e2e8f0;border-radius:999px;overflow:hidden">
                    <div style="position:absolute;left:0;top:0;bottom:0;width:${Math.min(width,100)}%;background:${color};border-radius:999px"></div>
                    ${p>100?`<div style="position:absolute;left:100%;top:0;bottom:0;width:${Math.min(width-100,40)}%;background:${color};opacity:.35"></div>`:''}
                    <div style="position:absolute;left:${marker}%;top:-2px;bottom:-2px;width:2px;background:#0f172a;opacity:.35" title="Objectif"></div>
                  </div>
                </div>`;
              };

              const rows = groupData.map((d) => {
                const wgp = gapPct(d.actualWater, d.water);
                const cgp = gapPct(d.actualCarbs, d.carbs);
                const sgp = gapPct(d.actualSodium, d.sodium);
                const badge = (gp) => `<span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:${statusBg(gp)};color:${statusColor(gp)}">${statusLabel(gp)}</span>`;
                const detailOpen = !!state.nutActualDetail[d.gi];
                return `<tr style="background:${d.entered?'#fff':'#fafafa'}">
                  <td><strong>${esc(d.g.from)} → ${esc(d.g.to)}</strong>${!d.entered?'<div style="font-size:11px;color:#b45309">Non renseigné</div>':''}</td>
                  <td>${Math.round(d.actualWater)} / ${Math.round(d.water)} ml<div style="font-size:11px;color:${statusColor(wgp)}">${fmtSigned(wgp,1)}%</div></td>
                  <td>${Math.round(d.actualCarbs)} / ${Math.round(d.carbs)} g<div style="font-size:11px;color:${statusColor(cgp)}">${fmtSigned(cgp,1)}%</div></td>
                  <td>${Math.round(d.actualSodium)} / ${Math.round(d.sodium)} mg<div style="font-size:11px;color:${statusColor(sgp)}">${fmtSigned(sgp,1)}%</div></td>
                  <td>${badge(wgp)}</td>
                  <td><button type="button" class="btn btn-secondary btn-sm" data-nut-detail="${d.gi}">${detailOpen?'Masquer':'Voir détail'}</button></td>
                </tr>${detailOpen ? `<tr><td colspan="6" style="background:#f8fafc;padding:10px">${ravitaillementGroupHtml(d)}</td></tr>` : ''}`;
              }).join('');

              const takeaways = [];
              if (missingCount > 0) takeaways.push(`${missingCount} tronçon(s) non renseigné(s) : totaux réels calculés sur les tronçons saisis uniquement.`);
              const gWater = gapPct(totals.waterReal, sum(enteredGroups,'water'));
              const gCarbs = gapPct(totals.carbsReal, sum(enteredGroups,'carbs'));
              const gSodium = gapPct(totals.sodiumReal, sum(enteredGroups,'sodium'));
              if (gWater!=null && Math.abs(gWater)>10) takeaways.push(`Hydratation : ${totals.waterReal < sum(enteredGroups,'water') ? 'en dessous' : 'au-dessus'} du prévu sur les tronçons saisis (${fmtSigned(gWater,1)} %, ${fmtSigned(totals.waterReal-sum(enteredGroups,'water'),0)} ml).`);
              if (gCarbs!=null && Math.abs(gCarbs)>10) takeaways.push(`Glucides : ${totals.carbsReal < sum(enteredGroups,'carbs') ? 'en dessous' : 'au-dessus'} du prévu (${fmtSigned(gCarbs,1)} %, ${fmtSigned(totals.carbsReal-sum(enteredGroups,'carbs'),0)} g).`);
              if (gSodium!=null && Math.abs(gSodium)>10) takeaways.push(`Sodium : ${totals.sodiumReal < sum(enteredGroups,'sodium') ? 'en dessous' : 'au-dessus'} du prévu (${fmtSigned(gSodium,1)} %, ${fmtSigned(totals.sodiumReal-sum(enteredGroups,'sodium'),0)} mg).`);
              // Pertinent insights (ex-enseignements) — compare on entered groups only
              if (enteredGroups.length) {
                const worst = [...enteredGroups].map(d => ({ d, score: Math.abs(gapPct(d.actualCarbs,d.carbs)||0) + Math.abs(gapPct(d.actualWater,d.water)||0) + Math.abs(gapPct(d.actualSodium,d.sodium)||0) })).sort((a,b)=>b.score-a.score)[0];
                if (worst && worst.score > 30) takeaways.push(`Plus gros écart cumulé : ${worst.d.g.from} → ${worst.d.g.to}.`);
                const prodStats = products.map(p => {
                  let planned=0, real=0;
                  for (const d of enteredGroups) { planned += Number(d.plannedQty.get(p.id)||0); const hasKey = Object.prototype.hasOwnProperty.call(d.items, String(p.id)) || Object.prototype.hasOwnProperty.call(d.items, p.id); if (hasKey) real += Number(d.items[String(p.id)] ?? d.items[p.id] ?? 0) || 0; }
                  return { p, planned, real };
                }).filter(x => x.planned>0 || x.real>0);
                const under = prodStats.filter(x => x.planned>0 && x.real < x.planned).sort((a,b)=> (a.real-a.planned)-(b.real-b.planned)).slice(0,3);
                if (under.length) takeaways.push(`Sous-consommés vs suggestion (tronçons saisis) : ${under.map(x=>`${x.p.nom} (${x.real}/${x.planned})`).join(', ')}.`);
              }
              if (!takeaways.length) takeaways.push(enteredGroups.length ? 'Écarts globalement proches des objectifs sur les tronçons saisis.' : 'Aucune donnée réelle saisie pour le moment.');

              return `
                <div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:14px">${summaryCards}</div>
                ${missingCount>0?`<p class="strategy-muted" style="margin-top:10px">Données partielles : ${enteredGroups.length}/${groupData.length} tronçons renseignés. Les comparaisons ci-dessous portent sur les tronçons saisis uniquement.</p>`:''}
                <div style="margin-top:18px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:14px;padding:16px">
                  <div style="font-weight:700;margin-bottom:6px">Comparaison prévu / réel (tronçons saisis)</div>
                  ${bar('Hydratation', totals.waterReal, sum(enteredGroups,'water'), 'ml')}
                  ${bar('Glucides', totals.carbsReal, sum(enteredGroups,'carbs'), 'g')}
                  ${bar('Sodium', totals.sodiumReal, sum(enteredGroups,'sodium'), 'mg')}
                </div>
                <div style="margin-top:18px">
                  <div style="display:flex;justify-content:space-between;gap:10px;align-items:center;flex-wrap:wrap">
                    <div style="font-weight:700">Détail par ravitaillement</div>
                    <span class="strategy-muted" style="font-size:12px">Prévu / réel / écart</span>
                  </div>
                  <div style="overflow:auto;margin-top:10px"><table class="strategy-table" style="width:100%">
                    <thead><tr><th>Tronçon</th><th>Eau</th><th>Glucides</th><th>Sodium</th><th>Statut</th><th></th></tr></thead>
                    <tbody>${rows || '<tr><td colspan="6" class="strategy-muted">Aucun tronçon.</td></tr>'}</tbody>
                  </table></div>
                </div>
                                <div style="margin-top:18px;background:#0f172a;color:#e2e8f0;border-radius:14px;padding:16px">
                  <div style="font-weight:700;margin-bottom:8px">À retenir</div>
                  <ul style="margin:0;padding-left:18px;line-height:1.7">${takeaways.map(t=>`<li>${esc(t)}</li>`).join('')}</ul>
                </div>`;
            };

            function ravitaillementGroupHtml(d) {
              if (!d) return '';
              if (!groups.length) return '<p class="strategy-muted" style="margin-top:8px">Aucun segment disponible. Recalcule d\'abord.</p>';
              if (!products.length) return '<p class="strategy-muted" style="margin-top:8px">Aucun aliment sélectionné en Paramètres.</p>';
              const g = d.g;
                const rows = typeKeys.map(k => (groupedProducts[k] || []).map(p => {
                  const planned = Math.max(0, Number(d.plannedQty.get(p.id) || 0) || 0);
                  const hasKey = Object.prototype.hasOwnProperty.call(d.items, String(p.id)) || Object.prototype.hasOwnProperty.call(d.items, p.id);
                  const qty = hasKey ? Math.max(0, Number(d.items[String(p.id)] ?? d.items[p.id] ?? 0) || 0) : 0;
                  const entered = hasKey;
                  const delta = qty - planned;
                  const deltaLabel = (!entered && planned===0) ? '<span class="strategy-muted">-</span>' : (!entered ? '<span class="strategy-muted">non saisi</span>' : `<span style="color:${delta===0?'#64748b':(delta<0?'#dc2626':'#166534')};font-weight:600">${delta>0?'+':''}${delta}</span>`);
                  return `<tr data-actual-item style="background:${entered ? (qty>0?'#f0fdf4':'#fff7ed') : '#fff'}">
                    <td style="text-align:center"><input type="checkbox" data-actual-check="${esc(p.id)}" ${entered ? 'checked' : ''} /></td>
                    <td>${esc(p.nom)}</td>
                    <td style="color:#64748b;font-size:12px">${esc(typeLabel[k] || k)}</td>
                    <td style="text-align:center">${planned > 0 ? planned : '<span class="strategy-muted">-</span>'}</td>
                    <td>
                      <span style="display:inline-flex;align-items:center;gap:6px">
                        <button type="button" class="btn btn-secondary btn-sm" data-actual-dec="${esc(p.id)}" style="padding:0 10px;line-height:1.8">-</button>
                        <input type="number" min="0" step="1" data-actual-qty="${esc(p.id)}" value="${entered ? qty : 0}" placeholder="0" style="width:64px;text-align:center${!entered?';opacity:.55':''}" />
                        <button type="button" class="btn btn-secondary btn-sm" data-actual-inc="${esc(p.id)}" style="padding:0 10px;line-height:1.8">+</button>
                      </span>
                    </td>
                    <td style="text-align:center">${deltaLabel}</td>
                  </tr>`;
                }).join('')).join('');

                const wgp = gapPct(d.actualWater, d.water); const cgp = gapPct(d.actualCarbs, d.carbs); const sgp = gapPct(d.actualSodium, d.sodium);
                const mini = (label, real, plan, unit, gp) => `<span style="padding:4px 8px;border-radius:8px;background:${statusBg(gp)};color:${statusColor(gp)};font-size:12px"><strong>${label}</strong> ${Math.round(real)}/${Math.round(plan)} ${unit}</span>`;

                return `<div class="card" style="margin-top:12px;border:1px solid #e2e8f0" data-actual-group="${d.gi}" data-nut-id="${d.repNut.id || ''}" data-segment-id="${d.repSeg.id}">
                  <div class="card-body" style="padding:14px">
                    <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start">
                      <div>
                        <div style="font-weight:700;font-size:16px">${esc(g.from)} → ${esc(g.to)}</div>
                        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px">
                          ${mini('Eau', d.actualWater, d.water, 'ml', wgp)}
                          ${mini('Glucides', d.actualCarbs, d.carbs, 'g', cgp)}
                          ${mini('Sodium', d.actualSodium, d.sodium, 'mg', sgp)}
                          <span style="padding:4px 8px;border-radius:8px;background:#f1f5f9;color:#475569;font-size:12px">${Math.round(d.durMin)} min</span>
                        </div>
                      </div>
                      <div style="display:flex;gap:8px;align-items:center">
                        <span class="strategy-muted" style="font-size:12px" data-actual-status="${d.gi}">${d.entered ? 'Saisi' : 'Non renseigné'} · enregistrement auto</span>
                      </div>
                    </div>
                    <div style="overflow:auto;margin-top:10px">
                      <table class="strategy-table" style="width:100%;max-width:860px">
                        <thead><tr><th style="width:60px">Pris</th><th>Aliment</th><th>Type</th><th style="width:70px">Prévu</th><th style="width:190px">Réel (qté)</th><th style="width:90px">Écart</th></tr></thead>
                        <tbody>${rows}</tbody>
                      </table>
                    </div>
                    <div style="margin-top:10px"><label style="font-size:12px;color:#475569">Notes</label>
                      <input type="text" data-actual-notes value="${esc(d.actual.notes || '')}" style="width:100%;margin-top:4px" placeholder="Ex: coca au ravito, peu mangé..." />
                    </div>
                  </div>
                </div>`;
            };

            const evolutionHtml = () => {
              if (!groupData.length) return '<p class="strategy-muted">Aucune donnée.</p>';
              const maxVal = (keyPlan, keyReal) => Math.max(1, ...groupData.map(d => Math.max(Number(d[keyPlan])||0, Number(d[keyReal])||0)));
              const wMax = maxVal('water','actualWater');
              const cMax = maxVal('carbs','actualCarbs');
              const sMax = maxVal('sodium','actualSodium');
              const chart = (title, unit, planKey, realKey, maxV, colorReal, colorPlan) => {
                const rows = groupData.map(d => {
                  const plan = Number(d[planKey])||0;
                  const real = Number(d[realKey])||0;
                  const ph = Math.round((plan/maxV)*100);
                  const rh = Math.round((real/maxV)*100);
                  return `<div style="flex:1;min-width:70px;text-align:center">
                    <div style="height:160px;display:flex;align-items:flex-end;justify-content:center;gap:6px;padding:0 4px;border-bottom:1px solid #cbd5e1">
                      <div title="Prévu ${Math.round(plan)} ${unit}" style="width:18px;height:${Math.max(2,ph)}%;background:${colorPlan};border-radius:4px 4px 0 0;opacity:.55"></div>
                      <div title="Réel ${Math.round(real)} ${unit}" style="width:18px;height:${Math.max(2,rh)}%;background:${d.entered?colorReal:'#cbd5e1'};border-radius:4px 4px 0 0"></div>
                    </div>
                    <div style="font-size:10px;color:#64748b;margin-top:6px;line-height:1.2">${esc(d.g.to)}</div>
                    <div style="font-size:10px;color:#0f172a;margin-top:2px">${d.entered?Math.round(real):'—'} / ${Math.round(plan)}</div>
                  </div>`;
                }).join('');
                return `<div style="background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:14px;margin-top:12px">
                  <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center">
                    <div style="font-weight:700">${esc(title)}</div>
                    <div style="font-size:12px;color:#64748b"><span style="display:inline-block;width:10px;height:10px;background:${colorPlan};opacity:.55;border-radius:2px"></span> Prévu <span style="display:inline-block;width:10px;height:10px;background:${colorReal};border-radius:2px;margin-left:8px"></span> Réel (${unit})</div>
                  </div>
                  <div style="display:flex;gap:8px;overflow:auto;margin-top:12px">${rows}</div>
                </div>`;
              };
              const missing = groupData.filter(d=>!d.entered).length;
              return `
                ${missing?`<p class="strategy-muted" style="margin-top:8px">${missing} tronçon(s) non renseigné(s) : barres réelles grisées, pas d'interpolation.</p>`:''}
                ${chart('Hydratation par tronçon','ml','water','actualWater',wMax,'#0ea5e9','#93c5fd')}
                ${chart('Glucides par tronçon','g','carbs','actualCarbs',cMax,'#f59e0b','#fcd34d')}
                ${chart('Sodium par tronçon','mg','sodium','actualSodium',sMax,'#8b5cf6','#c4b5fd')}
              `;
            };

            const enseignementsHtml = () => {
              if (!groupData.length) return '<p class="strategy-muted">Aucune donnée.</p>';
              const entered = groupData.filter(d=>d.entered);
              const facts = [];
              const hypotheses = [];
              const recos = [];
              if (!entered.length) {
                facts.push('Aucune consommation réelle saisie.');
                recos.push('Renseigne les ravitaillements consommés pour obtenir une analyse.');
              } else {
                const gWater = gapPct(sum(entered,'actualWater'), sum(entered,'water'));
                const gCarbs = gapPct(sum(entered,'actualCarbs'), sum(entered,'carbs'));
                const gSodium = gapPct(sum(entered,'actualSodium'), sum(entered,'sodium'));
                if (gWater!=null) facts.push(`Hydratation réelle ${fmtSigned(gWater,1)} % vs prévu sur les tronçons saisis.`);
                if (gCarbs!=null) facts.push(`Glucides réels ${fmtSigned(gCarbs,1)} % vs prévu sur les tronçons saisis.`);
                if (gSodium!=null) facts.push(`Sodium réel ${fmtSigned(gSodium,1)} % vs prévu sur les tronçons saisis.`);

                const prodStats = products.map(p => {
                  let planned=0, real=0, realKnown=0;
                  for (const d of groupData) {
                    planned += Number(d.plannedQty.get(p.id)||0);
                    const hasKey = Object.prototype.hasOwnProperty.call(d.items, String(p.id)) || Object.prototype.hasOwnProperty.call(d.items, p.id);
                    if (d.entered && hasKey) { real += Number(d.items[String(p.id)] ?? d.items[p.id] ?? 0) || 0; realKnown++; }
                  }
                  return { p, planned, real, realKnown };
                }).filter(x => x.planned>0 || x.real>0);
                const under = prodStats.filter(x => x.planned>0 && x.real < x.planned).sort((a,b)=> (a.real-a.planned)-(b.real-b.planned)).slice(0,4);
                const over = prodStats.filter(x => x.real > x.planned).sort((a,b)=> (b.real-b.planned)-(a.real-a.planned)).slice(0,4);
                if (under.length) facts.push(`Sous-consommés vs suggestion : ${under.map(x=>`${x.p.nom} (${x.real}/${x.planned})`).join(', ')}.`);
                if (over.length) facts.push(`Sur-consommés vs suggestion : ${over.map(x=>`${x.p.nom} (${x.real}/${x.planned})`).join(', ')}.`);

                const worst = [...entered].map(d=>({d,score:Math.abs(gapPct(d.actualCarbs,d.carbs)||0)+Math.abs(gapPct(d.actualWater,d.water)||0)+Math.abs(gapPct(d.actualSodium,d.sodium)||0)})).sort((a,b)=>b.score-a.score)[0];
                if (worst && worst.score>30) facts.push(`Plus gros écart cumulé : ${worst.d.g.from} → ${worst.d.g.to}.`);

                if (entered.length>=2) {
                  const first = entered[0]; const last = entered[entered.length-1];
                  const c1 = (first.durMin>0)?(first.actualCarbs/(first.durMin/60)):null;
                  const c2 = (last.durMin>0)?(last.actualCarbs/(last.durMin/60)):null;
                  if (c1!=null && c2!=null && Math.abs(c2-c1) > 5) hypotheses.push(`Les glucides/h estimés varient entre le début (${Math.round(c1)} g/h) et la fin (${Math.round(c2)} g/h) sur les tronçons saisis (estimation basée sur durées planifiées).`);
                }
                if (gCarbs!=null && gCarbs < -10) recos.push(`Prévoir une stratégie glucides plus facile à exécuter (aliments plus tolérés/fractionnés) pour se rapprocher de la cible.`);
                if (gWater!=null && gWater < -10) recos.push(`Anticiper les besoins hydriques par tronçon (repères visuels/flasques) pour limiter le sous-apport.`);
                if (gSodium!=null && Math.abs(gSodium) > 15) recos.push(`Ajuster la répartition sodium (boisson/capsules) selon les conditions et la tolérance.`);
                if (!recos.length) recos.push('Conserver la structure actuelle et confirmer sur une prochaine sortie longue.');
              }
              hypotheses.push('Les constats ci-dessus sont calculés à partir des données saisies ; ils ne constituent pas un avis médical.');

              const block = (title, items, color) => `<div style="background:#fff;border:1px solid #e2e8f0;border-radius:14px;padding:14px;margin-top:12px">
                <div style="font-weight:700;color:${color};margin-bottom:8px">${esc(title)}</div>
                <ul style="margin:0;padding-left:18px;line-height:1.7;color:#334155">${items.map(i=>`<li>${esc(i)}</li>`).join('')}</ul>
              </div>`;
              return `
                <p class="strategy-muted" style="margin-top:8px">Analyse basée sur les données saisies. Aucune modification automatique de la stratégie.</p>
                ${block('Constats (données)', facts.length?facts:['Aucun constat.'], '#0f172a')}
                ${block('Hypothèses (à confirmer)', hypotheses, '#92400e')}
                ${block('Pistes pour la prochaine course', recos, '#166534')}
              `;
            };

            return `
          <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start">
            <div>
              <h3 style="margin:0 0 4px">Analyse nutritionnelle</h3>
              <div class="strategy-muted">${esc(state.roadbook?.name || '')}${goalDate ? ` · ${esc(String(goalDate))}` : ''}${(state.roadbook?.dplus_m||state.roadbook?.denivele_positif_total_m)?` · D+ ${Math.round(Number(state.roadbook.dplus_m || state.roadbook.denivele_positif_total_m))} m`:''}</div>
            </div>
          </div>
          <p class="strategy-muted" id="nut-actual-msg" style="margin:8px 0 0;min-height:1.2em">${esc(state.nutActualMsg || '')}</p>
          <div data-nut-analysis-content>${syntheseHtml()}${evolutionHtml()}</div>
          `;
          })()}
        </div></div>

        ${analysisSectionHtml()}
        ${coachChatSectionHtml()}


        <div class="card" data-course-section="params" style="margin-bottom:16px">
          <div class="card-body" style="display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap">
            <div>
              <div class="sport-eyebrow">Course</div>
              <h3 style="margin:4px 0 4px">${esc(rb.nom_course || rb.nom || state.goal?.name || '-')}</h3>
              <div class="strategy-muted">Départ: ${fmtDateTime(rb.date_heure_depart)} · Distance ${km(rb.distance_totale_km)} · D+ ${m(rb.dplus_totaux_m)} · D- ${m(rb.dminus_totaux_m ?? ((state.checkpoints||[]).reduce((a,c)=>a+Number(c.dminus_depuis_precedent||0),0) || null))}</div>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              ${state.coach?.error ? `<span style="font-size:12px;color:#b91c1c">Erreur coach</span>` : ''}
              <button type="button" class="btn btn-primary btn-sm" data-strategy-refresh>Actualiser</button>
              <button type="button" class="btn btn-secondary btn-sm" data-strategy-print>Imprimer / Export PDF</button>
              <button type="button" class="btn btn-primary btn-sm" data-coach-open>Ouvrir le chat</button>
            </div>
          </div>
        </div>
        <div class="card" data-course-section="params" style="margin-bottom:16px">
          <div class="card-body">
            <div class="sport-eyebrow">Gestion des allures</div>
            ${(() => {
              const DEFAULT_COEFFS = { lt3: 6.75, b3_6: 7.5, b6_10: 9.5, b10_15: 12.0, b15_plus: 15.0 };
              const DEFAULT_COEFFS_DESC = { lt3: 5.5, b3_6: 6.0, b6_10: 7.0, b10_15: 9.0, b15_plus: 11.0 };
              const DEFAULTS = {
                prudent:   { pace_multiplier:1.10, fatigue_base_pct_per_hour:2.0, fatigue_dplus_pct_per_1000m:1.0, night_slowdown_pct:8.0, night_start_hour:21, night_end_hour:6, walk_grade_up_pct_threshold:12.0, walk_speed_kmh:4.0, stop_multiplier:1.15 },
                equilibre: { pace_multiplier:1.00, fatigue_base_pct_per_hour:1.2, fatigue_dplus_pct_per_1000m:0.6, night_slowdown_pct:5.0, night_start_hour:21, night_end_hour:6, walk_grade_up_pct_threshold:15.0, walk_speed_kmh:4.2, stop_multiplier:1.00 },
                ambitieux: { pace_multiplier:0.93, fatigue_base_pct_per_hour:0.8, fatigue_dplus_pct_per_1000m:0.3, night_slowdown_pct:3.0, night_start_hour:21, night_end_hour:6, walk_grade_up_pct_threshold:18.0, walk_speed_kmh:4.5, stop_multiplier:0.90 },
              };
              const getScenario = (name) => (state.strategies || []).find(s => s.scenario_type === name) || null;
              const getParams = (name) => {
                const strat = getScenario(name);
                const p = (strat?.parameters_json && typeof strat.parameters_json === 'object') ? { ...strat.parameters_json } : {};
                const defs = DEFAULTS[name] || DEFAULTS.equilibre;
                for (const k of ['pace_multiplier','fatigue_base_pct_per_hour','fatigue_dplus_pct_per_1000m','night_slowdown_pct','walk_grade_up_pct_threshold','walk_speed_kmh','stop_multiplier']) {
                  if (p[k] == null) p[k] = (strat && strat[k] != null) ? strat[k] : defs[k];
                }
                for (const k of ['night_start_hour','night_end_hour']) {
                  if (p[k] == null) {
                    const nw = p.night_window;
                    if (Array.isArray(nw) && nw.length === 2) p[k] = (k === 'night_start_hour' ? nw[0] : nw[1]);
                    else p[k] = defs[k];
                  }
                }
                const _mergeCoeff = (raw, defaults) => {
                  const src = (raw && typeof raw === 'object') ? raw : {};
                  const out = { ...defaults };
                  const legacy = { b3_6:'lt5', b6_10:'le9', b10_15:'gt9', b15_plus:'gt9' };
                  for (const k of Object.keys(defaults)) {
                    const v = src[k] ?? (legacy[k] ? src[legacy[k]] : undefined);
                    if (v != null && Number.isFinite(Number(v)) && Number(v) > 0) out[k] = Number(v);
                  }
                  return out;
                };
                const coeffs = _mergeCoeff(p.coeffs_min_per_km, DEFAULT_COEFFS);
                const coeffsDesc = _mergeCoeff(p.coeffs_desc_min_per_km, DEFAULT_COEFFS_DESC);
                return { strat, p, coeffs, coeffsDesc, defs };
              };
              const numVal = (v) => (v == null || v === '' || !Number.isFinite(Number(v))) ? '' : Number(v);
              const SLOPE_KEYS = ['lt3','b3_6','b6_10','b10_15','b15_plus'];
              const SLOPE_LABELS = {lt3:'< 3 %', b3_6:'3-6 %', b6_10:'6-10 %', b10_15:'10-15 %', b15_plus:'> 15 %'};
              const coeffRows = [
                { key:'coeff_lt3', label:'< 3%', step:0.05, min:1, max:30, pace:true },
                { key:'coeff_b3_6', label:'3-6%', step:0.05, min:1, max:40, pace:true },
                { key:'coeff_b6_10', label:'6-10%', step:0.05, min:1, max:50, pace:true },
                { key:'coeff_b10_15', label:'10-15%', step:0.1, min:1, max:60, pace:true },
                { key:'coeff_b15_plus', label:'> 15%', step:0.1, min:1, max:80, pace:true },
              ];
              const coeffDescRows = [
                { key:'coeff_desc_lt3', label:'< 3%', step:0.05, min:1, max:30, pace:true },
                { key:'coeff_desc_b3_6', label:'3-6%', step:0.05, min:1, max:40, pace:true },
                { key:'coeff_desc_b6_10', label:'6-10%', step:0.05, min:1, max:50, pace:true },
                { key:'coeff_desc_b10_15', label:'10-15%', step:0.1, min:1, max:60, pace:true },
                { key:'coeff_desc_b15_plus', label:'> 15%', step:0.1, min:1, max:80, pace:true },
              ];
              const stratRows = [
                { key:'pace_multiplier', label:'Multiplicateur allure (scénario)', step:0.01, min:0.5, max:2.0 },
                { key:'fatigue_base_pct_per_hour', label:'Fatigue base (%/h)', step:0.1, min:0, max:20 },
                { key:'fatigue_dplus_pct_per_1000m', label:'Fatigue D+ (%/1000m)', step:0.1, min:0, max:20 },
                { key:'night_slowdown_pct', label:'Ralentissement nuit (%)', step:0.5, min:0, max:50 },
                { key:'night_start_hour', label:'Nuit début (heure)', step:1, min:0, max:23, kind:'int' },
                { key:'night_end_hour', label:'Nuit fin (heure)', step:1, min:0, max:23, kind:'int' },
                { key:'walk_grade_up_pct_threshold', label:'Seuil marche montée (%)', step:0.5, min:0, max:50 },
                { key:'walk_speed_kmh', label:'Vitesse marche (km/h)', step:0.1, min:1, max:10 },
                { key:'stop_multiplier', label:'Multiplicateur arrêts', step:0.01, min:0, max:3 },
              ];
              const field = (scope, row, val) => {
                const isPace = !!row.pace;
                const displayVal = isPace ? fmtPaceInput(numVal(val)) : String(numVal(val));
                const deltaMinus = isPace ? '-5' : `-${row.step}`;
                const deltaPlus = isPace ? '5' : `${row.step}`;
                const inputType = isPace ? 'text' : 'number';
                const extraAttrs = isPace ? `inputmode="numeric" placeholder="m:ss" data-pace-input="1"` : `step="${row.step}" min="${row.min}" max="${row.max}"`;
                return `
                <div class="param-row" style="display:grid;grid-template-columns:minmax(0,1.4fr) auto;gap:8px;align-items:center;padding:8px 0;border-bottom:1px solid #f1f5f9">
                  <div style="font-size:12px;color:inherit;opacity:.9;min-width:0">${esc(row.label)}</div>
                  <div class="param-row-controls" style="display:inline-flex;align-items:center;gap:6px;justify-self:end;max-width:100%;min-width:0;flex-wrap:nowrap">
                    <button type="button" class="btn btn-secondary btn-sm" data-param-step="${esc(scope)}" data-param-key="${esc(row.key)}" aria-label="${esc(row.label)}" data-param-delta="${deltaMinus}" style="min-width:32px;padding:4px 6px;flex:0 0 auto">-</button>
                    <input type="${inputType}" ${extraAttrs} value="${esc(displayVal)}" data-param-input="${esc(scope)}" data-param-key="${esc(row.key)}" aria-label="${esc(row.label)}" style="width:78px;min-width:0;max-width:100%;padding:6px 4px;border:1px solid #cbd5e1;border-radius:8px;font-size:13px;text-align:right;flex:1 1 72px" />
                    <button type="button" class="btn btn-secondary btn-sm" data-param-step="${esc(scope)}" data-param-key="${esc(row.key)}" aria-label="${esc(row.label)}" data-param-delta="${deltaPlus}" style="min-width:32px;padding:4px 6px;flex:0 0 auto">+</button>
                  </div>
                </div>`;
              };

              const scenarioSegs = (name) => {
                const sc = (state.comparison?.comparison?.scenarios || []).find(s => s.scenario === name);
                return sc?.segments || [];
              };
              const estPace = (name, direction, bucket) => {
                const segs = scenarioSegs(name).filter(s => s.slope_direction === direction && s.slope_bucket === bucket && Number(s.distance_km) > 0.05);
                if (!segs.length) return null;
                const dist = segs.reduce((a,s)=>a+Number(s.distance_km||0),0);
                const time = segs.reduce((a,s)=>a+Number((s.adjusted_moving_time_min ?? s.moving_time_min ?? s.time_min ?? 0)),0);
                return dist>0 ? (time/dist) : null;
              };
              const realBucketPace = (direction, bucket) => {
                const rows = (state.analysis?.segmentAnalysis?.segments || []);
                const acc = [];
                for (const r of rows) {
                  const dist = Number(r.distance_km || 0);
                  const dplus = Number(r.dplus_m || 0);
                  const dminus = Number(r.dminus_m || 0);
                  const pace = Number(r.real_moving_pace_min_per_km ?? r.real_pace_min_per_km);
                  if (!Number.isFinite(dist) || dist <= 0.05 || !Number.isFinite(pace) || pace <= 0) continue;
                  const gradeUp = (dplus / dist) * 100.0 / 1000.0;
                  const gradeDown = (dminus / dist) * 100.0 / 1000.0;
                  const isDesc = gradeDown >= 3 && gradeDown > gradeUp;
                  const dir = isDesc ? 'desc' : 'up';
                  const grade = isDesc ? gradeDown : gradeUp;
                  const key = grade < 3 ? 'lt3' : grade < 6 ? 'b3_6' : grade < 10 ? 'b6_10' : grade < 15 ? 'b10_15' : 'b15_plus';
                  if (dir === direction && key === bucket) acc.push({pace, dist});
                }
                if (!acc.length) return null;
                return acc.reduce((s,x)=>s+x.pace*x.dist,0) / acc.reduce((s,x)=>s+x.dist,0);
              };
              const proposalRatio = (direction, bucket) => {
                const rows = (state.analysis?.segmentAnalysis?.segments || []);
                let wNum = 0, wDen = 0;
                for (const r of rows) {
                  const dist = Number(r.distance_km || 0);
                  const dplus = Number(r.dplus_m || 0);
                  const dminus = Number(r.dminus_m || 0);
                  const pace = Number(r.real_moving_pace_min_per_km ?? r.real_pace_min_per_km);
                  const planned = Number(r.planned_pace_min_per_km);
                  if (!Number.isFinite(dist) || dist <= 0.05 || !Number.isFinite(pace) || pace <= 0 || !Number.isFinite(planned) || planned <= 0) continue;
                  const gradeUp = (dplus / dist) * 100.0 / 1000.0;
                  const gradeDown = (dminus / dist) * 100.0 / 1000.0;
                  const isDesc = gradeDown >= 3 && gradeDown > gradeUp;
                  const dir = isDesc ? 'desc' : 'up';
                  const grade = isDesc ? gradeDown : gradeUp;
                  const key = grade < 3 ? 'lt3' : grade < 6 ? 'b3_6' : grade < 10 ? 'b6_10' : grade < 15 ? 'b10_15' : 'b15_plus';
                  if (dir === direction && key === bucket) { wNum += (pace / planned) * dist; wDen += dist; }
                }
                return wDen > 0 ? (wNum / wDen) : null;
              };

              const activeScenario = (state.selectedScenario === 'ambitieux') ? 'ambitieux' : 'equilibre';
              const tabs = `
                <div style="display:flex;gap:8px;flex-wrap:wrap;margin:12px 0 4px">
                  ${['equilibre','ambitieux'].map(name => {
                    const active = activeScenario === name;
                    const label = name === 'equilibre' ? 'Équilibré' : 'Ambitieux';
                    return `<button type="button" class="btn ${active ? 'btn-primary' : 'btn-secondary'} btn-sm" data-param-tab="${name}" aria-pressed="${active ? 'true':'false'}">${label}</button>`;
                  }).join('')}
                </div>`;

              const renderScenario = (name) => {
                const { strat, p, coeffs, coeffsDesc } = getParams(name);
                const pm = Number(p.pace_multiplier ?? 1) || 1;
                const scenarioLabel = name === 'equilibre' ? 'Équilibré' : 'Ambitieux';
                const factorsSummary = `pm x${pm.toFixed(2)} · fatigue +${Number(p.fatigue_base_pct_per_hour ?? 0)}%/h (+${Number(p.fatigue_dplus_pct_per_1000m ?? 0)}%/1000m D+) · nuit +${Number(p.night_slowdown_pct ?? 0)}% (${p.night_start_hour ?? 21}h-${p.night_end_hour ?? 6}h) · marche ≥${Number(p.walk_grade_up_pct_threshold ?? 0)}% à ${Number(p.walk_speed_kmh ?? 0)} km/h · arrêts x${Number(p.stop_multiplier ?? 1)}`;
                const slopeTable = (title, rows, coeffsObj, direction, scopePrefix) => `
                  <details open style="margin-top:10px;border:1px solid #e2e8f0;border-radius:10px;padding:8px 12px;background:#fff">
                    <summary style="cursor:pointer;font-size:13px;font-weight:700;color:#334155;user-select:none;list-style:revert">${title}</summary>
                    <div style="overflow:auto;margin-top:8px">
                    <table class="strategy-table" style="width:100%;min-width:${isFutureCourse ? '520px' : '760px'}">
                      <thead><tr><th>Pente</th><th>Allure base (brut)</th><th>Après multiplicateur allure</th><th>Allure cible estimée</th>${isFutureCourse ? '' : "<th>Allure réelle (Garmin)</th><th>Proposition d'ajustement</th><th>Action</th>"}</tr></thead>
                      <tbody>
                        ${rows.map(row => {
                          const bucket = row.key.replace('coeff_desc_','').replace('coeff_','');
                          const base = Number(coeffsObj[bucket] ?? 0);
                          const afterPm = base * pm;
                          const est = estPace(name, direction, bucket);
                          const real = realBucketPace(direction, bucket);
                          const ratio = proposalRatio(direction, bucket);
                          const proposal = (ratio != null && Number.isFinite(ratio) && ratio > 0) ? Math.round(base * ratio * 100) / 100 : null;
                          return `<tr>
                            <td>${esc(row.label)}</td>
                            <td>
                              <div class="param-row-controls" style="display:inline-flex;align-items:center;gap:4px;flex-wrap:nowrap">
                                <button type="button" class="btn btn-secondary btn-sm" data-param-step="${esc(name)}" data-param-key="${esc(row.key)}" data-param-delta="-5" style="min-width:28px;padding:2px 5px">-</button>
                                <input type="text" inputmode="numeric" placeholder="m:ss" data-pace-input="1" value="${esc(fmtPaceInput(base))}" data-param-input="${esc(name)}" data-param-key="${esc(row.key)}" style="width:72px;min-width:0;padding:5px 4px;border:1px solid #cbd5e1;border-radius:8px;font-size:13px;text-align:right" />
                                <button type="button" class="btn btn-secondary btn-sm" data-param-step="${esc(name)}" data-param-key="${esc(row.key)}" data-param-delta="5" style="min-width:28px;padding:2px 5px">+</button>
                              </div>
                            </td>
                            <td>${paceMinSec(afterPm)} /km</td>
                            <td>${est!=null ? `<strong>${paceMinSec(est)} /km</strong>` : (afterPm>0 ? `<span class="strategy-muted">${paceMinSec(afterPm)} /km</span>` : '<span class="strategy-muted">-</span>')}</td>
                            ${isFutureCourse ? '' : `<td>${real!=null ? paceMinSec(real)+' /km' : '<span class="strategy-muted">-</span>'}</td>
                            <td>${proposal!=null ? `${paceMinSec(proposal)} /km <span class="strategy-muted">(x${Number(ratio).toFixed(2)})</span>` : '<span class="strategy-muted">-</span>'}</td>
                            <td>${proposal!=null ? `<button type="button" class="btn btn-secondary btn-sm" data-param-apply="${esc(name)}" data-param-key="${esc(row.key)}" data-param-value="${esc(String(proposal))}">Ajuster</button>` : '<span class="strategy-muted">-</span>'}</td>`}
                          </tr>`;
                        }).join('')}
                      </tbody>
                    </table>
                    </div>
                  </details>`;
                return `
                  <div data-param-card="${esc(name)}" style="margin-top:10px">
                    <details style="border:1px solid #e2e8f0;border-radius:10px;padding:8px 12px;background:#fafafa">
                      <summary style="cursor:pointer;font-weight:700;color:inherit;user-select:none;list-style:revert">Facteurs de course</summary>
                      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:0 18px">
                        ${stratRows.map(row => field(name, row, (row.kind === 'int') ? (p[row.key] == null ? '' : parseInt(p[row.key],10)) : p[row.key])).join('')}
                      </div>
                    </details>
                    <div style="margin-top:14px">
                      ${slopeTable('Montées (D+)', coeffRows, coeffs, 'up', 'up')}
                      ${slopeTable('Descentes (D-)', coeffDescRows, coeffsDesc, 'desc', 'desc')}
                    </div>
                  </div>`;
              };

              // Nutrition + products (kept, common)
              const eq = getParams('equilibre');
              const nutritionRows = [
                { key:'target_water_ml_per_h', label:'Eau visée (ml/h)', step:50, min:0, max:2000 },
                { key:'target_carbs_g_per_h', label:'Glucides visés (g/h)', step:5, min:0, max:200 },
                { key:'target_sodium_mg_per_h', label:'Sodium visé (mg/h)', step:50, min:0, max:3000 },
              ];
              const nutritionCard = `
                <div style="margin-bottom:12px">

                    <div data-param-card="__common_nutrition__">
                      ${nutritionRows.map(row => {
                        const defaults = { target_water_ml_per_h: 500, target_carbs_g_per_h: 60, target_sodium_mg_per_h: 1600 };
                        const v = (eq.p && eq.p[row.key] != null) ? eq.p[row.key] : defaults[row.key];
                        return field('__common__', row, v);
                      }).join('')}
                    </div>
                    <div style="margin-top:14px">
                      <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;margin:0 0 6px;flex-wrap:wrap">
                        <div>
                          <div style="font-weight:700;color:inherit">Aliments utilisés</div>
                          <div class="strategy-muted">Sélection utilisée pour estimer les produits/quantités par segment (recalcul).</div>
                        </div>
                        <button type="button" class="btn btn-secondary btn-sm" id="btn-nut-product-new">+ Produit</button>
                      </div>
                      <div id="nutrition-products-list" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:8px 12px;max-height:320px;overflow:auto;padding-right:4px">
                        ${(() => {
                          const selectedIds = new Set(((eq.p && Array.isArray(eq.p.selected_nutrition_product_ids)) ? eq.p.selected_nutrition_product_ids : []).map(x => Number(x)));
                          const products = state.nutritionProducts || [];
                          if (!products.length) return '<div class="strategy-muted">Aucun produit dans le catalogue nutrition.</div>';
                          const fmtProd = (p) => {
                            const bits = [];
                            if (p.glucides_g != null) bits.push(`${p.glucides_g} g glucides`);
                            if (p.sodium_mg != null) bits.push(`${p.sodium_mg} mg sodium`);
                            if (p.volume_ml != null) bits.push(`${p.volume_ml} ml`);
                            if (p.calories != null) bits.push(`${p.calories} kcal`);
                            const meta = [p.type_produit, bits.join(' · ')].filter(Boolean).join(' · ');
                            return meta ? `<div class="strategy-muted" style="font-size:12px">${esc(meta)}</div>` : '';
                          };
                          return products.map(p => `
                            <div style="display:flex;gap:8px;align-items:flex-start;padding:8px 10px;border:1px solid #e2e8f0;border-radius:8px;background:#fff">
                              <input type="checkbox" data-nut-product-id="${esc(p.id)}" aria-label="Utiliser ${esc(p.nom || ('Produit #' + p.id))} dans les estimations" ${selectedIds.has(Number(p.id)) ? 'checked' : ''} style="margin-top:3px">
                              <div style="flex:1;min-width:0">
                                <div style="font-weight:600;color:#0f172a">${esc(p.nom || ('Produit #' + p.id))}</div>
                                ${fmtProd(p)}
                              </div>
                              <div style="display:flex;gap:4px;flex-wrap:wrap">
                                <button type="button" class="btn btn-secondary btn-sm" data-nut-product-edit="${esc(p.id)}" aria-label="Modifier ${esc(p.nom || ('Produit #' + p.id))}">✎</button>
                                <button type="button" class="btn btn-danger btn-sm" data-nut-product-delete="${esc(p.id)}" aria-label="Supprimer ${esc(p.nom || ('Produit #' + p.id))}">×</button>
                              </div>
                            </div>`).join('');
                        })()}
                      </div>
                      <div id="nut-product-form-wrap" style="display:none;margin-top:10px;padding:10px;border:1px solid #e2e8f0;border-radius:10px;background:#f8fafc">
                        <div style="font-weight:700;margin-bottom:8px" id="nut-product-form-title">Nouveau produit</div>
                        <input type="hidden" id="nut-product-id" value="">
                        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:8px">
                          <label><span class="strategy-muted" style="font-size:12px">Nom</span><input class="form-control" id="nut-product-nom" maxlength="200"></label>
                          <label><span class="strategy-muted" style="font-size:12px">Type</span><select class="form-control" id="nut-product-type"><option value="">-</option><option value="boisson">Boisson</option><option value="gel">Gel</option><option value="solide">Solide</option><option value="barre">Barre</option><option value="capsule">Capsule</option><option value="autre">Autre</option></select></label>
                          <label><span class="strategy-muted" style="font-size:12px">Glucides (g)</span><input class="form-control" id="nut-product-glucides" type="number" step="0.1" min="0"></label>
                          <label><span class="strategy-muted" style="font-size:12px">Sodium (mg)</span><input class="form-control" id="nut-product-sodium" type="number" step="1" min="0"></label>
                          <label><span class="strategy-muted" style="font-size:12px">Volume (ml)</span><input class="form-control" id="nut-product-volume" type="number" step="1" min="0"></label>
                          <label><span class="strategy-muted" style="font-size:12px">Calories</span><input class="form-control" id="nut-product-calories" type="number" step="1" min="0"></label>
                          <label><span class="strategy-muted" style="font-size:12px">Unité (libellé)</span><input class="form-control" id="nut-product-unit" maxlength="30" placeholder="ex: gel, gourde, barre"></label>
                        </div>
                        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;align-items:center">
                          <button type="button" class="btn btn-primary btn-sm" id="btn-nut-product-save">Enregistrer produit</button>
                          <button type="button" class="btn btn-secondary btn-sm" id="btn-nut-product-cancel">Annuler</button>
                          <span class="strategy-muted" id="nut-product-msg"></span>
                        </div>
                      </div>
                    </div>
                  </div>`;

              return `
                ${tabs}
                ${renderScenario(activeScenario)}
                <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:12px">
                  <span class="strategy-muted" id="params-editor-msg">${esc(state.paramsMsg || '')}</span>
                </div>
              </div>
            </div>
            <div class="card" data-course-section="params" style="margin-bottom:16px">
              <div class="card-body">
                <div class="sport-eyebrow">Nutrition</div>
                <h3 style="margin:4px 0 8px">Cibles &amp; aliments</h3>
                ${nutritionCard}
              </div>
            </div>`;
            })()}
      </div>
    `;
    const sectionGroups = new Map();
    root.querySelectorAll('[data-course-section]').forEach((section) => {
      const key = section.getAttribute('data-course-section');
      if (!sectionGroups.has(key)) sectionGroups.set(key, []);
      sectionGroups.get(key).push(section);
    });
    const printRoot = root.querySelector('.strategy-print-root');
    for (const key of ['roadbook', 'strategie', 'nutrition', 'nutrition_analyse', 'params', 'analyse']) {
      const sections = sectionGroups.get(key) || [];
      if (!sections.length || !printRoot) continue;
      const panel = document.createElement('div');
      panel.id = `course-panel-${key}`;
      panel.setAttribute('role', 'tabpanel');
      panel.setAttribute('aria-labelledby', `course-tab-${key}`);
      panel.setAttribute('tabindex', '0');
      sections.forEach(section => panel.appendChild(section));
      printRoot.appendChild(panel);
    }
    const canShift = window.innerWidth >= 980;
    root.style.marginRight = (state.coach?.open && canShift) ? 'min(560px, calc(100vw - 24px))' : '';
    root.style.transition = 'margin-right .2s ease';
    bind();
    // restore scroll after full re-render
    const _mb = root.querySelector('.modal-body');
    if (_mb && _modalScroll) _mb.scrollTop = _modalScroll;
    root.scrollTop = _scrollTop;
  }

  function bind() {
    if (!root) return;
    const tab = (['strategie','nutrition','nutrition_analyse','params','analyse'].includes(state.activeTab)) ? state.activeTab : 'roadbook';
    root.querySelectorAll('[data-course-tab]').forEach(btn => {
      btn.addEventListener('click', () => {
        const next = btn.getAttribute('data-course-tab');
        if (!['roadbook','strategie','nutrition','nutrition_analyse','params','analyse'].includes(next)) return;
        state.activeTab = next;
        render();
      });
      btn.addEventListener('keydown', (event) => {
        const tabs = Array.from(root.querySelectorAll('[data-course-tab]'));
        const index = tabs.indexOf(btn);
        let nextIndex = index;
        if (event.key === 'ArrowRight') nextIndex = (index + 1) % tabs.length;
        else if (event.key === 'ArrowLeft') nextIndex = (index - 1 + tabs.length) % tabs.length;
        else if (event.key === 'Home') nextIndex = 0;
        else if (event.key === 'End') nextIndex = tabs.length - 1;
        else return;
        event.preventDefault();
        const next = tabs[nextIndex];
        state.activeTab = next.getAttribute('data-course-tab');
        render();
        root.querySelector(`#course-tab-${state.activeTab}`)?.focus();
      });
    });
    root.querySelectorAll('[role="tabpanel"]').forEach(el => {
      const active = el.id === `course-panel-${tab}`;
      el.hidden = !active;
      el.setAttribute('aria-hidden', String(!active));
    });
    const coachVisible = ['strategie', 'params', 'analyse'].includes(tab);
    root.querySelectorAll('[data-coach-card]').forEach(el => { el.style.display = coachVisible ? '' : 'none'; });
    // Coach IA (objectif/analyse)
    const coachInput = () => root.querySelector('[data-coach-input]');
    root.querySelectorAll('[data-coach-open]').forEach(btn => btn.addEventListener('click', () => {
      state.coach.open = true;
      render();
    }));
    root.querySelectorAll('[data-coach-close]').forEach(btn => btn.addEventListener('click', () => {
      state.coach.open = false;
      render();
    }));
    root.querySelectorAll('[data-coach-overlay]').forEach(el => el.addEventListener('click', (e) => {
      if (e.target === el) { state.coach.open = false; render(); }
    }));
    root.querySelectorAll('[data-coach-refresh]').forEach(btn => btn.addEventListener('click', () => loadCoachHistory(true)));
    root.querySelectorAll('[data-coach-send]').forEach(btn => btn.addEventListener('click', () => {
      const v = coachInput()?.value || '';
      state.coach.draft = v;
      sendCoachMessage(v, { auto: false });
    }));
    root.querySelectorAll('[data-coach-quick]').forEach(btn => btn.addEventListener('click', () => {
      const p = btn.getAttribute('data-coach-quick') || '';
      sendCoachMessage(p, { auto: false });
    }));
    root.querySelectorAll('[data-coach-auto]').forEach(btn => btn.addEventListener('click', () => {
      state.coach.autoKey = null;
      maybeAutoCoachSummary();
    }));
    coachInput()?.addEventListener('input', (e) => { state.coach.draft = e.target.value; });
    coachInput()?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        const v = e.target.value || '';
        state.coach.draft = v;
        sendCoachMessage(v, { auto: false });
      }
    });
    const coachMsgsEl = root.querySelector('[data-coach-messages]');
    if (coachMsgsEl && state.coach.open) coachMsgsEl.scrollTop = coachMsgsEl.scrollHeight;
    if (coachVisible && state.coach.open && !state.coach._loaded && !state.coach.loading) {
      setTimeout(() => loadCoachHistory(false), 0);
    }
    if (coachVisible && state.coach.open && state.coach._loaded && !state.coach.loading && !state.coach.sending && !state.coach.autoLoading) {
      setTimeout(() => maybeAutoCoachSummary(), 0);
    }
    const isParams = tab === 'params';
    root.querySelectorAll('[data-course-main]').forEach(el => { el.style.display = isParams ? 'none' : ''; });
    // le premier bloc KPI (strategy-grid) est géré par data-course-section si présent
    root.querySelector('[data-strategy-refresh]')?.addEventListener('click', async () => {
      const btn = root.querySelector('[data-strategy-refresh]');
      if (btn) { btn.disabled = true; btn.textContent = 'Actualisation...'; }
      try {
        state.nutritionProducts = null; // force refresh
        await doRecalc('actualisation manuelle');
      }
      catch (_) { /* doRecalc handles state */ }
    });
    root.querySelector('[data-strategy-print]')?.addEventListener('click', () => window.print());

    if (state.activeTab === 'analyse') { loadAnalysisIfNeeded(); if (state.analysis.selectedActivityId) loadSegmentAnalysisIfNeeded(); }
    root.querySelector('#analysis-activity-select')?.addEventListener('change', (e) => {
      state.analysis.selectedActivityId = e.target.value ? Number(e.target.value) : null;
      state.analysis.applied = '';
      state.analysis.segmentAnalysis = null;
      state.analysis.segmentActivityId = null;
      state.analysis.segmentError = null;
      render();
    });
    root.querySelector('[data-analysis-apply]')?.addEventListener('click', async () => {
      const btn = root.querySelector('[data-analysis-apply]');
      const pace = Number(btn?.getAttribute('data-pace'));
      if (!Number.isFinite(pace) || pace <= 0) return;
      let coeffs = null;
      let coeffsDesc = null;
      try { const raw = btn?.getAttribute('data-coeffs'); if (raw) { const parsed = JSON.parse(raw); if (parsed && typeof parsed === 'object' && Object.keys(parsed).length) coeffs = parsed; } } catch {}
      try { const raw = btn?.getAttribute('data-coeffs-desc'); if (raw) { const parsed = JSON.parse(raw); if (parsed && typeof parsed === 'object' && Object.keys(parsed).length) coeffsDesc = parsed; } } catch {}
      const msg = root.querySelector('#analysis-msg');
      if (btn) { btn.disabled = true; btn.textContent = 'Application...'; }
      try {
        const targets = (state.strategies || []).filter(s => ['equilibre','ambitieux'].includes(s.scenario_type));
        const SLOPE_K = ['lt3','b3_6','b6_10','b10_15','b15_plus'];
        const normCoeffs = (src, factor = 1) => {
          if (!src || typeof src !== 'object') return null;
          const out = {};
          for (const k of SLOPE_K) {
            const v = src[k] ?? (k==='b3_6'?src.lt5:(k==='b6_10'?src.le9:(k==='b10_15'?src.gt9:(k==='b15_plus'?(src.gt15??src.gt9):undefined))));
            if (v == null || !Number.isFinite(Number(v))) return null;
            out[k] = Math.round(Number(v) * factor * 100) / 100;
          }
          return out;
        };
        const upC = normCoeffs(coeffs, 1);
        const descC = normCoeffs(coeffsDesc, 1);
        const basePace = Math.round(pace * 100) / 100;

        // Pass 1: apply measured base paces/coeffs, keep profile factors as-is.
        for (const st of targets) {
          const params = { ...(st.parameters_json || {}) };
          params.allure_base_min_per_km = basePace;
          if (upC) params.coeffs_min_per_km = upC;
          if (descC) params.coeffs_desc_min_per_km = descC;
          await updateStrategy(roadbook.id, st.id, {
            parameters_json: params,
            allure_cible_min_per_km: basePace,
          });
        }
        await doRecalc('analyse post-course (pass 1)');

        // Pass 2: calibrate so Equilibre matches real duration; Ambitieux = same profile, 10% faster.
        const realActivity = state.analysis?.segmentAnalysis?.activity || state.analysis?.segmentAnalysis?.real_activity || null;
        const realSec = realActivity?.duration_seconds;
        const realMin = (realSec && Number.isFinite(Number(realSec)) && Number(realSec) > 0)
          ? (Number(realSec) / 60)
          : (state.analysis?.comparison?.actual_duration_min != null ? Number(state.analysis.comparison.actual_duration_min) : null);
        const scenariosCmp = state.comparison?.comparison?.scenarios || state.comparison?.scenarios || [];
        const eqProj = scenariosCmp.find(s => (s.scenario_type || s.scenario) === 'equilibre');
        const projMin = eqProj?.total_time_min != null ? Number(eqProj.total_time_min) : null;
        let calibRatio = 1;
        if (realMin && projMin && realMin > 0 && projMin > 0) {
          calibRatio = realMin / projMin;
          calibRatio = Math.max(0.5, Math.min(1.5, calibRatio));
        }
        const eqTarget = targets.find(s => s.scenario_type === 'equilibre') || targets[0] || null;
        const eqPmBase = Number(eqTarget?.pace_multiplier ?? eqTarget?.parameters_json?.pace_multiplier ?? 1) || 1;
        const calibratedEqPm = Math.round(eqPmBase * calibRatio * 1000) / 1000;
        for (const st of targets) {
          const params = { ...(st.parameters_json || {}) };
          const isAmbitieux = st.scenario_type === 'ambitieux';
          // Equilibre calibrated to real duration; Ambitieux = same calibration, 10% faster.
          // Use equilibré base for both to avoid compounding on repeated applies.
          const newPm = Math.round(calibratedEqPm * (isAmbitieux ? 0.9 : 1.0) * 1000) / 1000;
          params.pace_multiplier = newPm;
          params.allure_base_min_per_km = basePace;
          if (upC) params.coeffs_min_per_km = upC;
          if (descC) params.coeffs_desc_min_per_km = descC;
          await updateStrategy(roadbook.id, st.id, {
            parameters_json: params,
            allure_cible_min_per_km: basePace,
            pace_multiplier: newPm,
          });
        }
        const coeffMsg = (coeffs && coeffs.lt3 != null) ? ` | montée <3/3-6/6-10/10-15/>15%=${['lt3','b3_6','b6_10','b10_15','b15_plus'].map(k=>Number((coeffs[k]??0)).toFixed(2)).join('/')}` : '';
        const descMsg = (coeffsDesc && coeffsDesc.lt3 != null) ? ` | descente =${['lt3','b3_6','b6_10','b10_15','b15_plus'].map(k=>Number((coeffsDesc[k]??0)).toFixed(2)).join('/')}` : '';
        const calibMsg = (realMin && projMin)
          ? ` Calibration Équilibré sur réel: ${Math.round(projMin)}→${Math.round(realMin)} min (x${calibRatio.toFixed(3)}).`
          : ` Calibration non appliquée (realMin=${realMin ?? 'null'}, projMin=${projMin ?? 'null'}, scenarios=${scenariosCmp.length}).`;
        state.analysis.applied = `Appliqué: base ${pace.toFixed(2)} min/km${coeffMsg}${descMsg}. Équilibré = réel (facteurs profil conservés), Ambitieux = x0.9 plus rapide.${calibMsg}`;
        await doRecalc('analyse post-course');
      } catch (e) {
        state.analysis.applied = '';
        if (msg) msg.textContent = `Erreur: ${e?.data?.detail || e?.message || 'inconnue'}`;
        if (btn) { btn.disabled = false; btn.textContent = "Appliquer l'ajustement (Équilibré + Ambitieux)"; }
      }
    });

    const autoMsg = () => root.querySelector('#auto-calc-msg');
    const doRecalc = async (reason = 'modification') => {
      if (state.busy) { state._recalcPending = true; return; }
      state.busy = true;
      if (autoMsg()) autoMsg().textContent = 'Recalcul automatique\u2026';
      try {
        if (state._flushParamsSave) await state._flushParamsSave();
        state.comparison = await recalculateRoadbook(roadbook.id, { persist: true });
        state.selectedScenario = state.comparison?.selected_scenario || state.selectedScenario;
        state.segmentMsg = 'Recalcul automatique termin\u00e9.';
        const editingParams = !!root?.querySelector('[data-param-input]:focus, [data-coach-input]:focus');
        if (editingParams) {
          // Avoid destroying in-progress edits; data is saved/recalculated server-side.
          state._pendingRender = true;
          if (autoMsg()) autoMsg().textContent = 'Param\u00e8tres enregistr\u00e9s. Recalcul termin\u00e9 (affichage mis \u00e0 jour au prochain affichage).';
          return;
        }
        // Recalc already returned fresh comparison; reload lists only (no second compare call).
        await load(false, true);
        if (onChanged) await onChanged();
      } catch (e) {
        state.error = e?.data?.detail || e?.message || 'Erreur de recalcul';
        state.loading = false;
        render();
      } finally {
        state.busy = false;
        if (state._recalcPending) { state._recalcPending = false; scheduleRecalc(300); }
      }
    };
    const scheduleRecalc = (delay = 1200) => {
      if (state._recalcTimer) clearTimeout(state._recalcTimer);
      state._recalcTimer = setTimeout(() => { state._recalcTimer = null; doRecalc(); }, delay);
    };

    root.querySelectorAll('[data-strategy-select]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const scenarioType = btn.getAttribute('data-strategy-select');
        const strat = (state.strategies || []).find(s => s.scenario_type === scenarioType);
        if (!strat) { state.selectedScenario = scenarioType; render(); return; }
        try {
          btn.disabled = true;
          await selectStrategy(roadbook.id, strat.id, scenarioType);
          state.selectedScenario = scenarioType;
          // selectStrategy already recalculated server-side; refresh lists + comparison (read/compute, no double persist)
          state.comparison = await compareRoadbookStrategies(roadbook.id, { recompute: false }).catch(() => state.comparison);
          await load(false, true);
          if (onChanged) await onChanged();
        } catch (e) {
          state.error = e?.data?.detail || e?.message || 'Erreur de sélection';
          render();
        }
      });
    });

    const cpMsg = () => root.querySelector('[data-cp-editor-msg]');
    const cpRows = () => Array.from(root.querySelectorAll('[data-cp-row]'));
    const readCpRow = (row) => {
      const get = (name) => row.querySelector(`[data-cp-field="${name}"]`);
      const val = (name) => { const el = get(name); return el ? el.value : ''; };
      const numOrNull = (name) => { const v = val(name); return v === '' ? null : Number(v); };
      return {
        nom: (val('nom').trim() || 'Checkpoint').toUpperCase(),
        km_cumule: numOrNull('km_cumule'),
        km_depuis_precedent: numOrNull('km_depuis_precedent'),
        dplus_depuis_precedent: numOrNull('dplus_depuis_precedent'),
        dminus_depuis_precedent: numOrNull('dminus_depuis_precedent'),
        has_ravitaillement: !!get('has_ravitaillement')?.checked,
        temps_arret_prevu_min: numOrNull('temps_arret_prevu_min'),
        stop_duration_min: numOrNull('temps_arret_prevu_min'),
        barrier_time_min_from_start: (() => { const el = get('barrier_time_min_from_start'); const off = get('barrier_day_offset'); return el ? barrierClockToMinFromStart(el.value, state.roadbook.date_heure_depart, off ? off.value : 0) : null; })(),
        notes: val('notes') || null,
      };
    };
    const validateBarrierInputs = (rows) => {
      const invalid = rows.map(row => row.querySelector('[data-cp-field="barrier_time_min_from_start"]'))
        .filter(input => input && input.value.trim() && hhmmToMin(input.value) === null);
      rows.forEach(row => {
        const input = row.querySelector('[data-cp-field="barrier_time_min_from_start"]');
        if (input) input.setAttribute('aria-invalid', String(invalid.includes(input)));
      });
      if (invalid.length) {
        if (cpMsg()) cpMsg().textContent = 'Barrière invalide : saisis une durée au format HH:MM (ex. 24:30). Aucun checkpoint n’a été enregistré.';
        invalid[0].focus();
        return false;
      }
      return true;
    };

    root.querySelector('[data-cp-add-row]')?.addEventListener('click', async () => {
      const btn = root.querySelector('[data-cp-add-row]');
      if (btn) btn.disabled = true;
      try {
        const last = state.checkpoints[state.checkpoints.length - 1];
        const ord = state.checkpoints.length;
        const payload = { nom: `CP ${ord + 1}`, ord_idx: ord, km_cumule: last?.km_cumule != null ? Number(last.km_cumule) + 1 : ord, km_depuis_precedent: 1, dplus_depuis_precedent: 0, dminus_depuis_precedent: 0, has_ravitaillement: false, temps_arret_prevu_min: 0 };
        const existing = await listCheckpoints(roadbook.id);
        const full = [...(Array.isArray(existing)?existing:[]), payload].map((c,i)=>({
          nom: c.nom || `CP ${i+1}`, km_cumule: c.km_cumule ?? null, km_depuis_precedent: c.km_depuis_precedent ?? null,
          dplus_depuis_precedent: c.dplus_depuis_precedent ?? null, dminus_depuis_precedent: c.dminus_depuis_precedent ?? null,
          has_ravitaillement: !!c.has_ravitaillement, assistance_personnelle_autorisee: !!c.assistance_personnelle_autorisee,
          recuperer_sac_possible: !!c.recuperer_sac_possible, temps_arret_prevu_min: c.temps_arret_prevu_min ?? null,
          stop_duration_min: c.stop_duration_min ?? c.temps_arret_prevu_min ?? null, barrier_time_min_from_start: c.barrier_time_min_from_start ?? null,
          barrier_time_at: c.barrier_time_at ?? null, ord_idx: i, notes: c.notes ?? null,
        }));
        await createCheckpoint(roadbook.id, full);
        if (cpMsg()) cpMsg().textContent = 'Checkpoint ajouté.';
        state.focusLastCheckpoint = true;
        await load(false, true);
        scheduleRecalc(800);
      } catch (e) {
        if (cpMsg()) cpMsg().textContent = `Erreur ajout: ${e?.data?.detail || e?.message || 'inconnue'}`;
        if (btn) btn.disabled = false;
      }
    });

    // Save all checkpoints (manual save, no auto-save on field change)
    root.querySelector('[data-cp-save-all]')?.addEventListener('click', async () => {
      const btn = root.querySelector('[data-cp-save-all]');
      const rows = Array.from(cpTbody?.querySelectorAll('tr[data-cp-row]') || []);
      if (!validateBarrierInputs(rows)) return;
      if (btn) { btn.disabled = true; btn.textContent = 'Enregistrement...'; }
      try {
        const full = rows.map((row, i) => {
          const id = Number(row.getAttribute('data-cp-row'));
          const base = (state.checkpoints || []).find(c => Number(c.id) === id) || {};
          const fromRow = readCpRow(row);
          return {
            nom: fromRow.nom || base.nom || `CP ${i + 1}`,
            km_cumule: fromRow.km_cumule ?? base.km_cumule ?? null,
            km_depuis_precedent: fromRow.km_depuis_precedent ?? base.km_depuis_precedent ?? null,
            dplus_depuis_precedent: fromRow.dplus_depuis_precedent ?? base.dplus_depuis_precedent ?? null,
            dminus_depuis_precedent: fromRow.dminus_depuis_precedent ?? base.dminus_depuis_precedent ?? null,
            has_ravitaillement: !!fromRow.has_ravitaillement,
            assistance_personnelle_autorisee: !!base.assistance_personnelle_autorisee,
            recuperer_sac_possible: !!base.recuperer_sac_possible,
            temps_arret_prevu_min: fromRow.temps_arret_prevu_min ?? null,
            stop_duration_min: fromRow.stop_duration_min ?? fromRow.temps_arret_prevu_min ?? null,
            barrier_time_min_from_start: fromRow.barrier_time_min_from_start ?? null,
            barrier_time_at: base.barrier_time_at ?? null,
            ord_idx: i,
            notes: fromRow.notes ?? base.notes ?? null,
          };
        });
        // Recompute km_cumule from km_depuis_precedent in current visual order.
        let cum = 0;
        for (let i = 0; i < full.length; i++) {
          const segRaw = full[i].km_depuis_precedent;
          const seg = (segRaw === null || segRaw === undefined || segRaw === '') ? null : Number(segRaw);
          if (seg !== null && Number.isFinite(seg)) {
            cum = (i === 0) ? seg : (cum + seg);
            full[i].km_cumule = Math.round(cum * 100) / 100;
            full[i].km_depuis_precedent = Math.round(seg * 100) / 100;
          } else if (full[i].km_cumule != null && full[i].km_cumule !== '' && Number.isFinite(Number(full[i].km_cumule))) {
            const prevCum = i === 0 ? 0 : cum;
            cum = Number(full[i].km_cumule);
            full[i].km_depuis_precedent = Math.max(0, Math.round((cum - prevCum) * 100) / 100);
            full[i].km_cumule = Math.round(cum * 100) / 100;
          }
        }
        await createCheckpoint(roadbook.id, full);
        try { state.comparison = await recalculateRoadbook(roadbook.id, { persist: true }); } catch (_) {}
        await load(true, true);
        const msg = root.querySelector('[data-cp-editor-msg]') || cpMsg();
        if (msg) msg.textContent = 'Checkpoints enregistres.';
      } catch (e) {
        if (cpMsg()) cpMsg().textContent = `Erreur sauvegarde: ${e?.data?.detail || e?.message || 'inconnue'}`;
        if (btn) { btn.disabled = false; btn.textContent = 'Enregistrer'; }
      }
    });

    root.querySelectorAll('[data-cp-delete]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = Number(btn.getAttribute('data-cp-delete'));
        if (!window.confirm('Supprimer ce checkpoint ?')) return;
        btn.disabled = true;
        try {
          await deleteCheckpoint(roadbook.id, id);
          if (cpMsg()) cpMsg().textContent = 'Checkpoint supprimé.';
          await load(Boolean(state.comparison));
          scheduleRecalc(800);
        } catch (e) {
          if (cpMsg()) cpMsg().textContent = `Erreur suppression: ${e?.data?.detail || e?.message || 'inconnue'}`;
          btn.disabled = false;
        }
      });
    });


    // Drag-and-drop reorder for checkpoint rows (pointer events, works mouse + touch)
    const cpTbody = root.querySelector('#cp-tbody');
    if (cpTbody) {
      let dragRow = null;
      let dragStartY = 0;
      let dragMoved = false;
      const clearDragStyles = () => {
        cpTbody.querySelectorAll('tr[data-cp-row]').forEach(tr => { tr.style.opacity = ''; tr.style.borderTop = ''; tr.style.borderBottom = ''; });
      };
      const rowIdsInOrder = () => Array.from(cpTbody.querySelectorAll('tr[data-cp-row]')).map(tr => Number(tr.getAttribute('data-cp-row'))).filter(Boolean);
      const persistCheckpointOrder = async (orderedIds) => {
        if (!validateBarrierInputs(cpRows())) return;
        if (cpMsg()) cpMsg().textContent = "Enregistrement de l'ordre...";
        try {
          const rowsById = new Map();
          cpTbody.querySelectorAll('tr[data-cp-row]').forEach(r => rowsById.set(Number(r.getAttribute('data-cp-row')), r));
          const full = orderedIds.map((id, i) => {
            const row = rowsById.get(id);
            const base = (state.checkpoints || []).find(c => Number(c.id) === Number(id)) || {};
            const fromRow = row ? readCpRow(row) : {};
            return {
              nom: fromRow.nom || base.nom || CP ,
              km_cumule: fromRow.km_cumule ?? base.km_cumule ?? null,
              km_depuis_precedent: fromRow.km_depuis_precedent ?? base.km_depuis_precedent ?? null,
              dplus_depuis_precedent: fromRow.dplus_depuis_precedent ?? base.dplus_depuis_precedent ?? null,
              dminus_depuis_precedent: fromRow.dminus_depuis_precedent ?? base.dminus_depuis_precedent ?? null,
              has_ravitaillement: !!fromRow.has_ravitaillement,
              assistance_personnelle_autorisee: !!base.assistance_personnelle_autorisee,
              recuperer_sac_possible: !!base.recuperer_sac_possible,
              temps_arret_prevu_min: fromRow.temps_arret_prevu_min ?? null,
              stop_duration_min: fromRow.stop_duration_min ?? fromRow.temps_arret_prevu_min ?? null,
              barrier_time_min_from_start: fromRow.barrier_time_min_from_start ?? null,
              barrier_time_at: base.barrier_time_at ?? null,
              ord_idx: i,
              notes: fromRow.notes ?? base.notes ?? null,
            };
          });
          // Recompute km_cumule from km_depuis_precedent in the new visual order (preserve segment distances).
          let cum = 0;
          for (let i = 0; i < full.length; i++) {
            const segRaw = full[i].km_depuis_precedent;
            const seg = (segRaw === null || segRaw === undefined || segRaw === '') ? null : Number(segRaw);
            if (seg !== null && Number.isFinite(seg)) {
              cum = (i === 0) ? seg : (cum + seg);
              full[i].km_cumule = Math.round(cum * 100) / 100;
              full[i].km_depuis_precedent = Math.round(seg * 100) / 100;
            } else if (full[i].km_cumule != null && full[i].km_cumule !== '' && Number.isFinite(Number(full[i].km_cumule))) {
              const prevCum = i === 0 ? 0 : cum;
              cum = Number(full[i].km_cumule);
              full[i].km_depuis_precedent = Math.max(0, Math.round((cum - prevCum) * 100) / 100);
              full[i].km_cumule = Math.round(cum * 100) / 100;
            }
          }
          await createCheckpoint(roadbook.id, full);
          // Single silent refresh + recalc (avoid multiple reload flashes)
          try {
            state.comparison = await recalculateRoadbook(roadbook.id, { persist: true });
          } catch (_) { /* recalc error shown on next load */ }
          await load(true, true);
          if (cpMsg()) cpMsg().textContent = 'Ordre des checkpoints mis a jour.';
        } catch (e) {
          if (cpMsg()) cpMsg().textContent = `Erreur reordonnancement: ${e?.data?.detail || e?.message || 'inconnue'}`;
          await load(Boolean(state.comparison), true);
        }
      };

      const updateKeyboardOrderControls = () => {
        cpRows().forEach((row, index, rows) => {
          const up = row.querySelector('[data-cp-move-up]');
          const down = row.querySelector('[data-cp-move-down]');
          if (up) { up.disabled = index === 0; up.setAttribute('aria-label', `Monter checkpoint ${index + 1}`); }
          if (down) { down.disabled = index === rows.length - 1; down.setAttribute('aria-label', `Descendre checkpoint ${index + 1}`); }
          const idxCell = row.querySelector('.cp-idx');
          if (idxCell) idxCell.textContent = String(index + 1);
        });
      };
      root.querySelectorAll('[data-cp-move-up], [data-cp-move-down]').forEach(button => {
        button.addEventListener('click', () => {
          const row = button.closest('tr[data-cp-row]');
          if (!row) return;
          const target = button.hasAttribute('data-cp-move-up') ? row.previousElementSibling : row.nextElementSibling;
          if (!target) return;
          if (button.hasAttribute('data-cp-move-up')) cpTbody.insertBefore(row, target);
          else cpTbody.insertBefore(target, row);
          updateKeyboardOrderControls();
          if (cpMsg()) cpMsg().textContent = 'Ordre modifié (non enregistré). Clique sur Enregistrer.';
        });
      });
      updateKeyboardOrderControls();

      cpTbody.querySelectorAll('[data-cp-drag]').forEach((handle) => {
        handle.addEventListener('pointerdown', (e) => {
          if (e.button !== 0) return;
          const row = handle.closest('tr[data-cp-row]');
          if (!row) return;
          dragRow = row;
          dragStartY = e.clientY;
          dragMoved = false;
          row.style.opacity = '0.5';
          try { handle.setPointerCapture(e.pointerId); } catch {}
          e.preventDefault();
        });
        handle.addEventListener('pointermove', (e) => {
          if (!dragRow) return;
          const dy = Math.abs(e.clientY - dragStartY);
          if (dy > 6) dragMoved = true;
          if (!dragMoved) return;
          const rows = Array.from(cpTbody.querySelectorAll('tr[data-cp-row]')).filter(r => r !== dragRow);
          clearDragStyles();
          dragRow.style.opacity = '0.5';
          let placed = false;
          for (const r of rows) {
            const rect = r.getBoundingClientRect();
            const mid = rect.top + rect.height / 2;
            if (e.clientY < mid) {
              r.style.borderTop = '2px solid #2563eb';
              cpTbody.insertBefore(dragRow, r);
              placed = true;
              break;
            }
          }
          if (!placed && rows.length) {
            const last = rows[rows.length - 1];
            last.style.borderBottom = '2px solid #2563eb';
            cpTbody.appendChild(dragRow);
          }
          Array.from(cpTbody.querySelectorAll('tr[data-cp-row]')).forEach((tr, i) => {
            const idxCell = tr.querySelector('.cp-idx');
            if (idxCell) idxCell.textContent = String(i + 1);
          });
        });
        const endDrag = async (e) => {
          if (!dragRow) return;
          const row = dragRow;
          dragRow = null;
          clearDragStyles();
          row.style.opacity = '';
          try { handle.releasePointerCapture(e.pointerId); } catch {}
          if (!dragMoved) return;
          const ids = rowIdsInOrder();
          const before = (state.checkpoints || []).map(c => Number(c.id));
          const changed = ids.length === before.length && ids.some((v, i) => v !== before[i]);
          if (changed && cpMsg()) cpMsg().textContent = 'Ordre modifie (non enregistre). Clique sur Enregistrer.';
        };
        handle.addEventListener('pointerup', endDrag);
        handle.addEventListener('pointercancel', (e) => {
          dragRow = null;
          clearDragStyles();
          try { handle.releasePointerCapture(e.pointerId); } catch {}
        });
      });
    }
    const segMsg = () => root.querySelector('[data-seg-editor-msg]');
    const readSegRow = (row) => {
      const get = (name) => row.querySelector(`[data-seg-field="${name}"]`);
      const val = (name) => { const el = get(name); return el ? el.value : ''; };
      return {
        name: strOrNull(val('name')),
        movement_mode: strOrNull(val('movement_mode')),
        terrain_type: strOrNull(val('terrain_type')),
        difficulty: strOrNull(val('difficulty')),
        intensity: strOrNull(val('intensity')),
        altitude_start_m: valOrNull(val('altitude_start_m')),
        altitude_end_m: valOrNull(val('altitude_end_m')),
        fatigue_score: valOrNull(val('fatigue_score')),
        night_factor_applied: valOrNull(val('night_factor_applied')),
        notes: strOrNull(val('notes')),
      };
    };

    // Auto-save segments on change (debounced) + auto recalc
    const segTimers = new Map();
    const saveSegmentRow = async (id, row) => {
      const status = root.querySelector(`[data-seg-status="${id}"]`);
      if (status) status.textContent = '…';
      try {
        await updateSegment(roadbook.id, id, readSegRow(row));
        if (status) status.textContent = 'OK';
        if (segMsg()) segMsg().textContent = 'Segment enregistré.';
        scheduleRecalc(1500);
      } catch (e) {
        if (status) status.textContent = 'Erreur';
        if (segMsg()) segMsg().textContent = `Erreur sauvegarde segment: ${e?.data?.detail || e?.message || 'inconnue'}`;
      }
    };
    const scheduleSegmentSave = (id, row, delay = 600) => {
      const prev = segTimers.get(id);
      if (prev) clearTimeout(prev);
      segTimers.set(id, setTimeout(() => { segTimers.delete(id); saveSegmentRow(id, row); }, delay));
    };
    root.querySelectorAll('[data-seg-row]').forEach((row) => {
      const id = Number(row.getAttribute('data-seg-row'));
      if (!id) return;
      row.querySelectorAll('[data-seg-field]').forEach((input) => {
        input.addEventListener('change', () => {
          if (segMsg()) segMsg().textContent = '';
          scheduleSegmentSave(id, row, 0);
        });
      });
    });

    const nutMsg = () => root.querySelector('[data-nut-editor-msg]');
    // Nutrition suggestion overrides (editable per group)
    const _nutStrat = (state.strategies || []).find(s => s.name === state.selectedScenario) || (state.strategies || []).find(s => s.is_selected) || (state.strategies || [])[0] || null;
    const _nutStratKey = String(_nutStrat?.id || state.selectedScenario || '');
    if (state._nutSugOverrides === undefined || state._nutSugOverridesScenario !== _nutStratKey) {
      state._nutSugOverrides = { ...(((_nutStrat?.parameters_json || {}).nutrition_group_suggestions) || {}) };
      state._nutSugOverridesScenario = _nutStratKey;
    }
    root.querySelectorAll('[data-sug-edit]').forEach(ta => {
      ta.addEventListener('input', () => {
        const k = ta.getAttribute('data-sug-edit');
        state._nutSugOverrides = { ...(state._nutSugOverrides || {}), [k]: ta.value };
        const stEl = root.querySelector(`[data-sug-status="${CSS.escape(k)}"]`);
        if (stEl) stEl.textContent = 'Modifié...';
        clearTimeout(ta._sugTimer);
        ta._sugTimer = setTimeout(async () => {
          try {
            const strat = (state.strategies || []).find(s => s.name === state.selectedScenario) || (state.strategies || []).find(s => s.is_selected) || (state.strategies || [])[0];
            if (!strat) return;
            const params = { ...(strat.parameters_json || {}), nutrition_group_suggestions: { ...((strat.parameters_json||{}).nutrition_group_suggestions||{}), ...(state._nutSugOverrides||{}) } };
            await updateStrategy(roadbook.id, strat.id, { parameters_json: params });
            strat.parameters_json = params;
            if (stEl) stEl.textContent = 'Suggestion sauvegardée';
          } catch (e) {
            if (stEl) stEl.textContent = `Erreur: ${e?.data?.detail || e?.message || 'inconnue'}`;
          }
        }, 800);
      });
    });
    root.querySelectorAll('[data-sug-reset]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const k = btn.getAttribute('data-sug-reset');
        const ta = root.querySelector(`[data-sug-edit="${CSS.escape(k)}"]`);
        const auto = ta?.getAttribute('data-sug-auto') || '';
        const next = { ...(state._nutSugOverrides || {}) };
        delete next[k];
        state._nutSugOverrides = next;
        if (ta) ta.value = auto;
        const stEl = root.querySelector(`[data-sug-status="${CSS.escape(k)}"]`);
        if (stEl) stEl.textContent = 'Réinitialisation...';
        try {
          const strat = (state.strategies || []).find(s => s.name === state.selectedScenario) || (state.strategies || []).find(s => s.is_selected) || (state.strategies || [])[0];
          if (!strat) return;
          const m = { ...((strat.parameters_json||{}).nutrition_group_suggestions||{}) };
          delete m[k];
          const params = { ...(strat.parameters_json || {}), nutrition_group_suggestions: m };
          await updateStrategy(roadbook.id, strat.id, { parameters_json: params });
          strat.parameters_json = params;
          render();
        } catch (e) {
          if (stEl) stEl.textContent = `Erreur: ${e?.data?.detail || e?.message || 'inconnue'}`;
        }
      });
    });

    root.querySelectorAll('[data-nut-save]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const segmentId = Number(btn.getAttribute('data-nut-save'));
        const row = root.querySelector(`[data-nut-row="${segmentId}"]`);
        if (!row) return;
        btn.disabled = true;
        const nutId = row.getAttribute('data-nut-id');
        const get = (name) => row.querySelector(`[data-nut-field="${name}"]`)?.value ?? '';
        const payload = {
          segment_id: segmentId,
          duree_estimee_min: valOrNull(get('duree_estimee_min')),
          eau_ml: valOrNull(get('eau_ml')) != null ? Math.round(valOrNull(get('eau_ml'))) : null,
          glucides_g: valOrNull(get('glucides_g')),
          sodium_mg: valOrNull(get('sodium_mg')),
          produits_recommandes: strOrNull(get('produits_recommandes')),
        };
        try {
          if (nutId) await updateNutritionSegment(roadbook.id, Number(nutId), payload);
          else await createNutritionSegment(roadbook.id, payload);
          state.nutritionMsg = 'Nutrition segment enregistrée.';
          await load(Boolean(state.comparison));
        } catch (e) {
          if (nutMsg()) nutMsg().textContent = `Erreur nutrition: ${e?.data?.detail || e?.message || 'inconnue'}`;
          btn.disabled = false;
        }
      });
    });

    const nutActualMsg = () => root.querySelector('#nut-actual-msg');
    root.querySelectorAll('[data-nut-detail]').forEach(btn => {
      btn.addEventListener('click', () => {
        const k = String(btn.getAttribute('data-nut-detail'));
        state.nutActualDetail = { ...(state.nutActualDetail || {}), [k]: !state.nutActualDetail?.[k] };
        render();
      });
    });

    // Real-time update of nutrition strategy summary planned totals when detail inputs change
    const updateSugSummaryFromInputs = () => {
      root.querySelectorAll('[data-sug-row]').forEach(row => {
        const ids = (row.getAttribute('data-sug-segids') || '').split(',').map(x=>Number(x)).filter(Boolean);
        if (!ids.length) return;
        let water=0, carbs=0, sodium=0, durMin=0;
        ids.forEach(id => {
          const r = root.querySelector(`[data-nut-row="${id}"]`);
          if (!r) return;
          const g = (name) => { const v = r.querySelector(`[data-nut-field="${name}"]`)?.value; const n = Number(v); return (v !== '' && v != null && Number.isFinite(n)) ? n : 0; };
          const d = g('duree_estimee_min');
          durMin += d;
          water += g('eau_ml');
          carbs += g('glucides_g');
          sodium += g('sodium_mg');
        });
        const set = (attr, val) => { const el = row.querySelector(`[${attr}]`); if (el) el.textContent = String(Math.round(val)); };
        set('data-sug-planned-water', water);
        set('data-sug-planned-carbs', carbs);
        set('data-sug-planned-sodium', sodium);
        const durCell = row.querySelector('[data-sug-dur]'); if (durCell) durCell.textContent = `${Math.round(durMin)} min`;
      });
    };
    root.querySelectorAll('[data-nut-field]').forEach(inp => {
      inp.addEventListener('input', updateSugSummaryFromInputs);
      inp.addEventListener('change', updateSugSummaryFromInputs);
    });

    // +/- and checkbox behavior for actual nutrition groups
    root.querySelectorAll('[data-actual-group]').forEach(group => {
      const syncRow = (pid, opts = {}) => {
        const qtyInput = group.querySelector(`[data-actual-qty="${CSS.escape(String(pid))}"]`);
        const chk = group.querySelector(`[data-actual-check="${CSS.escape(String(pid))}"]`);
        if (!qtyInput || !chk) return;
        const v = Math.max(0, Math.round(Number(qtyInput.value || 0) || 0));
        qtyInput.value = String(v);
        if (opts.forceChecked !== undefined) chk.checked = !!opts.forceChecked;
        // checked = entered (can be 0). unchecked = not entered.
        const entered = chk.checked;
        qtyInput.style.opacity = entered ? '1' : '.55';
        const row = chk.closest('[data-actual-item]');
        if (row) row.style.background = !entered ? '#fff' : (v > 0 ? '#f0fdf4' : '#fff7ed');
      };
      group.querySelectorAll('[data-actual-inc]').forEach(btn => {
        btn.addEventListener('click', () => {
          const pid = btn.getAttribute('data-actual-inc');
          const qtyInput = group.querySelector(`[data-actual-qty="${CSS.escape(String(pid))}"]`);
          if (!qtyInput) return;
          qtyInput.value = String(Math.max(0, Math.round(Number(qtyInput.value || 0) || 0)) + 1);
          syncRow(pid, { forceChecked: true });
        });
      });
      group.querySelectorAll('[data-actual-dec]').forEach(btn => {
        btn.addEventListener('click', () => {
          const pid = btn.getAttribute('data-actual-dec');
          const qtyInput = group.querySelector(`[data-actual-qty="${CSS.escape(String(pid))}"]`);
          if (!qtyInput) return;
          const next = Math.max(0, Math.round(Number(qtyInput.value || 0) || 0) - 1);
          qtyInput.value = String(next);
          syncRow(pid, { forceChecked: true }); // remains entered even at 0
        });
      });
      group.querySelectorAll('[data-actual-check]').forEach(chk => {
        chk.addEventListener('change', () => {
          const pid = chk.getAttribute('data-actual-check');
          const qtyInput = group.querySelector(`[data-actual-qty="${CSS.escape(String(pid))}"]`);
          if (!qtyInput) return;
          if (chk.checked && (Math.round(Number(qtyInput.value || 0) || 0) <= 0)) qtyInput.value = '1';
          // if unchecked -> not entered (keep value but mark not entered; save will ignore)
          syncRow(pid, { forceChecked: chk.checked });
        });
      });
      group.querySelectorAll('[data-actual-qty]').forEach(inp => {
        inp.addEventListener('input', () => {
          const pid = inp.getAttribute('data-actual-qty');
          const chk = group.querySelector(`[data-actual-check="${CSS.escape(String(pid))}"]`);
          syncRow(pid, { forceChecked: chk ? chk.checked : true });
        });
      });
    });

    // Auto-save real nutrition (no manual save button, no recalc/compare/full reload)
    const _nutSaveTimers = new Map();
    const _nutSaveInflight = new Map();

    const collectActualFromGroup = (group) => {
      const items = {};
      group.querySelectorAll('[data-actual-qty]').forEach(inp => {
        const pid = inp.getAttribute('data-actual-qty');
        const chk = group.querySelector(`[data-actual-check="${CSS.escape(String(pid))}"]`);
        const entered = !!chk?.checked;
        if (!entered) return; // not entered => absent
        const qty = Math.max(0, Math.round(Number(inp.value || 0) || 0));
        items[String(pid)] = qty; // 0 is valid (explicitly entered as 0)
      });
      const notes = strOrNull(group.querySelector('[data-actual-notes]')?.value ?? '');
      return { items, notes };
    };

    const applyActualToState = (group) => {
      if (!group) return;
      const segmentId = Number(group.getAttribute('data-segment-id'));
      if (!Number.isFinite(segmentId)) return;
      const actual = collectActualFromGroup(group);
      const nutId = group.getAttribute('data-nut-id');
      const idx = (state.nutrition || []).findIndex(x => Number(x.segment_id) === segmentId);
      const merged = { ...(idx >= 0 ? state.nutrition[idx] : {}), segment_id: segmentId, actual_plan_json: actual };
      if (nutId && !merged.id) merged.id = Number(nutId);
      if (idx >= 0) state.nutrition[idx] = merged; else (state.nutrition = state.nutrition || []).push(merged);
      state.nutActualMsg = '';
      return actual;
    };

    const queueActualSave = (group, delay = 700) => {
      if (!group) return;
      const gi = group.getAttribute('data-actual-group') || '';
      state.nutActualMsg = 'Enregistrement…';
      const statusEl = root.querySelector(`[data-actual-status="${gi}"]`) || nutActualMsg();
      if (statusEl) statusEl.textContent = 'Enregistrement…';
      const prev = _nutSaveTimers.get(gi);
      if (prev) clearTimeout(prev);
      _nutSaveTimers.set(gi, setTimeout(async () => {
        _nutSaveTimers.delete(gi);
        // serialize per group
        const prevInflight = _nutSaveInflight.get(gi) || Promise.resolve();
        const job = prevInflight.catch(() => {}).then(async () => {
          const nutId = group.getAttribute('data-nut-id');
          const segmentId = Number(group.getAttribute('data-segment-id'));
          const actual = collectActualFromGroup(group);
          let saved;
          if (nutId) {
            saved = await updateNutritionSegment(roadbook.id, Number(nutId), { actual_plan_json: actual });
          } else {
            saved = await createNutritionSegment(roadbook.id, { segment_id: segmentId, actual_plan_json: actual });
          }
          const segIdNum = Number(segmentId);
          const idx = (state.nutrition || []).findIndex(x => Number(x.segment_id) === segIdNum);
          const merged = { ...(idx >= 0 ? state.nutrition[idx] : {}), ...(saved || {}), segment_id: segIdNum, actual_plan_json: actual };
          if (idx >= 0) state.nutrition[idx] = merged; else (state.nutrition = state.nutrition || []).push(merged);
          if (merged.id) group.setAttribute('data-nut-id', String(merged.id));
          state.nutActualMsg = 'Enregistré automatiquement';
          const s = root.querySelector(`[data-actual-status="${gi}"]`) || nutActualMsg();
          if (s) s.textContent = state.nutActualMsg;
        }).catch((e) => {
          state.nutActualMsg = `Erreur enregistrement: ${e?.data?.detail || e?.message || 'inconnue'}`;
          const s = root.querySelector(`[data-actual-status="${gi}"]`) || nutActualMsg();
          if (s) s.textContent = state.nutActualMsg;
        });
        _nutSaveInflight.set(gi, job);
        await job;
      }, delay));
    };

    // Bind auto-save triggers on actual nutrition groups
    root.querySelectorAll('[data-actual-group]').forEach(group => {
      group.querySelectorAll('[data-actual-qty],[data-actual-notes]').forEach(inp => {
        inp.addEventListener('input', () => { applyActualToState(group); queueActualSave(group, 800); });
        inp.addEventListener('change', () => { applyActualToState(group); queueActualSave(group, 0); render(); });
      });
      group.querySelectorAll('[data-actual-check],[data-actual-inc],[data-actual-dec]').forEach(el => {
        el.addEventListener('click', () => { applyActualToState(group); queueActualSave(group, 250); render(); });
        el.addEventListener('change', () => { applyActualToState(group); queueActualSave(group, 250); render(); });
      });
    });
    // Params tab handlers
    const paramsMsg = () => root.querySelector('#params-editor-msg');
    const getScenario = (name) => (state.strategies || []).find(s => s.scenario_type === name) || null;
    const DEFAULT_COEFFS = { lt3: 6.75, b3_6: 7.5, b6_10: 9.5, b10_15: 12.0, b15_plus: 15.0 };
    const DEFAULT_COEFFS_DESC = { lt3: 5.5, b3_6: 6.0, b6_10: 7.0, b10_15: 9.0, b15_plus: 11.0 };
    const DEFAULTS = {
      prudent:   { pace_multiplier:1.10, fatigue_base_pct_per_hour:2.0, fatigue_dplus_pct_per_1000m:1.0, night_slowdown_pct:8.0, night_start_hour:21, night_end_hour:6, walk_grade_up_pct_threshold:12.0, walk_speed_kmh:4.0, stop_multiplier:1.15, coeffs_min_per_km:{...DEFAULT_COEFFS} },
      equilibre: { pace_multiplier:1.00, fatigue_base_pct_per_hour:1.2, fatigue_dplus_pct_per_1000m:0.6, night_slowdown_pct:5.0, night_start_hour:21, night_end_hour:6, walk_grade_up_pct_threshold:15.0, walk_speed_kmh:4.2, stop_multiplier:1.00, coeffs_min_per_km:{...DEFAULT_COEFFS} },
      ambitieux: { pace_multiplier:0.93, fatigue_base_pct_per_hour:0.8, fatigue_dplus_pct_per_1000m:0.3, night_slowdown_pct:3.0, night_start_hour:21, night_end_hour:6, walk_grade_up_pct_threshold:18.0, walk_speed_kmh:4.5, stop_multiplier:0.90, coeffs_min_per_km:{...DEFAULT_COEFFS} },
    };
    root.querySelectorAll('[data-param-step]').forEach(btn => {
      btn.addEventListener('click', () => {
        const scenario = btn.getAttribute('data-param-step');
        const key = btn.getAttribute('data-param-key');
        const delta = Number(btn.getAttribute('data-param-delta') || 0);
        const input = root.querySelector(`[data-param-input="${scenario}"][data-param-key="${key}"]`);
        if (!input) return;
        if (input.getAttribute('data-pace-input') === '1') {
          const curMin = parsePaceMinSec(input.value);
          const curSec = Number.isFinite(curMin) ? Math.round(curMin * 60) : 0;
          let nextSec = curSec + delta; // delta is seconds for pace
          nextSec = Math.max(60, Math.min(80 * 60, nextSec));
          input.value = fmtPaceInput(nextSec / 60);
          input.dispatchEvent(new Event('change', { bubbles: true }));
          return;
        }
        const step = Number(input.step || 1);
        const min = input.min === '' ? -Infinity : Number(input.min);
        const max = input.max === '' ? Infinity : Number(input.max);
        const cur = input.value === '' ? 0 : Number(input.value);
        let next = (Number.isFinite(cur) ? cur : 0) + delta;
        const decimals = (String(step).split('.')[1] || '').length;
        next = Number(next.toFixed(Math.max(decimals, 0)));
        next = Math.min(max, Math.max(min, next));
        input.value = String(next);
        input.dispatchEvent(new Event('change', { bubbles: true }));
      });
    });
    root.querySelectorAll('[data-param-reset]').forEach(btn => {
      btn.addEventListener('click', () => {
        const scenario = btn.getAttribute('data-param-reset');
        const card = root.querySelector(`[data-param-card="${scenario}"]`);
        if (!card) return;
        const setVal = (scope, key, val) => {
          const input = card.querySelector(`[data-param-input="${scope}"][data-param-key="${key}"]`);
          if (!input) return;
          if (input.getAttribute('data-pace-input') === '1') input.value = fmtPaceInput(Number(val));
          else input.value = String(val);
        };
                const defs = DEFAULTS[scenario];
        if (!defs) return;
        ['pace_multiplier','fatigue_base_pct_per_hour','fatigue_dplus_pct_per_1000m','night_slowdown_pct','night_start_hour','night_end_hour','walk_grade_up_pct_threshold','walk_speed_kmh','stop_multiplier'].forEach(k => setVal(scenario, k, defs[k]));
        const D = (typeof DEFAULT_COEFFS_DESC!=='undefined') ? DEFAULT_COEFFS_DESC : {lt3:5.5,b3_6:6.0,b6_10:7.0,b10_15:9.0,b15_plus:11.0};
        for (const [k,v] of Object.entries(DEFAULT_COEFFS)) setVal(scenario,'coeff_'+k, v);
        for (const [k,v] of Object.entries(D)) setVal(scenario,'coeff_desc_'+k, v);
        if (paramsMsg()) paramsMsg().textContent = `Valeurs par defaut reappliquees pour ${scenario} (non enregistrees).`;
      });
    });
    root.querySelectorAll('[data-param-tab]').forEach(btn => {
      btn.addEventListener('click', () => {
        const name = btn.getAttribute('data-param-tab');
        if (name !== 'equilibre' && name !== 'ambitieux') return;
        state.selectedScenario = name;
        render();
      });
    });

    root.querySelectorAll('[data-param-apply]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const scenario = btn.getAttribute('data-param-apply');
        const key = btn.getAttribute('data-param-key');
        const value = Number(btn.getAttribute('data-param-value'));
        if (!scenario || !key || !Number.isFinite(value)) return;
        // Save as athlete default for future objectives (do NOT overwrite current scenario brut value)
        try {
          const isDesc = key.startsWith('coeff_desc_');
          const bucket = key.replace('coeff_desc_','').replace('coeff_','');
          const payload = isDesc ? { coeffs_desc_min_per_km: { [bucket]: value } } : { coeffs_min_per_km: { [bucket]: value } };
          const prev = btn.textContent;
          btn.disabled = true;
          btn.textContent = '...';
          await updateAthletePaceDefaults(payload);
          btn.textContent = 'Défaut OK';
          setTimeout(() => { btn.textContent = prev; btn.disabled = false; }, 1200);
        } catch (e) {
          btn.textContent = 'Erreur';
          btn.disabled = false;
          setTimeout(() => { btn.textContent = 'Ajuster'; }, 1500);
        }
      });
    });
    // Night hours calculation from date + lat/lon
    const calcSunTimes = (date, lat, lon) => {
      // NOAA solar calculation approximation. Returns {sunrise, sunset} as Date (local-ish in UTC calc) or null.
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
      const mk = (mins) => {
        const d = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate(), 0, 0, 0));
        d.setUTCMinutes(Math.round(mins));
        return d;
      };
      return { sunrise: mk(sunriseMin), sunset: mk(sunsetMin) };
    };

    // Auto-save params (no button). Save on change, debounced.
    // Auto-save params (no button). Save on change, debounced.
    let paramsTimer = null;
    let paramsSavePromise = null;
    const saveParams = async () => {
      const msg = paramsMsg();
      if (msg) msg.textContent = 'Enregistrement…';
      try {
        const existingEq = getScenario('equilibre');
        const existingP = (existingEq?.parameters_json && typeof existingEq.parameters_json === 'object') ? existingEq.parameters_json : {};
        const existingCoeffs = (existingP.coeffs_min_per_km && typeof existingP.coeffs_min_per_km === 'object') ? existingP.coeffs_min_per_km : {};
        const existingCoeffsDesc = (existingP.coeffs_desc_min_per_km && typeof existingP.coeffs_desc_min_per_km === 'object') ? existingP.coeffs_desc_min_per_km : {};
        const _fbNum = (obj, k, def) => { const v = obj?.[k]; return (v != null && Number.isFinite(Number(v)) && Number(v) > 0) ? Number(v) : def; };
        const getCommon = (key, fallback = null) => {
          const input = root.querySelector(`[data-param-input="__common__"][data-param-key="${key}"]`);
          if (!input) return fallback;
          const raw = String(input.value ?? '').trim();
          if (raw === '') return fallback;
          const isPace = input.getAttribute('data-pace-input') === '1';
          const n = isPace ? parsePaceMinSec(raw) : Number(raw);
          return Number.isFinite(n) ? n : fallback;
        };
        const commonNutrition = {
          target_water_ml_per_h: getCommon('target_water_ml_per_h'),
          target_carbs_g_per_h: getCommon('target_carbs_g_per_h'),
          target_sodium_mg_per_h: getCommon('target_sodium_mg_per_h'),
          selected_nutrition_product_ids: Array.from(root.querySelectorAll('[data-nut-product-id]:checked'))
            .map(el => Number(el.getAttribute('data-nut-product-id')))
            .filter(n => Number.isFinite(n)),
        };
        const _descDefs = (typeof DEFAULT_COEFFS_DESC !== 'undefined' ? DEFAULT_COEFFS_DESC : DEFAULT_COEFFS);
        for (const scenario of ['equilibre','ambitieux']) {
          const strat = getScenario(scenario);
          if (!strat) throw new Error(`Strategie ${scenario} introuvable. Lance d'abord un recalcul.`);
          const getVal = (key) => {
            const input = root.querySelector(`[data-param-input="${scenario}"][data-param-key="${key}"]`);
            if (!input || input.value === '') return null;
            const isPace = input.getAttribute('data-pace-input') === '1';
            const n = isPace ? parsePaceMinSec(input.value) : Number(input.value);
            return Number.isFinite(n) ? n : null;
          };
          const existingScenP = (strat?.parameters_json && typeof strat.parameters_json === 'object') ? strat.parameters_json : {};
          const existingScenCoeffs = (existingScenP.coeffs_min_per_km && typeof existingScenP.coeffs_min_per_km === 'object') ? existingScenP.coeffs_min_per_km : {};
          const existingScenCoeffsDesc = (existingScenP.coeffs_desc_min_per_km && typeof existingScenP.coeffs_desc_min_per_km === 'object') ? existingScenP.coeffs_desc_min_per_km : {};
          const scenarioCoeffs = Object.fromEntries(Object.keys(DEFAULT_COEFFS).map(k => [k, getVal('coeff_'+k) ?? _fbNum(existingScenCoeffs, k, DEFAULT_COEFFS[k])]));
          const scenarioCoeffsDesc = Object.fromEntries(Object.keys(_descDefs).map(k => [k, getVal('coeff_desc_'+k) ?? _fbNum(existingScenCoeffsDesc, k, _descDefs[k])]));
          const nightStart = getVal('night_start_hour');
          const nightEnd = getVal('night_end_hour');
          const payload = {
            pace_multiplier: getVal('pace_multiplier'),
            fatigue_base_pct_per_hour: getVal('fatigue_base_pct_per_hour'),
            fatigue_dplus_pct_per_1000m: getVal('fatigue_dplus_pct_per_1000m'),
            night_slowdown_pct: getVal('night_slowdown_pct'),
            walk_grade_up_pct_threshold: getVal('walk_grade_up_pct_threshold'),
            walk_speed_kmh: getVal('walk_speed_kmh'),
            stop_multiplier: getVal('stop_multiplier'),
            parameters_json: {
              ...(strat.parameters_json && typeof strat.parameters_json === 'object' ? strat.parameters_json : {}),
              coeffs_min_per_km: scenarioCoeffs,
              coeffs_desc_min_per_km: scenarioCoeffsDesc,
              pace_multiplier: getVal('pace_multiplier'),
              fatigue_base_pct_per_hour: getVal('fatigue_base_pct_per_hour'),
              fatigue_dplus_pct_per_1000m: getVal('fatigue_dplus_pct_per_1000m'),
              night_slowdown_pct: getVal('night_slowdown_pct'),
              night_start_hour: nightStart,
              night_end_hour: nightEnd,
              night_window: [nightStart ?? 21, nightEnd ?? 6],
              night_enabled: true,
              walk_grade_up_pct_threshold: getVal('walk_grade_up_pct_threshold'),
              walk_speed_kmh: getVal('walk_speed_kmh'),
              stop_multiplier: getVal('stop_multiplier'),
              ...commonNutrition,
            },
          };
          const saved = await updateStrategy(roadbook.id, strat.id, payload);
          if (saved && saved.id) {
            state.strategies = (state.strategies || []).map(st => st.id === saved.id ? { ...st, ...saved } : st);
          }
        }
        state._paramsSaveOk = true;
        if (msg) msg.textContent = 'Paramètres enregistrés. (Recalcule pour mettre à jour les projections)';
        // Auto-recalc désactivé ici: le re-render détruisait les champs en cours d'édition.
      } catch (e) {
        state._paramsSaveOk = false;
        if (msg) msg.textContent = `Erreur paramètres: ${e?.data?.detail || e?.message || 'inconnue'}`;
      }
    };
    const scheduleParamsSave = (delay = 700) => {
      if (paramsTimer) clearTimeout(paramsTimer);
      paramsTimer = setTimeout(() => {
        paramsTimer = null;
        const p = saveParams().catch(() => {});
        paramsSavePromise = p;
        p.finally(() => { if (paramsSavePromise === p) paramsSavePromise = null; });
      }, delay);
    };
    const flushParamsSave = async () => {
      if (paramsTimer) {
        clearTimeout(paramsTimer);
        paramsTimer = null;
        const p = saveParams().catch(() => {});
        paramsSavePromise = p;
        try { await p; } finally { if (paramsSavePromise === p) paramsSavePromise = null; }
        return;
      }
      if (paramsSavePromise) {
        try { await paramsSavePromise; } catch (_) {}
      }
    };

    state._flushParamsSave = flushParamsSave;
    root.querySelectorAll('[data-param-input]').forEach((input) => {
      const isPace = input.getAttribute('data-pace-input') === '1';
      input.addEventListener('change', () => scheduleParamsSave(0));
      // Pace fields are text "m:ss": saving on every keystroke captures partial values
      // and the recalc re-render resets the field mid-edit. Save on blur/change only.
      if (!isPace) {
        input.addEventListener('input', () => scheduleParamsSave(800));
      }
      input.addEventListener('blur', () => {
        if (state._pendingRender) {
          setTimeout(() => {
            if (state._pendingRender && !root?.querySelector('[data-param-input]:focus, [data-coach-input]:focus')) {
              state._pendingRender = false;
              render();
            }
          }, 0);
        }
      });
    });
    root.querySelectorAll('[data-nut-product-id]').forEach((input) => {
      input.addEventListener('change', () => scheduleParamsSave(0));
    });
    root.querySelectorAll('[data-param-step]').forEach((btn) => {
      btn.addEventListener('click', () => scheduleParamsSave(300));
    });
    root.querySelectorAll('[data-param-reset]').forEach((btn) => {
      btn.addEventListener('click', () => scheduleParamsSave(0));
    });

    // Nutrition products catalog CRUD (MVP)
    const nutProdWrap = root.querySelector('#nut-product-form-wrap');
    const nutProdMsg = () => root.querySelector('#nut-product-msg');
    const showNutProdForm = (product = null) => {
      if (!nutProdWrap) return;
      nutProdWrap.style.display = 'block';
      root.querySelector('#nut-product-form-title').textContent = product ? 'Modifier produit' : 'Nouveau produit';
      root.querySelector('#nut-product-id').value = product?.id || '';
      root.querySelector('#nut-product-nom').value = product?.nom || '';
      root.querySelector('#nut-product-type').value = product?.type_produit || '';
      root.querySelector('#nut-product-glucides').value = product?.glucides_g ?? '';
      root.querySelector('#nut-product-sodium').value = product?.sodium_mg ?? '';
      root.querySelector('#nut-product-volume').value = product?.volume_ml ?? '';
      root.querySelector('#nut-product-calories').value = product?.calories ?? '';
      root.querySelector('#nut-product-unit').value = product?.unit_label || '';
      if (nutProdMsg()) nutProdMsg().textContent = '';
    };
    const hideNutProdForm = () => { if (nutProdWrap) nutProdWrap.style.display = 'none'; if (nutProdMsg()) nutProdMsg().textContent = ''; };
    root.querySelector('#btn-nut-product-new')?.addEventListener('click', () => showNutProdForm(null));
    root.querySelector('#btn-nut-product-cancel')?.addEventListener('click', hideNutProdForm);
    root.querySelectorAll('[data-nut-product-edit]').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = Number(btn.getAttribute('data-nut-product-edit'));
        const p = (state.nutritionProducts || []).find(x => Number(x.id) === id);
        if (p) showNutProdForm(p);
      });
    });
    root.querySelectorAll('[data-nut-product-delete]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const id = Number(btn.getAttribute('data-nut-product-delete'));
        const p = (state.nutritionProducts || []).find(x => Number(x.id) === id);
        if (!p) return;
        if (!confirm(`Supprimer le produit "${p.nom || id}" ?`)) return;
        try {
          await deleteNutritionProduct(id);
          state.nutritionProducts = [];
          await load(true, true);
        } catch (e) {
          alert(e?.data?.detail || e?.message || 'Erreur suppression produit');
        }
      });
    });
    root.querySelector('#btn-nut-product-save')?.addEventListener('click', async () => {
      const msg = nutProdMsg();
      const name = (root.querySelector('#nut-product-nom')?.value || '').trim();
      if (!name) { if (msg) msg.textContent = 'Nom requis.'; return; }
      const num = (id) => { const v = root.querySelector(id)?.value; if (v === '' || v == null) return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
      const payload = {
        nom: name,
        type_produit: (root.querySelector('#nut-product-type')?.value || '').trim() || null,
        glucides_g: num('#nut-product-glucides'),
        sodium_mg: num('#nut-product-sodium'),
        volume_ml: num('#nut-product-volume'),
        calories: num('#nut-product-calories'),
        unit_label: (root.querySelector('#nut-product-unit')?.value || '').trim() || null,
      };
      const id = Number(root.querySelector('#nut-product-id')?.value || 0);
      try {
        if (msg) msg.textContent = 'Enregistrement...';
        if (id) await updateNutritionProduct(id, payload);
        else await createNutritionProduct(payload);
        hideNutProdForm();
        state.nutritionProducts = [];
        await load(true, true);
      } catch (e) {
        if (msg) msg.textContent = e?.data?.detail || e?.message || 'Erreur enregistrement produit';
      }
    });

    // Checkpoints: realtime km_cumule <-> km_depuis_precedent + focus after add
    const cpNum = (row, name) => {
      const el = row?.querySelector(`[data-cp-field="${name}"]`);
      if (!el || el.value === '') return null;
      const n = Number(el.value);
      return Number.isFinite(n) ? n : null;
    };
    const cpSet = (row, name, value) => {
      const el = row?.querySelector(`[data-cp-field="${name}"]`);
      if (!el) return;
      if (value == null || !Number.isFinite(value)) { el.value = ''; return; }
      const rounded = Math.round(value * 100) / 100;
      el.value = String(rounded);
    };
    const prevCumule = (row) => {
      const rows = cpRows();
      const idx = rows.indexOf(row);
      if (idx <= 0) return 0;
      const p = cpNum(rows[idx - 1], 'km_cumule');
      return p == null ? 0 : p;
    };
    cpRows().forEach((row) => {
      const nameEl = row.querySelector('[data-cp-field="nom"]');
      if (nameEl) nameEl.addEventListener('input', () => {
        const pos = nameEl.selectionStart;
        const up = nameEl.value.toUpperCase();
        if (nameEl.value !== up) { nameEl.value = up; try { nameEl.setSelectionRange(pos, pos); } catch (_) {} }
      });
      const cumEl = row.querySelector('[data-cp-field="km_cumule"]');
      const segEl = row.querySelector('[data-cp-field="km_depuis_precedent"]');
      if (cumEl) cumEl.addEventListener('input', () => {
        const cum = cpNum(row, 'km_cumule');
        if (cum == null) return;
        cpSet(row, 'km_depuis_precedent', cum - prevCumule(row));
        const rows = cpRows();
        const idx = rows.indexOf(row);
        const next = rows[idx + 1];
        if (next) {
          const nextCum = cpNum(next, 'km_cumule');
          if (nextCum != null) {
            const nextSeg = next.querySelector('[data-cp-field="km_depuis_precedent"]');
            cpSet(next, 'km_depuis_precedent', nextCum - cum);
            if (nextSeg) nextSeg.dispatchEvent(new Event('change', { bubbles: true }));
          }
        }
      });
      if (segEl) segEl.addEventListener('input', () => {
        const seg = cpNum(row, 'km_depuis_precedent');
        if (seg == null) return;
        const cum = prevCumule(row) + seg;
        cpSet(row, 'km_cumule', cum);
        const rows = cpRows();
        const idx = rows.indexOf(row);
        const next = rows[idx + 1];
        if (next) {
          const nextCum = cpNum(next, 'km_cumule');
          if (nextCum != null) {
            const nextSeg = next.querySelector('[data-cp-field="km_depuis_precedent"]');
            cpSet(next, 'km_depuis_precedent', nextCum - cum);
            if (nextSeg) nextSeg.dispatchEvent(new Event('change', { bubbles: true }));
          }
        }
      });
    });

    if (state.focusLastCheckpoint) {
      state.focusLastCheckpoint = false;
      const rows = cpRows();
      const last = rows[rows.length - 1];
      const target = last?.querySelector('[data-cp-field="nom"]') || last?.querySelector('[data-cp-field="km_depuis_precedent"]') || last?.querySelector('input');
      if (target) {
        target.focus();
        target.scrollIntoView?.({ block: 'center', behavior: 'smooth' });
        if (target.select) try { target.select(); } catch (_) {}
      }
    }
  }

  await load(false);
}
