import { chiffrageApi } from '../services/chiffrageApi.js';
import { showToast } from '../components/Toast.js';

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}


function fmt(n) {
  if (n === null || n === undefined || n === '') return '-';
  const num = Number(n);
  if (Number.isNaN(num)) return String(n);
  return num.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const LEVEL_LABEL = {1:'L1 Total',2:'L2 Area',3:'L3 Élément',4:'L4 Sous-élément',5:'L5 Détail'};

export function createChiffrageVersionDetailPage() {
  let container = null;
  let state = { versionId: null, version: null, lines: [], level: 'all', anomaliesOnly: false, loading: false, error: null };

  function setState(p){ state = { ...state, ...p }; render(); }

  async function load() {
    if (!state.versionId) return;
    setState({ loading: true, error: null });
    try {
      const params = { limit: 2000 };
      if (state.level !== 'all') params.level = state.level;
      if (state.anomaliesOnly) params.anomalies_only = true;
      const [version, linesRes] = await Promise.all([
        chiffrageApi.getVersion(state.versionId),
        chiffrageApi.listVersionLines(state.versionId, params),
      ]);
      setState({ version, lines: linesRes.items || [], loading: false });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur chargement version' });
    }
  }

  function bind() {
    container.querySelector('#ver-level')?.addEventListener('change', (e)=>{ state.level = e.target.value; load(); });
    container.querySelector('#ver-anom')?.addEventListener('change', (e)=>{ state.anomaliesOnly = e.target.checked; load(); });
    container.querySelector('#ver-refresh')?.addEventListener('click', load);
    container.querySelector('#ver-back')?.addEventListener('click', ()=>{ window.location.hash = '#/chiffrage/projects'; });
  }

  function render() {
    if (!container) return;
    const v = state.version;
    const lines = state.lines || [];
    const aggregates = lines.filter(l => l.level >=1 && l.level <=4);
    const details = lines.filter(l => l.level === 5);
    container.innerHTML = `
      <div class="page-header" style="display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;">
        <div>
          <button class="btn btn-secondary btn-sm" id="ver-back" style="margin-bottom:8px;">← Retour</button>
          <h1>Chiffrage — Version ${v ? `#${v.version_number}` : ''}</h1>
          <p class="text-muted">Lignes matérialisées (L5) et agrégats serveur (L1-L4). Les valeurs source importées sont conservées.</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;"><a class="btn btn-secondary" href="/chiffrage/versions/${state.versionId}/export.csv" target="_blank">Export CSV</a><a class="btn btn-secondary" href="/chiffrage/versions/${state.versionId}/export.xlsx" target="_blank">Export XLSX</a><a class="btn btn-secondary" href="/chiffrage/versions/${state.versionId}/export.pdf" target="_blank">Synthèse PDF</a><button class="btn btn-secondary" id="ver-refresh">Actualiser</button></div>
      </div>

      ${state.error ? `<div class="alert alert-danger">${escapeHtml(state.error)}</div>` : ''}
      ${v ? `
      <div class="card" style="margin-bottom:16px;">
        <div style="display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px;">
          <div><div class="text-muted">Version</div><strong>v${v.version_number}</strong></div>
          <div><div class="text-muted">Statut</div><strong>${escapeHtml(v.status)}</strong></div>
          <div><div class="text-muted">Source</div><strong>${escapeHtml(v.source_type||'-')}</strong></div>
          <div><div class="text-muted">Total HT</div><strong>${fmt(v.total_excl_inflation)}</strong></div>
          <div><div class="text-muted">Inflation</div><strong>${fmt(v.total_inflation)}</strong></div>
          <div><div class="text-muted">Total TTC infl.</div><strong>${fmt(v.total_incl_inflation)}</strong></div>
        </div>
      </div>` : ''}

      <div class="card" style="margin-bottom:16px;">
        <div style="display:flex;gap:12px;align-items:end;flex-wrap:wrap;">
          <label class="form-group"><span>Niveau</span>
            <select class="form-control" id="ver-level">
              <option value="all" ${state.level==='all'?'selected':''}>Tous</option>
              <option value="1" ${state.level==='1'?'selected':''}>L1 Total</option>
              <option value="2" ${state.level==='2'?'selected':''}>L2 Area</option>
              <option value="3" ${state.level==='3'?'selected':''}>L3 Élément</option>
              <option value="4" ${state.level==='4'?'selected':''}>L4 Sous-élément</option>
              <option value="5" ${state.level==='5'?'selected':''}>L5 Détail</option>
            </select>
          </label>
          <label class="form-group" style="display:flex;gap:8px;align-items:center;"><input type="checkbox" id="ver-anom" ${state.anomaliesOnly?'checked':''}> <span>Anomalies seulement</span></label>
          <div class="text-muted">${lines.length} ligne(s) affichée(s)</div>
        </div>
      </div>

      <div class="card" style="margin-bottom:16px;">
        <h2>Agrégats (L1-L4)</h2>
        <div class="table-responsive"><table class="table">
          <thead><tr><th>Niveau</th><th>Code</th><th>Libellé</th><th>Qté</th><th>UdM</th><th>Montant HT</th><th>Inflation</th><th>Total infl.</th><th>Anomalies</th></tr></thead>
          <tbody>
            ${(state.level==='all' || state.level!=='5' ? aggregates : []).map(l => `
              <tr style="${l.level===1?'font-weight:700;':''}">
                <td>${escapeHtml(LEVEL_LABEL[l.level]||String(l.level))}</td>
                <td>${escapeHtml([l.area_code,l.element_code,l.subelement_code].filter(Boolean).join(' / ') || '-')}</td>
                <td>${escapeHtml(l.label||'')}</td>
                <td>${fmt(l.quantity)}</td>
                <td>${escapeHtml(l.unit_code||'')}</td>
                <td>${fmt(l.amount_excl_inflation)}</td>
                <td>${fmt(l.inflation_amount)}</td>
                <td>${fmt(l.amount_incl_inflation)}</td>
                <td>${escapeHtml((l.anomaly_flags||[]).join(', ')||'')}</td>
              </tr>`).join('') || `<tr><td colspan="9" class="empty-state">${state.loading?'Chargement...':'Aucun agrégat.'}</td></tr>`}
          </tbody>
        </table></div>
      </div>

      <div class="card">
        <h2>Lignes de détail (L5)</h2>
        <div class="table-responsive"><table class="table">
          <thead><tr><th>#</th><th>Area</th><th>Elem.</th><th>Sous-élém.</th><th>Code ratio</th><th>Libellé</th><th>Option/Phase</th><th>Qté</th><th>UdM</th><th>PU</th><th>Total HT</th><th>Infl.</th><th>Total infl.</th><th>Formule</th><th>Source Qté</th><th>Source Total</th><th>Anomalies</th></tr></thead>
          <tbody>
            ${(state.level==='all' || state.level==='5' ? details : []).map(l => `
              <tr class="${(l.anomaly_flags&&l.anomaly_flags.length)?'row-warning':''}">
                <td>${l.source_row_number ?? ''}</td>
                <td>${escapeHtml(l.area_code||'')}</td>
                <td>${escapeHtml(l.element_code||'')}</td>
                <td>${escapeHtml(l.subelement_code||'')}</td>
                <td>${escapeHtml(l.ratio_code||'')}</td>
                <td title="${escapeHtml(l.label||'')}">${escapeHtml((l.label||'').slice(0,50))}</td>
                <td>${escapeHtml(l.option_phase||'')}</td>
                <td>${fmt(l.quantity)}</td>
                <td>${escapeHtml(l.unit_code||'')}</td>
                <td>${fmt(l.unit_cost)}</td>
                <td>${fmt(l.amount_excl_inflation)}</td>
                <td>${fmt(l.inflation_amount)}</td>
                <td>${fmt(l.amount_incl_inflation)}</td>
                <td title="${escapeHtml(l.quantity_formula||'')}">${escapeHtml((l.quantity_formula||'').slice(0,18))}</td>
                <td>${escapeHtml(l.source_quantity||'')}</td>
                <td>${escapeHtml(l.source_amount_excl_inflation||'')}</td>
                <td title="${escapeHtml((l.anomaly_flags||[]).join(', '))}">${escapeHtml((l.anomaly_flags||[]).slice(0,2).join(', '))}</td>
              </tr>`).join('') || `<tr><td colspan="17" class="empty-state">${state.loading?'Chargement...':'Aucune ligne L5.'}</td></tr>`}
          </tbody>
        </table></div>
      </div>`;
    bind();
  }

  return {
    async render(route) {
      container = document.createElement('div');
      container.className = 'page chiffrage-version-page';
      state.versionId = Number(route?.params?.id || route?.id);
      render();
      await load();
      return container;
    },
    unmount(){ container = null; }
  };
}
