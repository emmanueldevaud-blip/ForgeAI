import { chiffrageApi } from '../services/chiffrageApi.js';
import { toast } from '../components/Toast.js';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}


function fmtDate(v){ if(!v) return '-'; try{return new Date(v).toLocaleDateString('fr-FR');}catch{return v;} }
function labelTypology(v){ return v === 'LOGEMENT' ? 'Logement' : v === 'SALLE_DE_CULTE' ? 'Salle de culte' : (v||'-'); }
function badge(s){ const m={active:['Actif','badge-success'],draft:['Brouillon','badge-warning'],archived:['Archivé','badge-secondary'],closed:['Clôturé','badge-secondary'],validated:['Validée','badge-success'],superseded:['Remplacée','badge-secondary']}; const [l,c]=m[s]||[s||'-','badge-secondary']; return `<span class="badge ${c}">${escapeHtml(l)}</span>`; }

export function createChiffrageProjectDetailPage() {
  let container = null;
  let state = { projectId: null, project: null, budgets: [], loading: false, error: null, showBudgetForm: false, budgetEditing: null, versionsByBudget: {}, analytics: null };

  function setState(p){ state = { ...state, ...p }; render(); }

  async function load() {
    if (!state.projectId) return;
    setState({ loading: true, error: null });
    try {
      const [project, budgetsRes] = await Promise.all([
        chiffrageApi.getProject(state.projectId),
        chiffrageApi.listBudgets(state.projectId),
      ]);
      setState({ project, budgets: budgetsRes.items || [], loading: false });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur de chargement du projet.' });
    }
  }

  function openBudgetCreate(){ setState({ showBudgetForm: true, budgetEditing: { _mode:'create', name:'', phase:'', status:'active', notes:'' } }); }
  function openBudgetEdit(b){ setState({ showBudgetForm: true, budgetEditing: { _mode:'edit', ...b } }); }
  function closeBudgetForm(){ setState({ showBudgetForm:false, budgetEditing:null }); }

  async function saveBudget(){
    const f = state.budgetEditing; if(!f) return;
    if(!f.name || !f.name.trim()){ toast.show('Le nom du budget est obligatoire.', 'error'); return; }
    const payload = { name: f.name.trim(), phase: (f.phase||'').trim()||null, status: f.status||'active', notes: (f.notes||'').trim()||null };
    try {
      if (f._mode === 'edit') { await chiffrageApi.updateBudget(f.id, payload); toast.show('Budget mis à jour.', 'success'); }
      else { await chiffrageApi.createBudget(state.projectId, payload); toast.show('Budget créé.', 'success'); }
      closeBudgetForm(); await load();
    } catch(e){ toast.show(e?.message || 'Erreur enregistrement budget.', 'error'); }
  }

  function renderBudgetForm(){
    const f = state.budgetEditing; if(!state.showBudgetForm || !f) return '';
    const isEdit = f._mode === 'edit';
    return `
    <div class="modal-overlay" id="chiffrage-budget-modal">
      <div class="modal" style="max-width:700px;width:95vw;">
        <div class="modal-content">
        <div class="modal-header"><h2>${isEdit?'Modifier le budget':'Nouveau budget'}</h2><button class="btn-icon" data-action="close-budget" aria-label="Fermer" title="Fermer"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg></button></div>
        <div class="modal-body">
          <label class="form-group"><span>Nom *</span><input class="form-control" id="cbf-name" value="${escapeHtml(f.name||'')}"></label>
          <label class="form-group"><span>Phase d'étude</span><input class="form-control" id="cbf-phase" value="${escapeHtml(f.phase||'')}" placeholder="ESQ / APS / APD / PRO / DCE..."></label>
          <label class="form-group"><span>Statut</span>
            <select class="form-control" id="cbf-status">
              <option value="active" ${f.status==='active'?'selected':''}>Actif</option>
              <option value="draft" ${f.status==='draft'?'selected':''}>Brouillon</option>
              <option value="closed" ${f.status==='closed'?'selected':''}>Clôturé</option>
            </select>
          </label>
          <label class="form-group"><span>Notes</span><textarea class="form-control" id="cbf-notes" rows="3">${escapeHtml(f.notes||'')}</textarea></label>
        </div>
        <div class="modal-footer">
          <button class="btn btn-secondary" data-action="close-budget">Annuler</button>
          <button class="btn btn-primary" data-action="save-budget">${isEdit?'Enregistrer':'Créer'}</button>
        </div>
        </div>
      </div>
    </div>`;
  }

  function bind(){
    container.querySelector('#chiffrage-back')?.addEventListener('click', (e)=>{ e.preventDefault(); window.history.pushState({},'', '/chiffrage/projects'); window.dispatchEvent(new PopStateEvent('popstate')); });
    container.querySelector('#chiffrage-refresh')?.addEventListener('click', load);
    container.querySelector('#chiffrage-add-budget')?.addEventListener('click', openBudgetCreate);
    container.querySelectorAll('[data-action="edit-budget"]').forEach(btn => btn.addEventListener('click', () => {
      const b = state.budgets.find(x => String(x.id) === btn.dataset.id); if (b) openBudgetEdit(b);
    }));

    container.querySelectorAll('[data-action="load-versions"]').forEach(btn => btn.addEventListener('click', async () => {
      const budgetId = Number(btn.dataset.id);
      try {
        const res = await chiffrageApi.listVersions(budgetId);
        setState({ versionsByBudget: { ...state.versionsByBudget, [budgetId]: res.items || [] } });
      } catch (e) { toast.show(e?.message || 'Erreur chargement versions', 'error'); }
    }));    container.querySelectorAll('[data-action="close-budget"]').forEach(btn => btn.addEventListener('click', closeBudgetForm));
    container.querySelector('#chiffrage-budget-modal')?.addEventListener('click', (e)=>{ if(e.target.id==='chiffrage-budget-modal') closeBudgetForm(); });
    container.querySelector('[data-action="save-budget"]')?.addEventListener('click', () => {
      const f = { ...state.budgetEditing };
      const g = (id) => container.querySelector('#'+id);
      f.name = g('cbf-name')?.value ?? f.name;
      f.phase = g('cbf-phase')?.value ?? f.phase;
      f.status = g('cbf-status')?.value ?? f.status;
      f.notes = g('cbf-notes')?.value ?? f.notes;
      state.budgetEditing = f;
      saveBudget();
    });
  }

  function render(){
    if(!container) return;
    const p = state.project;
    container.innerHTML = `
      <div class="page-header" style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;">
        <div>
          <p><a href="/chiffrage/projects" data-link id="chiffrage-back">← Retour aux projets</a></p>
          <h1>${p ? escapeHtml(p.name) : 'Projet de chiffrage'}</h1>
          <p class="text-muted">${p ? `${escapeHtml(labelTypology(p.typology))} · ${escapeHtml(p.reference || 'Sans référence')} · ${badge(p.status)}` : ''}</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn btn-secondary" id="chiffrage-refresh">Actualiser</button>
          ${p ? `<button class="btn btn-primary" id="chiffrage-add-budget">Nouveau budget</button>` : ''}
          <a class="btn btn-secondary" href="/chiffrage/projects/${projectId}/export.pdf" target="_blank">Synthèse PDF</a>
          <a class="btn btn-secondary" href="/chiffrage/projects/${projectId}/comparison/versions/export.csv" target="_blank">Export comparaison CSV</a>
        </div>
      </div>
      ${state.loading ? '<div class="card"><div class="loading-state">Chargement...</div></div>' : ''}
      ${state.error ? `<div class="card"><div class="error-state">${escapeHtml(state.error)}</div></div>` : ''}
      ${(!state.loading && !state.error && p) ? `
        <div class="card" style="margin-bottom:16px;">
          <h2>Synthèse projet</h2>
          <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;">
            <div><div class="text-muted">Typologie</div><div>${escapeHtml(labelTypology(p.typology))}</div></div>
            <div><div class="text-muted">Localisation</div><div>${escapeHtml(p.location_city || p.site_name || '-')}</div></div>
            <div><div class="text-muted">Phase d'étude</div><div>${escapeHtml(p.study_phase || '-')}</div></div>
            <div><div class="text-muted">Année</div><div>${escapeHtml(p.reference_year ?? '-')}</div></div>
            <div><div class="text-muted">Surface bâtiment</div><div>${p.building_area_m2 ?? '-'} m²</div></div>
            <div><div class="text-muted">Surface plancher</div><div>${p.floor_area_m2 ?? '-'} m²</div></div>
            <div><div class="text-muted">Devise</div><div>${escapeHtml(p.currency_code || 'EUR')}</div></div>
            <div><div class="text-muted">Budgets / versions</div><div>${p.budgets_count ?? 0} / ${p.versions_count ?? 0}</div></div>
          </div>
          ${p.typology === 'LOGEMENT' ? `
            <h3 style="margin-top:16px;">Détails logement</h3>
            <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;">
              <div><div class="text-muted">Nb logements</div><div>${p.housing_detail?.housing_units_count ?? '-'}</div></div>
              <div><div class="text-muted">Surface habitable</div><div>${p.housing_detail?.total_habitable_area_m2 ?? '-'} m²</div></div>
              <div><div class="text-muted">Nb bâtiments</div><div>${p.housing_detail?.buildings_count ?? '-'}</div></div>
              <div><div class="text-muted">Type</div><div>${escapeHtml(p.housing_detail?.housing_type || '-')}</div></div>
            </div>` : ''}
          ${p.typology === 'SALLE_DE_CULTE' ? `
            <h3 style="margin-top:16px;">Détails salle de culte</h3>
            <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;">
              <div><div class="text-muted">Capacité (places)</div><div>${p.worship_detail?.seating_capacity ?? '-'}</div></div>
              <div><div class="text-muted">Salle principale</div><div>${p.worship_detail?.main_hall_area_m2 ?? '-'} m²</div></div>
              <div><div class="text-muted">Annexes</div><div>${p.worship_detail?.annex_areas_m2 ?? '-'} m²</div></div>
              <div><div class="text-muted">Baseline</div><div>${p.has_baseline ? 'Oui' : 'Non'}</div></div>
            </div>` : ''}
          ${p.description ? `<div style="margin-top:16px;"><div class="text-muted">Description</div><div>${escapeHtml(p.description)}</div></div>` : ''}
        </div>

        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;">
            <h2>Budgets</h2>
            <button class="btn btn-secondary" id="chiffrage-add-budget">Nouveau budget</button>
          </div>
          <p class="text-muted">Le changement de typologie du projet est interdit dès qu'un budget ou une version existe. Le modèle minimal de version est prévu (Lot 1) ; la gestion des versions/imports arrive aux lots suivants.</p>
          <div class="table-responsive">
            <table class="table">
              <thead><tr><th>Nom</th><th>Phase</th><th>Statut</th><th>Versions</th><th>Mis à jour</th><th>Actions</th></tr></thead>
              <tbody>
                ${(state.budgets||[]).map(b => `
                  <tr>
                    <td>${escapeHtml(b.name)}</td>
                    <td>${escapeHtml(b.phase || '-')}</td>
                    <td>${badge(b.status)}</td>
                    <td>${b.versions_count ?? 0}</td>
                    <td>${fmtDate(b.updated_at)}</td>
                    <td><button class="btn btn-sm btn-secondary" data-action="edit-budget" data-id="${b.id}">Modifier</button></td>
                  </tr>`).join('') || '<tr><td colspan="6" class="empty-state">Aucun budget. Créez un premier budget (ex. APS, DCE...).</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      ` : ''}
      ${renderBudgetForm()}
    `;
    bind();
  }

  return {
    async render(route) {
      container = document.createElement('div');
      container.className = 'page chiffrage-project-detail-page';
      const id = route?.params?.id;
      state.projectId = id ? Number(id) : null;
      render();
      if (!state.projectId || Number.isNaN(state.projectId)) {
        setState({ error: 'Identifiant de projet invalide.', loading: false });
      } else {
        await load();
      }
      return container;
    },
    unmount(){ container = null; }
  };
}
