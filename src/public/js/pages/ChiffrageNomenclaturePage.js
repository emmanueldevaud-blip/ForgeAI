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

function fmtNum(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (Number.isNaN(n)) return String(v);
  return n.toLocaleString('fr-FR', { maximumFractionDigits: 2 });
}

export function createChiffrageNomenclaturePage() {
  let container = null;
  let state = {
    loading: false,
    error: null,
    items: [],
    total: 0,
    page: 1,
    pageSize: 100,
    filtersOpen: false,
    filters: {
      project_no: '',
      project_name: '',
      project_dim_code: '',
      q: '',
    },
    importLoading: false,
    preview: null,
    importFile: null,
  };

  function setState(p) { state = { ...state, ...p }; render(); }

  function activeFiltersCount() {
    return Object.values(state.filters || {}).filter(v => String(v || '').trim() !== '').length;
  }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const params = {
        page: state.page,
        page_size: state.pageSize,
        q: state.filters.q || undefined,
        project_no: state.filters.project_no || undefined,
        project_name: state.filters.project_name || undefined,
        project_dim_code: state.filters.project_dim_code || undefined,
      };
      const res = await chiffrageApi.listBudgetDetails(params);
      const items = Array.isArray(res?.items) ? res.items : [];
      const total = typeof res?.total === 'number' ? res.total : items.length;
      setState({ loading: false, items, total });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur de chargement du budget' });
    }
  }

  function closePreview() {
    state.preview = null;
    state.importFile = null;
    state.importLoading = false;
    render();
  }

  function renderPreviewModal() {
    if (!state.preview) return '';
    const p = state.preview;
    const s = p.summary || {};
    const sample = p.sample_new || [];
    return `
      <div class="modal-overlay" id="budget-import-preview-modal">
        <div class="modal" style="max-width:980px;width:96vw;">
          <div class="modal-content">
            <div class="modal-header">
              <h2>Vérification import budget</h2>
              <button class="btn-icon" id="budget-import-preview-close" title="Fermer" type="button" aria-label="Fermer">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body" style="max-height:72vh;overflow:auto;">
              <p class="text-muted" style="margin-top:0;">Fichier: <strong>${escapeHtml(p.source_file || state.importFile?.name || '-')}</strong> · ${p.total_rows || 0} ligne(s) lue(s)</p>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
                <span class="badge badge-success">Nouvelles lignes: ${s.to_create || 0}</span>
                <span class="badge badge-secondary">Déjà existantes : ${s.existing || 0}</span>
                <span class="badge badge-warning">Doublons fichier ignorés : ${s.duplicates_in_file || 0}</span>
                <span class="badge badge-secondary">Erreurs lecture : ${s.parse_errors || 0}</span>
              </div>
              <div class="alert alert-info" style="margin-bottom:12px;">Les lignes déjà existantes (doublons) ne seront pas recréées. Seules les lignes manquantes seront ajoutées.</div>

              ${(p.errors || []).length ? `
                <div class="alert alert-warning" style="margin-bottom:12px;">
                  <strong>Erreurs de lecture (aperçu) :</strong>
                  <div style="margin-top:6px;font-size:12px;">${(p.errors || []).slice(0, 10).map(e => `<div>${escapeHtml(e)}</div>`).join('')}</div>
                </div>` : ''}

              ${sample.length ? `
                <h3 style="margin:16px 0 8px;font-size:15px;">Aperçu des lignes à ajouter (${Math.min(sample.length, 20)} / ${s.to_create || 0})</h3>
                <div class="table-responsive">
                  <table class="table">
                    <thead><tr>
                      <th>Project No.</th><th>Project Name</th><th>Dim. Code</th><th>Item Description</th><th>Qty</th><th>UOM</th><th>Unit Price</th><th>Total</th>
                    </tr></thead>
                    <tbody>
                      ${sample.map(r => `
                        <tr>
                          <td>${escapeHtml(r.project_no || '-')}</td>
                          <td>${escapeHtml(r.project_name || '-')}</td>
                          <td>${escapeHtml(r.project_dim_code || '-')}</td>
                          <td>${escapeHtml(r.item_description || '-')}</td>
                          <td>${fmtNum(r.quantity)}</td>
                          <td>${escapeHtml(r.base_uom_code || '-')}</td>
                          <td>${fmtNum(r.unit_price)}</td>
                          <td>${fmtNum(r.material_total)}</td>
                        </tr>`).join('')}
                    </tbody>
                  </table>
                </div>` : '<div class="empty-state" style="padding:24px 0;">Aucune nouvelle ligne à ajouter. Tout est déjà à jour.</div>'}
            </div>
            <div class="modal-footer" style="display:flex;gap:8px;justify-content:space-between;align-items:center;flex-wrap:wrap;">
              <span class="text-muted">${s.to_create || 0} ligne(s) à ajouter</span>
              <div style="display:flex;gap:8px;">
                <button type="button" class="btn btn-secondary" id="budget-import-preview-cancel">Annuler</button>
                <button type="button" class="btn btn-primary" id="budget-import-preview-apply" ${state.importLoading || !(s.to_create || 0) ? 'disabled' : ''}>${state.importLoading ? 'Import en cours...' : 'Ajouter les lignes manquantes'}</button>
              </div>
            </div>
          </div>
        </div>
      </div>`;
  }

  function renderTable() {
    const rows = state.items || [];
    if (state.loading) return '<div class="loading">Chargement...</div>';
    if (state.error) return `<div class="alert alert-danger">${escapeHtml(state.error)}</div>`;
    if (!rows.length) return '<div class="empty-state">Aucune ligne budget affichée. Utilisez « Actualiser » pour importer le fichier Excel ou réinitialisez les filtres.</div>';
    return `
      <div class="table-responsive">
        <table class="table">
          <thead>
            <tr>
              <th>Project No.</th>
              <th>Project Name</th>
              <th>Project Dim. Code</th>
              <th>Project Dimension Name</th>
              <th>Item Description</th>
              <th>Quantity</th>
              <th>UOM</th>
              <th>Unit Price</th>
              <th>Material Total</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(r => `
              <tr>
                <td>${escapeHtml(r.project_no || '-')}</td>
                <td>${escapeHtml(r.project_name || '-')}</td>
                <td><code>${escapeHtml(r.project_dim_code || '-')}</code></td>
                <td>${escapeHtml(r.project_dimension_name || '-')}</td>
                <td>${escapeHtml(r.item_description || '-')}</td>
                <td>${fmtNum(r.quantity)}</td>
                <td>${escapeHtml(r.base_uom_code || '-')}</td>
                <td>${fmtNum(r.unit_price)}</td>
                <td>${fmtNum(r.material_total)}</td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  }

  function render() {
    if (!container) return;
    const rows = state.items || [];
    const totalPages = Math.max(1, Math.ceil((state.total || 0) / state.pageSize));
    container.innerHTML = `
      <div class="page-header" style="display:flex;justify-content:space-between;gap:16px;align-items:flex-start;flex-wrap:wrap;">
        <div>
          <h1>Chiffrage — Budget</h1>
          <p class="text-muted">Détails budget (source: PT - Budget details). ${state.total} ligne(s) en base.</p>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
          <input type="file" id="budget-import-file" accept=".xlsx,.xlsm,.xls" style="display:none">
          <button class="btn btn-secondary" id="budget-refresh-import" ${state.importLoading ? 'disabled' : ''}>${state.importLoading ? 'Analyse...' : 'Actualiser (import Excel)'}</button>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap;">
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
            <button type="button" class="btn btn-secondary btn-sm" id="budget-filters-toggle" aria-expanded="${state.filtersOpen ? 'true' : 'false'}">
              ${state.filtersOpen ? 'Masquer les filtres' : 'Afficher les filtres'}
            </button>
            ${activeFiltersCount() ? `<span class="badge badge-info">${activeFiltersCount()} filtre(s) actif(s)</span>` : ''}
          </div>
          <div style="display:flex;gap:8px;align-items:center;">
            <span class="text-muted">${rows.length} affiché(s) / ${state.total} en base</span>
            <button type="button" class="btn btn-sm btn-secondary" id="budget-filters-reset">Réinitialiser</button>
          </div>
        </div>
        ${state.filtersOpen ? `
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin-top:12px;">
          <label class="form-group" style="margin:0;">
            <span>Project No.</span>
            <input class="form-control" id="filter-project_no" value="${escapeHtml(state.filters.project_no)}" placeholder="N° projet">
          </label>
          <label class="form-group" style="margin:0;">
            <span>Project Name</span>
            <input class="form-control" id="filter-project_name" value="${escapeHtml(state.filters.project_name)}" placeholder="Nom projet">
          </label>
          <label class="form-group" style="margin:0;">
            <span>Project Dim. Code</span>
            <input class="form-control" id="filter-project_dim_code" value="${escapeHtml(state.filters.project_dim_code)}" placeholder="Code dimension">
          </label>
          <label class="form-group" style="margin:0;">
            <span>Recherche</span>
            <input class="form-control" id="filter-q" value="${escapeHtml(state.filters.q)}" placeholder="Code, nom, description...">
          </label>
        </div>` : ''}
      </div>

      <div class="card">
        <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px;">
          <div class="text-muted">${rows.length} ligne(s) affichée(s)</div>
          <div style="display:flex;gap:8px;align-items:center;">
            <button type="button" class="btn btn-sm btn-secondary" id="budget-prev" ${state.page <= 1 ? 'disabled' : ''}>Précédent</button>
            <span class="text-muted">Page ${state.page} / ${totalPages}</span>
            <button type="button" class="btn btn-sm btn-secondary" id="budget-next" ${state.page >= totalPages ? 'disabled' : ''}>Suivant</button>
          </div>
        </div>
        ${renderTable()}
      </div>

      ${renderPreviewModal()}
    `;

    bind();
  }

  function bind() {
    const bindFilter = (id, key) => {
      const el = container.querySelector(id);
      if (!el) return;
      const handler = (e) => {
        state.filters = { ...state.filters, [key]: e.target.value };
        const focusId = id;
        const pos = e.target.selectionStart;
        render();
        const next = container.querySelector(focusId);
        if (next && next.tagName !== 'SELECT') {
          next.focus();
          if (pos != null && next.setSelectionRange) next.setSelectionRange(pos, pos);
        }
      };
      el.addEventListener('input', handler);
    };

    bindFilter('#filter-project_no', 'project_no');
    bindFilter('#filter-project_name', 'project_name');
    bindFilter('#filter-project_dim_code', 'project_dim_code');
    bindFilter('#filter-q', 'q');

    // Enter to reload (server-side filters)
    ['#filter-project_no', '#filter-project_name', '#filter-project_dim_code', '#filter-q'].forEach(id => {
      container.querySelector(id)?.addEventListener('keydown', async (e) => {
        if (e.key === 'Enter') { state.page = 1; await load(); }
      });
    });

    container.querySelector('#budget-filters-toggle')?.addEventListener('click', () => {
      state.filtersOpen = !state.filtersOpen;
      render();
    });

    container.querySelector('#budget-filters-reset')?.addEventListener('click', async () => {
      state.filters = { project_no: '', project_name: '', project_dim_code: '', q: '' };
      state.page = 1;
      render();
      await load();
    });

    container.querySelector('#budget-prev')?.addEventListener('click', async () => {
      if (state.page <= 1) return;
      state.page -= 1;
      await load();
    });
    container.querySelector('#budget-next')?.addEventListener('click', async () => {
      const totalPages = Math.max(1, Math.ceil((state.total || 0) / state.pageSize));
      if (state.page >= totalPages) return;
      state.page += 1;
      await load();
    });

    // Import
    container.querySelector('#budget-refresh-import')?.addEventListener('click', () => {
      container.querySelector('#budget-import-file')?.click();
    });

    container.querySelector('#budget-import-file')?.addEventListener('change', async (e) => {
      const file = e.target.files?.[0];
      e.target.value = '';
      if (!file) return;
      state.importFile = file;
      setState({ importLoading: true, error: null });
      try {
        const preview = await chiffrageApi.previewBudgetDetailsImport(file);
        state.preview = preview;
        state.importLoading = false;
        render();
      } catch (err) {
        console.error('[BudgetDetails] preview import error', err);
        state.importLoading = false;
        toast.error(err?.message || 'Erreur lors de l\'analyse du fichier Excel');
        render();
      }
    });

    container.querySelector('#budget-import-preview-close')?.addEventListener('click', closePreview);
    container.querySelector('#budget-import-preview-cancel')?.addEventListener('click', closePreview);
    container.querySelector('#budget-import-preview-modal')?.addEventListener('click', (e) => {
      if (e.target?.id === 'budget-import-preview-modal') closePreview();
    });

    container.querySelector('#budget-import-preview-apply')?.addEventListener('click', async () => {
      if (!state.importFile) { toast.error('Fichier import introuvable. Relancez l\'analyse.'); return; }
      try {
        setState({ importLoading: true });
        const result = await chiffrageApi.applyBudgetDetailsImport(state.importFile);
        const msg = `Import terminé : ${result.created || 0} ajoutée(s), ${result.skipped || 0} déjà existante(s), ${result.duplicates_in_file || 0} doublon(s) fichier ignoré(s).`;
        if (result.total_errors) toast.warning(msg + ` ${result.total_errors} erreur(s).`);
        else toast.success(msg);
        state.preview = null;
        state.importFile = null;
        state.importLoading = false;
        state.page = 1;
        await load();
      } catch (err) {
        console.error('[BudgetDetails] apply import error', err);
        state.importLoading = false;
        toast.error(err?.message || 'Erreur lors de l\'import');
        render();
      }
    });
  }

  return {
    async render() {
      container = document.createElement('div');
      container.className = 'page chiffrage-budget-page';
      render();
      await load();
      return container;
    },
    unmount() { container = null; }
  };
}
