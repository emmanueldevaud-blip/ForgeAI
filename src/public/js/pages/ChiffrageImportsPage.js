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


function fmtDate(v){ if(!v) return '-'; try{return new Date(v).toLocaleString('fr-FR');}catch{return v;} }
function badge(status){
  const m={analyzed:['Analysé','badge-warning'],validated:['Validé','badge-success'],integrated:['Intégré','badge-success'],rejected:['Rejeté','badge-secondary']};
  const [l,c]=m[status]||[status||'-','badge-secondary']; return `<span class="badge ${c}">${escapeHtml(l)}</span>`;
}

export function createChiffrageImportsPage() {
  let container = null;
  let state = { projects: [], budgets: [], projectId: '', budgetId: '', file: null, loading: false, batches: [], selectedBatch: null, rows: [], error: null, uploading: false, lastVersionId: null };

  function setState(p){ state = { ...state, ...p }; render(); }

  async function loadProjects() {
    try {
      const res = await chiffrageApi.listProjects({ page:1, page_size:200 });
      setState({ projects: res.items || [] });
    } catch (e) { setState({ error: e?.message || 'Erreur chargement projets' }); }
  }
  async function loadBudgets(projectId) {
    if (!projectId) { setState({ budgets: [], budgetId: '' }); return; }
    try {
      const res = await chiffrageApi.listBudgets(projectId);
      const budgets = res.items || [];
      setState({ budgets, budgetId: budgets[0]?.id ? String(budgets[0].id) : '' });
    } catch (e) { toast.show(e?.message || 'Erreur chargement budgets', 'error'); }
  }
  async function loadBatches() {
    try {
      const params = {};
      if (state.projectId) params.project_id = state.projectId;
      if (state.budgetId) params.budget_id = state.budgetId;
      const res = await chiffrageApi.listImports(params);
      setState({ batches: res.items || [] });
    } catch (e) { /* non bloquant */ }
  }
  async function selectBatch(batchId) {
    try {
      const [batch, rowsRes] = await Promise.all([
        chiffrageApi.getImport(batchId),
        chiffrageApi.getImportRows(batchId, { limit: 200 }),
      ]);
      setState({ selectedBatch: batch, rows: rowsRes.items || [] });
    } catch (e) { toast.show(e?.message || 'Erreur chargement du lot', 'error'); }
  }

  async function analyze() {
    if (!state.projectId) { toast.show('Sélectionnez un projet.', 'error'); return; }
    if (!state.budgetId) { toast.show('Sélectionnez un budget.', 'error'); return; }
    if (!state.file) { toast.show('Sélectionnez un fichier .xlsx.', 'error'); return; }
    setState({ uploading: true, error: null });
    try {
      const batch = await chiffrageApi.analyzeImport({ projectId: state.projectId, budgetId: state.budgetId, file: state.file });
      toast.show('Fichier analysé. Vérifiez le staging avant validation.', 'success');
      await loadBatches();
      await selectBatch(batch.id);
    } catch (e) {
      toast.show(e?.message || "Erreur lors de l'analyse", 'error');
    } finally {
      setState({ uploading: false });
    }
  }

  async function resolveRow(rowId) {
    const b = state.selectedBatch; if (!b) return;
    const val = window.prompt('Valeur importée à appliquer (laisser vide pour juste lever le blocage) :', '');
    if (val === null) return;
    const note = window.prompt('Note de résolution (optionnel) :', '') || '';
    try {
      await chiffrageApi.resolveImportRow(b.id, rowId, { imported_value: val, note });
      toast.show('Anomalie marquée résolue.', 'success');
      await loadBatches();
      await selectBatch(b.id);
    } catch (e) { toast.show(e?.message || 'Résolution impossible', 'error'); }
  }

  async function validateSelected() {
    const b = state.selectedBatch;
    if (!b) return;
    if (b.rows_blocking > 0) { toast.show('Validation impossible: anomalies bloquantes présentes.', 'error'); return; }
    if (b.status === 'integrated' || b.status === 'validated') { toast.show('Ce lot est déjà validé.', 'warning'); return; }
    const ok = await ConfirmDialog.confirm({
      title: 'Valider l\'import',
      message: `Valider le lot ${b.reference} et créer une nouvelle version de budget ? (aucun écrasement, baseline inchangée)`,
      confirmText: 'Valider l\'import',
      cancelText: 'Annuler',
      danger: false,
    });
    if (!ok) return;
    try {
      const res = await chiffrageApi.validateImport(b.id);
      toast.show(res.message || 'Import validé.', 'success');
      await loadBatches();
      await selectBatch(b.id);
      if (res && res.version_id) {
        // lien rapide vers la version matérialisée
        state.lastVersionId = res.version_id;
        render();
      }
    } catch (e) {
      toast.show(e?.message || 'Erreur validation import', 'error');
    }
  }

  function bind() {
    container.querySelector('#chi-imp-project')?.addEventListener('change', async (e) => {
      state.projectId = e.target.value; await loadBudgets(state.projectId); await loadBatches(); render();
    });
    container.querySelector('#chi-imp-budget')?.addEventListener('change', async (e) => { state.budgetId = e.target.value; await loadBatches(); render(); });
    container.querySelector('#chi-imp-file')?.addEventListener('change', (e) => { state.file = e.target.files?.[0] || null; });
    container.querySelector('#chi-imp-analyze')?.addEventListener('click', analyze);
    container.querySelector('#chi-imp-refresh')?.addEventListener('click', async () => { await loadBatches(); if (state.selectedBatch) await selectBatch(state.selectedBatch.id); });
    container.querySelectorAll('[data-action="open-batch"]').forEach(btn => btn.addEventListener('click', () => selectBatch(Number(btn.dataset.id))));
    container.querySelector('#chi-imp-validate')?.addEventListener('click', validateSelected);
    container.querySelectorAll('[data-action="resolve-row"]').forEach(btn => btn.addEventListener('click', () => resolveRow(Number(btn.dataset.rowId))));
  }

  function renderRows() {
    const rows = state.rows || [];
    if (!rows.length) return '<div class="empty-state">Aucune ligne de staging chargée.</div>';
    return `<div class="table-responsive"><table class="table">
      <thead><tr><th>Ligne</th><th>Niv.</th><th>Ar/El/Se</th><th>Code ratio</th><th>Libellé</th><th>Qté</th><th>Formule</th><th>Valeur cache</th><th>Valeur importée</th><th>Statut</th><th>Anomalies</th><th>Action</th></tr></thead>
      <tbody>${rows.map(r => `
        <tr class="${r.is_blocking ? 'row-warning' : ''}">
          <td>${r.row_number}</td>
          <td>${r.level ?? ''}</td>
          <td>${escapeHtml([r.area_code,r.element_code,r.subelement_code].filter(Boolean).join(' / ') || '-')}</td>
          <td>${escapeHtml(r.ratio_code || '-')}</td>
          <td title="${escapeHtml(r.label_raw||'')}">${escapeHtml((r.label_raw||'').slice(0,60))}</td>
          <td>${escapeHtml(r.quantity_raw || '')}</td>
          <td title="${escapeHtml(r.formula_origin||'')}">${escapeHtml((r.formula_origin||'').slice(0,25))}</td>
          <td>${escapeHtml(r.computed_value_in_file || '')}</td>
          <td>${escapeHtml(r.imported_value ?? '')}</td>
          <td>${escapeHtml(r.resolution_status || '')}</td>
          <td>${escapeHtml((r.anomaly_messages||[]).join(' | ') || '')}</td>
          <td>${(r.is_blocking && state.selectedBatch && state.selectedBatch.status !== 'integrated' && state.selectedBatch.status !== 'validated') ? `<button class="btn btn-sm btn-secondary" data-action="resolve-row" data-row-id="${r.id}">Résoudre</button>` : ''}</td>
        </tr>`).join('')}</tbody></table></div>`;
  }

  function render() {
    if (!container) return;
    const b = state.selectedBatch;
    container.innerHTML = `
      <div class="page-header" style="display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;">
        <div>
          <h1>Chiffrage — Imports Excel</h1>
          <p class="text-muted">Lot 2 : upload, analyse, staging/anomalies, validation explicite. Aucun import Ratios/Articles. Aucune écriture métier avant validation.</p>
        </div>
        <div><button class="btn btn-secondary" id="chi-imp-refresh">Actualiser</button></div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <h2>1. Analyser un fichier</h2>
        <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;align-items:end;">
          <label class="form-group"><span>Projet *</span>
            <select class="form-control" id="chi-imp-project">
              <option value="">Sélectionner...</option>
              ${state.projects.map(p => `<option value="${p.id}" ${String(state.projectId)===String(p.id)?'selected':''}>${escapeHtml(p.reference ? p.reference+' - ' : '')}${escapeHtml(p.name)}</option>`).join('')}
            </select>
          </label>
          <label class="form-group"><span>Budget *</span>
            <select class="form-control" id="chi-imp-budget">
              <option value="">Sélectionner...</option>
              ${state.budgets.map(x => `<option value="${x.id}" ${String(state.budgetId)===String(x.id)?'selected':''}>${escapeHtml(x.name)}</option>`).join('')}
            </select>
          </label>
          <label class="form-group"><span>Fichier Excel (.xlsx) *</span>
            <input class="form-control" id="chi-imp-file" type="file" accept=".xlsx">
          </label>
          <div>
            <button class="btn btn-primary" id="chi-imp-analyze" ${state.uploading?'disabled':''}>${state.uploading?'Analyse...':'Analyser (staging)'}</button>
          </div>
        </div>
        <p class="text-muted" style="margin-top:8px;">Feuille cible : <code>Budget Details</code> / <code>Tab_Chiffrage</code>. Les feuilles <code>*-Explications</code>, Ratios et Articles ne sont pas importées.</p>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <h2>2. Lots d'import</h2>
        <div class="table-responsive"><table class="table">
          <thead><tr><th>Réf</th><th>Fichier</th><th>Statut</th><th>Lignes</th><th>L5</th><th>Importables</th><th>Bloquantes</th><th>Formules non résolues</th><th>Date</th><th></th></tr></thead>
          <tbody>
            ${(state.batches||[]).map(x => `<tr>
              <td>${escapeHtml(x.reference.slice(0,8))}</td>
              <td title="${escapeHtml(x.file_name)}">${escapeHtml(x.file_name)}</td>
              <td>${badge(x.status)}</td>
              <td>${x.rows_total}</td><td>${x.rows_level5}</td><td>${x.rows_importable}</td><td>${x.rows_blocking}</td><td>${x.rows_unresolved_formula}</td>
              <td>${fmtDate(x.uploaded_at)}</td>
              <td><button class="btn btn-sm btn-secondary" data-action="open-batch" data-id="${x.id}">Ouvrir</button></td>
            </tr>`).join('') || '<tr><td colspan="10" class="empty-state">Aucun import analysé.</td></tr>'}
          </tbody></table></div>
      </div>

      ${b ? `
      <div class="card">
        <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start;flex-wrap:wrap;">
          <div>
            <h2>3. Prévisualisation / staging — lot ${escapeHtml(b.reference.slice(0,8))}</h2>
            <p class="text-muted">Projet #${b.project_id} / Budget #${b.budget_id} — Feuille: ${escapeHtml(b.source_sheet||'-')} — Hash: <code>${escapeHtml((b.file_hash_sha256||'').slice(0,16))}…</code> — ${badge(b.status)}</p>
            ${b.anomaly_summary?.duplicate_hash_detected ? `<div class="alert alert-warning">Doublon détecté : un import avec le même hash existe déjà (lot #${b.anomaly_summary.duplicate_batch_id}). Aucune validation automatique.</div>` : ''}
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
            <button class="btn btn-primary" id="chi-imp-validate" ${(b.status==='integrated'||b.status==='validated'||b.rows_blocking>0)?'disabled':''}>Valider l'import (crée version)</button>
            ${state.lastVersionId ? `<a class="btn btn-secondary" href="#/chiffrage/versions/${state.lastVersionId}">Ouvrir version #${state.lastVersionId}</a>` : ''}
          </div>
        </div>
        <div style="display:flex;gap:16px;flex-wrap:wrap;margin:12px 0;">
          <div><strong>Total lignes:</strong> ${b.rows_total}</div>
          <div><strong>L5:</strong> ${b.rows_level5}</div>
          <div><strong>Importables:</strong> ${b.rows_importable}</div>
          <div><strong>Bloquantes:</strong> ${b.rows_blocking}</div>
          <div><strong>Formules non résolues:</strong> ${b.rows_unresolved_formula}</div>
          <div><strong>Hiérarchie manquante:</strong> ${b.rows_missing_hierarchy}</div>
        </div>
        <p class="text-muted">Les lignes L1-L4 sont conservées en staging/trace mais les agrégats seront recalculés côté serveur (Lot 4). Les valeurs non résolues ne sont jamais remplacées par 0.</p>
        ${renderRows()}
      </div>` : ''}
    `;
    bind();
  }

  return {
    async render() {
      container = document.createElement('div');
      container.className = 'page chiffrage-imports-page';
      render();
      await loadProjects();
      await loadBatches();
      return container;
    },
    unmount(){ container = null; }
  };
}
