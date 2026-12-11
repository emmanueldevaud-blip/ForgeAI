import { chiffrageApi } from '../services/chiffrageApi.js';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}


const SCOPE_LABELS = {
  COMMON: 'Commun',
  LOGEMENT: 'Logement',
  SALLE_DE_CULTE: 'Salle de culte',
  HORS_MVP: 'Hors MVP',
};

const LEVEL_LABELS = { 2: 'Area (L2)', 3: 'Élément (L3)', 4: 'Sous-élément (L4)' };

export function createChiffrageNomenclaturePage() {
  let container = null;
  let state = { items: [], loading: false, error: null, level: '', scope: '', search: '', activeOnly: false };

  function setState(p) { state = { ...state, ...p }; render(); }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const params = {};
      if (state.level) params.level = state.level;
      if (state.scope) params.typology_scope = state.scope;
      if (state.search) params.search = state.search;
      if (state.activeOnly) params.active_only = true;
      const res = await chiffrageApi.listNomenclature(params);
      setState({ items: res.items || [], loading: false });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur chargement nomenclature' });
    }
  }

  function bind() {
    container.querySelector('#nom-level')?.addEventListener('change', (e) => { state.level = e.target.value; load(); });
    container.querySelector('#nom-scope')?.addEventListener('change', (e) => { state.scope = e.target.value; load(); });
    container.querySelector('#nom-search')?.addEventListener('input', (e) => { state.search = e.target.value; });
    container.querySelector('#nom-search')?.addEventListener('keydown', (e) => { if (e.key === 'Enter') load(); });
    container.querySelector('#nom-active')?.addEventListener('change', (e) => { state.activeOnly = e.target.checked; load(); });
    container.querySelector('#nom-refresh')?.addEventListener('click', load);
  }

  function render() {
    if (!container) return;
    const rows = state.items || [];
    container.innerHTML = `
      <div class="page-header" style="display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;">
        <div>
          <h1>Chiffrage — Nomenclature</h1>
          <p class="text-muted">Référentiel issu du classeur Excel (Data). Codes/libellés conservés. Les zones hors périmètre MVP restent consultables mais non créables.</p>
        </div>
        <div><button class="btn btn-secondary" id="nom-refresh">Actualiser</button></div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <div style="display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;align-items:end;">
          <label class="form-group"><span>Niveau</span>
            <select class="form-control" id="nom-level">
              <option value="">Tous</option>
              <option value="2" ${state.level==='2'?'selected':''}>Area (L2)</option>
              <option value="3" ${state.level==='3'?'selected':''}>Élément (L3)</option>
              <option value="4" ${state.level==='4'?'selected':''}>Sous-élément (L4)</option>
            </select>
          </label>
          <label class="form-group"><span>Portée typologie</span>
            <select class="form-control" id="nom-scope">
              <option value="">Toutes</option>
              <option value="COMMON" ${state.scope==='COMMON'?'selected':''}>Commun</option>
              <option value="LOGEMENT" ${state.scope==='LOGEMENT'?'selected':''}>Logement</option>
              <option value="SALLE_DE_CULTE" ${state.scope==='SALLE_DE_CULTE'?'selected':''}>Salle de culte</option>
              <option value="HORS_MVP" ${state.scope==='HORS_MVP'?'selected':''}>Hors MVP</option>
            </select>
          </label>
          <label class="form-group" style="grid-column:span 2;"><span>Recherche</span>
            <input class="form-control" id="nom-search" value="${escapeHtml(state.search)}" placeholder="Code ou libellé (Entrée pour filtrer)">
          </label>
          <label class="form-group" style="display:flex;gap:8px;align-items:center;">
            <input type="checkbox" id="nom-active" ${state.activeOnly?'checked':''}> <span>Actifs seulement</span>
          </label>
        </div>
      </div>

      <div class="card">
        ${state.error ? `<div class="alert alert-danger">${escapeHtml(state.error)}</div>` : ''}
        <div class="text-muted" style="margin-bottom:8px;">${rows.length} nœud(s)</div>
        <div class="table-responsive"><table class="table">
          <thead><tr><th>Niveau</th><th>Code</th><th>Code complet</th><th>Libellé (FR)</th><th>Portée</th><th>Création</th><th>Actif</th><th>Source</th></tr></thead>
          <tbody>
            ${rows.map(n => `
              <tr>
                <td>${escapeHtml(LEVEL_LABELS[n.level] || String(n.level))}</td>
                <td><code>${escapeHtml(n.code)}</code></td>
                <td><code>${escapeHtml(n.full_code)}</code></td>
                <td>${escapeHtml(n.label_fr || '')}</td>
                <td><span class="badge ${n.typology_scope==='HORS_MVP'?'badge-secondary':(n.typology_scope==='COMMON'?'badge-info':'badge-primary')}">${escapeHtml(SCOPE_LABELS[n.typology_scope] || n.typology_scope)}</span></td>
                <td>${n.is_active_for_creation ? '<span class="badge badge-success">Oui</span>' : '<span class="badge badge-secondary">Non</span>'}</td>
                <td>${n.is_active ? 'Oui' : 'Non'}</td>
                <td>${escapeHtml(n.source || '')}</td>
              </tr>`).join('') || `<tr><td colspan="8" class="empty-state">${state.loading ? 'Chargement...' : 'Aucun nœud.'}</td></tr>`}
          </tbody>
        </table></div>
      </div>
    `;
    bind();
  }

  return {
    async render() {
      container = document.createElement('div');
      container.className = 'page chiffrage-nomenclature-page';
      render();
      await load();
      return container;
    },
    unmount() { container = null; }
  };
}
