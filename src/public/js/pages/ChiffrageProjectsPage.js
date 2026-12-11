import { chiffrageApi } from '../services/chiffrageApi.js';
import { toast } from '../components/Toast.js';
import { ConfirmDialog } from '../components/ConfirmDialog.js';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}


const TYPOLOGIES = [
  { value: 'LOGEMENT', label: 'Logement' },
  { value: 'SALLE_DE_CULTE', label: 'Salle de culte' },
];

function fmtDate(v) {
  if (!v) return '-';
  try { return new Date(v).toLocaleDateString('fr-FR'); } catch { return v; }
}

function typologyLabel(v) { return TYPOLOGIES.find(t => t.value === v)?.label || v || '-'; }
function statusBadge(s) {
  const map = { active: ['Actif', 'badge-success'], draft: ['Brouillon', 'badge-warning'], archived: ['Archivé', 'badge-secondary'] };
  const [label, cls] = map[s] || [s || '-', 'badge-secondary'];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

export function createChiffrageProjectsPage() {
  let container = null;
  let state = { items: [], total: 0, q: '', typology: '', status: '', loading: false, error: null, showForm: false, editing: null };

  function setState(patch) { state = { ...state, ...patch }; render(); }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const res = await chiffrageApi.listProjects({ q: state.q, typology: state.typology, status: state.status, page: 1, page_size: 100 });
      setState({ items: res.items || [], total: res.total || 0, loading: false });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur de chargement' });
    }
  }

  function emptyProject() {
    return { name: '', reference: '', typology: 'LOGEMENT', status: 'active', currency_code: 'EUR', location_city: '', site_name: '', study_phase: '', reference_year: '', building_area_m2: '', floor_area_m2: '', land_area_m2: '', description: '',
      housing_detail: { housing_units_count: '', total_habitable_area_m2: '', buildings_count: '', housing_type: '' },
      worship_detail: { seating_capacity: '', main_hall_area_m2: '', annex_areas_m2: '' } };
  }

  function openCreate() { setState({ showForm: true, editing: { ...emptyProject(), _mode: 'create' } }); }
  function openEdit(p) {
    setState({ showForm: true, editing: {
      ...emptyProject(), ...p, _mode: 'edit',
      housing_detail: { ...emptyProject().housing_detail, ...(p.housing_detail || {}) },
      worship_detail: { ...emptyProject().worship_detail, ...(p.worship_detail || {}) },
    }});
  }
  function closeForm() { setState({ showForm: false, editing: null }); }

  function normalizePayload(form) {
    const num = (v) => (v === '' || v === null || v === undefined ? null : Number(v));
    const str = (v) => { const s = (v ?? '').toString().trim(); return s === '' ? null : s; };
    const payload = {
      reference: str(form.reference),
      name: (form.name || '').trim(),
      typology: form.typology,
      status: form.status || 'active',
      currency_code: (form.currency_code || 'EUR').trim().toUpperCase(),
      location_city: str(form.location_city),
      site_name: str(form.site_name),
      study_phase: str(form.study_phase),
      reference_year: num(form.reference_year),
      land_area_m2: num(form.land_area_m2),
      building_area_m2: num(form.building_area_m2),
      floor_area_m2: num(form.floor_area_m2),
      description: str(form.description),
    };
    if (form.typology === 'LOGEMENT') {
      payload.housing_detail = {
        housing_units_count: num(form.housing_detail?.housing_units_count),
        total_habitable_area_m2: num(form.housing_detail?.total_habitable_area_m2),
        buildings_count: num(form.housing_detail?.buildings_count),
        housing_type: str(form.housing_detail?.housing_type),
      };
      payload.worship_detail = null;
    } else {
      payload.worship_detail = {
        seating_capacity: num(form.worship_detail?.seating_capacity),
        main_hall_area_m2: num(form.worship_detail?.main_hall_area_m2),
        annex_areas_m2: num(form.worship_detail?.annex_areas_m2),
      };
      payload.housing_detail = null;
    }
    return payload;
  }

  async function saveForm() {
    const form = state.editing;
    if (!form) return;
    if (!form.name || !form.name.trim()) { toast.show('Le nom du projet est obligatoire.', 'error'); return; }
    const payload = normalizePayload(form);
    try {
      if (form._mode === 'edit') {
        await chiffrageApi.updateProject(form.id, payload);
        toast.show('Projet mis à jour.', 'success');
      } else {
        await chiffrageApi.createProject(payload);
        toast.show('Projet créé.', 'success');
      }
      closeForm();
      await load();
    } catch (e) {
      toast.show(e?.message || 'Erreur lors de l\'enregistrement.', 'error');
    }
  }

  async function toggleArchive(p) {
    const archived = p.status !== 'archived';
    const ok = await ConfirmDialog.confirm({
      title: archived ? 'Archiver le projet' : 'Restaurer le projet',
      message: archived ? `Archiver « ${p.name} » ?` : `Restaurer « ${p.name} » ?`,
      confirmText: archived ? 'Archiver' : 'Restaurer',
      cancelText: 'Annuler',
      danger: archived,
    });
    if (!ok) return;
    try {
      await chiffrageApi.archiveProject(p.id, archived);
      toast.show(archived ? 'Projet archivé.' : 'Projet restauré.', 'success');
      await load();
    } catch (e) { toast.show(e?.message || 'Erreur.', 'error'); }
  }

  function renderForm() {
    if (!state.showForm || !state.editing) return '';
    const f = state.editing;
    const isEdit = f._mode === 'edit';
    const housing = f.typology === 'LOGEMENT';
    return `
      <div class="modal-overlay" id="chiffrage-project-modal">
        <div class="modal" style="max-width:900px;width:95vw;">
          <div class="modal-header">
            <h2>${isEdit ? 'Modifier le projet' : 'Nouveau projet'}</h2>
            <button class="btn-icon" data-action="close-form" aria-label="Fermer">×</button>
          </div>
          <div class="modal-body">
            <div class="form-grid" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;">
              <label class="form-group"><span>Nom *</span><input class="form-control" id="cpf-name" value="${escapeHtml(f.name || '')}"></label>
              <label class="form-group"><span>Référence</span><input class="form-control" id="cpf-reference" value="${escapeHtml(f.reference || '')}"></label>
              <label class="form-group"><span>Typologie *</span>
                <select class="form-control" id="cpf-typology" ${isEdit ? '' : ''}>
                  ${TYPOLOGIES.map(t => `<option value="${t.value}" ${f.typology===t.value?'selected':''}>${t.label}</option>`).join('')}
                </select>
                <small class="text-muted">Typologies actives MVP : Logement, Salle de culte.</small>
              </label>
              <label class="form-group"><span>Statut</span>
                <select class="form-control" id="cpf-status">
                  <option value="active" ${f.status==='active'?'selected':''}>Actif</option>
                  <option value="draft" ${f.status==='draft'?'selected':''}>Brouillon</option>
                  <option value="archived" ${f.status==='archived'?'selected':''}>Archivé</option>
                </select>
              </label>
              <label class="form-group"><span>Ville / localisation</span><input class="form-control" id="cpf-city" value="${escapeHtml(f.location_city || '')}"></label>
              <label class="form-group"><span>Site</span><input class="form-control" id="cpf-site-name" value="${escapeHtml(f.site_name || '')}"></label>
              <label class="form-group"><span>Phase d'étude</span><input class="form-control" id="cpf-phase" value="${escapeHtml(f.study_phase || '')}" placeholder="ESQ / APS / APD / PRO / DCE..."></label>
              <label class="form-group"><span>Année de référence</span><input class="form-control" id="cpf-year" type="number" value="${escapeHtml(f.reference_year ?? '')}"></label>
              <label class="form-group"><span>Devise</span><input class="form-control" id="cpf-currency" value="${escapeHtml(f.currency_code || 'EUR')}" maxlength="3"></label>
              <label class="form-group"><span>Surface terrain (m²)</span><input class="form-control" id="cpf-land" type="number" step="0.01" min="0" value="${escapeHtml(f.land_area_m2 ?? '')}"></label>
              <label class="form-group"><span>Surface bâtiment (m²)</span><input class="form-control" id="cpf-building" type="number" step="0.01" min="0" value="${escapeHtml(f.building_area_m2 ?? '')}"></label>
              <label class="form-group"><span>Surface plancher (m²)</span><input class="form-control" id="cpf-floor" type="number" step="0.01" min="0" value="${escapeHtml(f.floor_area_m2 ?? '')}"></label>
            </div>

            <div id="cpf-typology-block" style="margin-top:16px;padding-top:12px;border-top:1px solid var(--border-color,#e5e7eb);">
              ${housing ? `
                <h3 style="margin:0 0 8px 0;">Détails Logement</h3>
                <div class="form-grid" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;">
                  <label class="form-group"><span>Nombre de logements</span><input class="form-control" id="cpf-h-units" type="number" min="0" value="${escapeHtml(f.housing_detail?.housing_units_count ?? '')}"></label>
                  <label class="form-group"><span>Surface habitable totale (m²)</span><input class="form-control" id="cpf-h-hab" type="number" step="0.01" min="0" value="${escapeHtml(f.housing_detail?.total_habitable_area_m2 ?? '')}"></label>
                  <label class="form-group"><span>Nombre de bâtiments</span><input class="form-control" id="cpf-h-buildings" type="number" min="0" value="${escapeHtml(f.housing_detail?.buildings_count ?? '')}"></label>
                  <label class="form-group"><span>Type de logement</span><input class="form-control" id="cpf-h-type" value="${escapeHtml(f.housing_detail?.housing_type ?? '')}"></label>
                </div>
              ` : `
                <h3 style="margin:0 0 8px 0;">Détails Salle de culte</h3>
                <div class="form-grid" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;">
                  <label class="form-group"><span>Capacité (places)</span><input class="form-control" id="cpf-w-seats" type="number" min="0" value="${escapeHtml(f.worship_detail?.seating_capacity ?? '')}"></label>
                  <label class="form-group"><span>Surface salle principale (m²)</span><input class="form-control" id="cpf-w-main" type="number" step="0.01" min="0" value="${escapeHtml(f.worship_detail?.main_hall_area_m2 ?? '')}"></label>
                  <label class="form-group"><span>Surfaces annexes (m²)</span><input class="form-control" id="cpf-w-annex" type="number" step="0.01" min="0" value="${escapeHtml(f.worship_detail?.annex_areas_m2 ?? '')}"></label>
                </div>
              `}
            </div>

            <label class="form-group" style="margin-top:12px;display:block;"><span>Description / notes</span>
              <textarea class="form-control" id="cpf-desc" rows="3">${escapeHtml(f.description || '')}</textarea>
            </label>
          </div>
          <div class="modal-footer">
            <button class="btn btn-secondary" data-action="close-form">Annuler</button>
            <button class="btn btn-primary" data-action="save-form">${isEdit ? 'Enregistrer' : 'Créer le projet'}</button>
          </div>
        </div>
      </div>`;
  }

  function readFormIntoState() {
    const f = { ...state.editing };
    const g = (id) => container.querySelector('#' + id);
    f.name = g('cpf-name')?.value ?? f.name;
    f.reference = g('cpf-reference')?.value ?? f.reference;
    f.typology = g('cpf-typology')?.value ?? f.typology;
    f.status = g('cpf-status')?.value ?? f.status;
    f.location_city = g('cpf-city')?.value ?? f.location_city;
    f.site_name = g('cpf-site-name')?.value ?? f.site_name;
    f.study_phase = g('cpf-phase')?.value ?? f.study_phase;
    f.reference_year = g('cpf-year')?.value ?? f.reference_year;
    f.currency_code = g('cpf-currency')?.value ?? f.currency_code;
    f.land_area_m2 = g('cpf-land')?.value ?? f.land_area_m2;
    f.building_area_m2 = g('cpf-building')?.value ?? f.building_area_m2;
    f.floor_area_m2 = g('cpf-floor')?.value ?? f.floor_area_m2;
    f.description = g('cpf-desc')?.value ?? f.description;
    f.housing_detail = {
      housing_units_count: g('cpf-h-units')?.value ?? f.housing_detail?.housing_units_count ?? '',
      total_habitable_area_m2: g('cpf-h-hab')?.value ?? f.housing_detail?.total_habitable_area_m2 ?? '',
      buildings_count: g('cpf-h-buildings')?.value ?? f.housing_detail?.buildings_count ?? '',
      housing_type: g('cpf-h-type')?.value ?? f.housing_detail?.housing_type ?? '',
    };
    f.worship_detail = {
      seating_capacity: g('cpf-w-seats')?.value ?? f.worship_detail?.seating_capacity ?? '',
      main_hall_area_m2: g('cpf-w-main')?.value ?? f.worship_detail?.main_hall_area_m2 ?? '',
      annex_areas_m2: g('cpf-w-annex')?.value ?? f.worship_detail?.annex_areas_m2 ?? '',
    };
    state = { ...state, editing: f };
  }

  function bind() {
    container.querySelector('#chiffrage-new')?.addEventListener('click', openCreate);
    container.querySelector('#chiffrage-refresh')?.addEventListener('click', load);
    container.querySelector('#chiffrage-search')?.addEventListener('input', (e) => { state.q = e.target.value; });
    container.querySelector('#chiffrage-search')?.addEventListener('keydown', (e) => { if (e.key === 'Enter') load(); });
    container.querySelector('#chiffrage-filter-typology')?.addEventListener('change', (e) => { state.typology = e.target.value; load(); });
    container.querySelector('#chiffrage-filter-status')?.addEventListener('change', (e) => { state.status = e.target.value; load(); });
    container.querySelectorAll('[data-action="edit"]').forEach(btn => btn.addEventListener('click', () => {
      const p = state.items.find(x => String(x.id) === btn.dataset.id); if (p) openEdit(p);
    }));
    container.querySelectorAll('[data-action="archive"]').forEach(btn => btn.addEventListener('click', () => {
      const p = state.items.find(x => String(x.id) === btn.dataset.id); if (p) toggleArchive(p);
    }));
    container.querySelectorAll('[data-action="open"]').forEach(btn => btn.addEventListener('click', () => {
      window.history.pushState({}, '', `/chiffrage/projects/${btn.dataset.id}`);
      window.dispatchEvent(new PopStateEvent('popstate'));
    }));

    container.querySelectorAll('[data-action="close-form"]').forEach(btn => btn.addEventListener('click', closeForm));
    container.querySelector('#chiffrage-project-modal')?.addEventListener('click', (e) => { if (e.target.id === 'chiffrage-project-modal') closeForm(); });
    container.querySelector('[data-action="save-form"]')?.addEventListener('click', () => { readFormIntoState(); saveForm(); });
    container.querySelector('#cpf-typology')?.addEventListener('change', (e) => { readFormIntoState(); state.editing.typology = e.target.value; render(); });
  }

  function render() {
    if (!container) return;
    const rows = state.items.map(p => `
      <tr>
        <td>${escapeHtml(p.reference || '-')}</td>
        <td><a href="/chiffrage/projects/${p.id}" data-link>${escapeHtml(p.name)}</a></td>
        <td>${escapeHtml(typologyLabel(p.typology))}</td>
        <td>${escapeHtml(p.location_city || p.site_name || '-')}</td>
        <td>${escapeHtml(p.study_phase || '-')}</td>
        <td>${statusBadge(p.status)}</td>
        <td>${fmtDate(p.updated_at)}</td>
        <td class="table-actions">
          <button class="btn btn-sm btn-secondary" data-action="open" data-id="${p.id}">Ouvrir</button>
          <button class="btn btn-sm btn-secondary" data-action="edit" data-id="${p.id}">Modifier</button>
          <button class="btn btn-sm btn-secondary" data-action="archive" data-id="${p.id}">${p.status === 'archived' ? 'Restaurer' : 'Archiver'}</button>
        </td>
      </tr>`).join('');

    container.innerHTML = `
      <div class="page-header" style="display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap;">
        <div>
          <h1>Chiffrage — Projets</h1>
          <p class="text-muted">Lots 0-1 : gestion des projets, typologies et budgets (base). Les imports/comparaisons/standards ne sont pas actifs.</p>
        </div>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-secondary" id="chiffrage-refresh">Actualiser</button>
          <button class="btn btn-primary" id="chiffrage-new">Nouveau projet</button>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <div class="filters" style="display:flex;gap:12px;flex-wrap:wrap;align-items:end;">
          <label class="form-group" style="min-width:220px;"><span>Recherche</span>
            <input class="form-control" id="chiffrage-search" value="${escapeHtml(state.q)}" placeholder="Nom, référence, ville...">
          </label>
          <label class="form-group"><span>Typologie</span>
            <select class="form-control" id="chiffrage-filter-typology">
              <option value="">Toutes</option>
              ${TYPOLOGIES.map(t => `<option value="${t.value}" ${state.typology===t.value?'selected':''}>${t.label}</option>`).join('')}
            </select>
          </label>
          <label class="form-group"><span>Statut</span>
            <select class="form-control" id="chiffrage-filter-status">
              <option value="">Tous</option>
              <option value="active" ${state.status==='active'?'selected':''}>Actif</option>
              <option value="draft" ${state.status==='draft'?'selected':''}>Brouillon</option>
              <option value="archived" ${state.status==='archived'?'selected':''}>Archivé</option>
            </select>
          </label>
        </div>
      </div>

      <div class="card">
        ${state.loading ? '<div class="loading-state">Chargement des projets...</div>' : ''}
        ${state.error ? `<div class="error-state">${escapeHtml(state.error)}</div>` : ''}
        ${!state.loading && !state.error ? `
          <div class="table-responsive">
            <table class="table">
              <thead><tr>
                <th>Référence</th><th>Nom</th><th>Typologie</th><th>Localisation</th><th>Phase</th><th>Statut</th><th>Mise à jour</th><th>Actions</th>
              </tr></thead>
              <tbody>
                ${rows || '<tr><td colspan="8" class="empty-state">Aucun projet. Créez un projet Logement ou Salle de culte.</td></tr>'}
              </tbody>
            </table>
          </div>
          <div class="text-muted" style="margin-top:8px;">${state.total} projet(s)</div>
        ` : ''}
      </div>
      ${renderForm()}
    `;
    bind();
  }

  return {
    async render() {
      container = document.createElement('div');
      container.className = 'page chiffrage-projects-page';
      render();
      await load();
      return container;
    },
    unmount() { container = null; }
  };
}
