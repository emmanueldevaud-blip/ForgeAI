import { chiffrageApi } from '../services/chiffrageApi.js';
import { toast } from '../components/Toast.js';

const TERRITORIES = [
  { key: 'fra', label: 'FRA', currency: 'EUR' },
  { key: 'glp', label: 'GLP', currency: 'EUR' },
  { key: 'guf', label: 'GUF', currency: 'EUR' },
  { key: 'idf', label: 'IDF', currency: 'EUR' },
  { key: 'mtq', label: 'MTQ', currency: 'EUR' },
  { key: 'myt', label: 'MYT', currency: 'EUR' },
  { key: 'mus', label: 'MUS', currency: 'MUR' },
  { key: 'reu', label: 'REU', currency: 'EUR' },
  { key: 'syc', label: 'SYC', currency: 'SCR' },
];

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
function fmtNum(n, decimals = 2) {
  if (n === null || n === undefined || n === '') return '-';
  const x = Number(n);
  if (Number.isNaN(x)) return String(n);
  return x.toLocaleString('fr-FR', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}
function fmtDate(v) {
  if (!v) return '-';
  const s = String(v);
  return s.slice(0, 10) || '-';
}
function fmtPct(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (Number.isNaN(n)) return '-';
  const sign = n > 0 ? '+' : '';
  return sign + (n * 100).toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %';
}
function norm(v) { return (v ?? '').toString().trim().toLowerCase(); }

export function createChiffrageStandardsPage() {
  let container = null;
  const state = {
    activeTab: 'articles',
    // article cost
    loading: false,
    error: null,
    items: [],
    total: 0,
    page: 1,
    page_size: 100,
    q: '',
    category: '',
    categories: [],
    expanded: {},
    importPreview: null,
    importFile: null,
    importing: false,
    importModalOpen: false,
    // catalogue articles
    catLoading: false,
    catError: null,
    catItems: [],
    catTotal: 0,
    catPage: 1,
    catPageSize: 100,
    anaQ: '',
    anaCategory: '',
    anaTerritory: '',
    anaSupplier: '',
    anaMinScore: 50,
    anaReference: 'article_cost',
    anaIncludeUnmatched: false,
    anaItems: [],
    anaTerritories: [],
    anaLoading: false,
    anaError: null,
    anaTotal: 0,
    anaOffset: 0,
    anaLimit: 200,
    anaConvItems: [],
    anaConvLoading: false,
    anaConvError: null,
    anaConvForm: { id:null, code_hub:'', code_std:'', label:'', real_unit:'', ref_unit:'', factor_real_to_ref:'', note:'' },
    catQ: '',
    catCategory: '',
    catTerritory: '',
    catSupplier: '',
    catCategories: [],
    catTerritories: [],
    catSuppliers: [],
    catExpanded: {},
    catImportPreview: null,
    catImportFile: null,
    catImporting: false,
    catImportModalOpen: false,
    // referentiels (existing)
    stdItems: [],
    stdSelected: null,
    stdProjects: [],
    stdVersions: [],
    stdProjectId: '',
    stdVersionId: '',
    stdCompare: null,
    stdForm: { name:'',typology:'SALLE_DE_CULTE',unit_code:'m2_batiment',currency_code:'EUR',version_label:'',notes:'' },
    stdLineForm: {area_code:'',element_code:'',subelement_code:'',label:'',amount:'',unit_code:''},
    stdLines: [],
  };

  function setState(patch) { Object.assign(state, patch); render(); }

  async function loadArticles() {
    setState({ loading: true, error: null });
    try {
      const res = await chiffrageApi.listStandardArticleCosts({
        q: state.q || undefined,
        category: state.category || undefined,
        page: state.page,
        page_size: state.page_size,
      });
      const items = Array.isArray(res?.items) ? res.items : [];
      // build categories from loaded data (all pages approximation) + keep existing
      const cats = new Set(state.categories || []);
      items.forEach(it => { const c = (it.category || '').trim(); if (c) cats.add(c); });
      setState({ loading: false, items, total: res?.total || 0, categories: Array.from(cats).sort((a,b)=>a.localeCompare(b,'fr')) });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur de chargement des articles' });
    }
  }

  async function loadAllCategoriesOnce() {
    // load a larger page once to populate category filter if empty
    if ((state.categories || []).length) return;
    try {
      const res = await chiffrageApi.listStandardArticleCosts({ page: 1, page_size: 500 });
      const cats = new Set();
      (res?.items || []).forEach(it => { const c = (it.category || '').trim(); if (c) cats.add(c); });
      if (cats.size) { state.categories = Array.from(cats).sort((a,b)=>a.localeCompare(b,'fr')); render(); }
    } catch (_) {}
  }

  // --- Catalogue articles ---
  function catGroupKey(it) {
    return (it.code_std || '').trim() || ((it.code_hub || '').trim() ? `HUB:${(it.code_hub||'').trim()}` : '') || `${(it.title||'').trim()}__${(it.manufacturer||'').trim()}`;
  }
  function normalizeTerritories(t) {
    const v = (t || '').trim();
    if (!v) return [];
    const low = v.toLowerCase();
    if (low.includes('france') && low.includes('guadeloupe')) return ['France', 'Guadeloupe'];
    // split common separators just in case
    if (v.includes(';') || v.includes('|') || v.includes('/')) {
      const parts = v.split(/[;|/]/).map(x => x.replace(/[#]/g, '').trim()).filter(Boolean);
      if (parts.length > 1) return parts;
    }
    return [v];
  }
  function groupCatalogueItems(items) {
    const map = new Map();
    for (const it of items) {
      const key = catGroupKey(it);
      if (!map.has(key)) {
        map.set(key, {
          key,
          code_std: it.code_std || '',
          code_hub: it.code_hub || '',
          category: it.category || '',
          title: it.title || '',
          manufacturer: it.manufacturer || '',
          supplier: it.supplier || '',
          base_unit: it.base_unit || '',
          item_type: it.item_type || '',
          image_name: it.image_name || '',
          remark: it.remark || '',
          byTerritory: {},
          territories: [],
          _rep: it,
        });
      }
      const g = map.get(key);
      const terrs = normalizeTerritories(it.territory);
      if (terrs.length) {
        for (const terr of terrs) {
          if (!g.byTerritory[terr]) g.territories.push(terr);
          g.byTerritory[terr] = it; // same source row copied into both territories
        }
      } else {
        g._rep = it;
      }
      // fill missing representative fields
      for (const f of ['code_std','code_hub','category','title','manufacturer','supplier','base_unit','item_type','image_name']) {
        if (!g[f] && it[f]) g[f] = it[f];
      }
    }
    return Array.from(map.values());
  }

  async function loadCatalogue() {
    setState({ catLoading: true, catError: null });
    try {
      // load all pages for grouping by territory
      let all = [];
      let page = 1;
      const pageSize = 500;
      let total = 0;
      const territoryFilter = state.catTerritory || undefined;
      while (true) {
        const res = await chiffrageApi.listCatalogueArticles({
          q: state.catQ || undefined,
          category: state.catCategory || undefined,
          // territory filtered client-side to handle combined values like "France;#Guadeloupe"
          territory: undefined,
          supplier: state.catSupplier || undefined,
          page,
          page_size: pageSize,
        });
        const items = Array.isArray(res?.items) ? res.items : [];
        total = res?.total || total;
        all = all.concat(items);
        if (!items.length || all.length >= total || items.length < pageSize) break;
        page += 1;
        if (page > 20) break; // safety
      }
      const cats = new Set(state.catCategories || []);
      const terrs = new Set(state.catTerritories || []);
      const supps = new Set(state.catSuppliers || []);
      all.forEach(it => {
        const terrList = normalizeTerritories(it.territory);
        if ((it.category||'').trim()) cats.add(it.category.trim());
        terrList.forEach(t => terrs.add(t));
        if ((it.supplier||'').trim()) supps.add(it.supplier.trim());
      });
      const filtered = territoryFilter
        ? all.filter(it => normalizeTerritories(it.territory).includes(territoryFilter))
        : all;
      const grouped = groupCatalogueItems(filtered);
      setState({
        catLoading: false,
        catItems: grouped,
        catTotal: grouped.length,
        catRawTotal: total,
        catCategories: Array.from(cats).sort((a,b)=>a.localeCompare(b,'fr')),
        catTerritories: Array.from(terrs).sort((a,b)=>a.localeCompare(b,'fr')),
        catSuppliers: Array.from(supps).sort((a,b)=>a.localeCompare(b,'fr')),
      });
    } catch (e) {
      setState({ catLoading: false, catError: e?.message || 'Erreur de chargement du catalogue' });
    }
  }

  async function loadCatalogueFiltersOnce() {
    if ((state.catCategories || []).length && (state.catTerritories || []).length) return;
    try {
      const res = await chiffrageApi.listCatalogueArticles({ page: 1, page_size: 500 });
      const cats = new Set(), terrs = new Set(), supps = new Set();
      (res?.items || []).forEach(it => {
        if ((it.category||'').trim()) cats.add(it.category.trim());
        if ((it.territory||'').trim()) terrs.add(it.territory.trim());
        if ((it.supplier||'').trim()) supps.add(it.supplier.trim());
      });
      if (cats.size || terrs.size || supps.size) {
        state.catCategories = Array.from(cats).sort((a,b)=>a.localeCompare(b,'fr'));
        state.catTerritories = Array.from(terrs).sort((a,b)=>a.localeCompare(b,'fr'));
        state.catSuppliers = Array.from(supps).sort((a,b)=>a.localeCompare(b,'fr'));
        render();
      }
    } catch (_) {}
  }

  function openCatImportModal() { state.catImportPreview = null; state.catImportFile = null; state.catImportModalOpen = true; render(); }
  function closeCatImportModal() { state.catImportModalOpen = false; state.catImportPreview = null; state.catImportFile = null; render(); }

  async function onCatImportFileChange(file) {
    if (!file) return;
    state.catImportFile = file;
    state.catImportModalOpen = true;
    setState({ catImporting: true });
    try {
      const preview = await chiffrageApi.previewImportCatalogueArticles(file);
      state.catImportPreview = preview;
      state.catImportModalOpen = true;
      setState({ catImporting: false });
    } catch (e) {
      state.catImportModalOpen = true;
      setState({ catImporting: false });
      toast.show(e?.message || 'Erreur aperçu import catalogue', 'error');
    }
  }

  async function applyCatImport() {
    if (!state.catImportFile) { toast.show('Sélectionnez un fichier.', 'error'); return; }
    state.catImportModalOpen = true;
    setState({ catImporting: true });
    try {
      const res = await chiffrageApi.applyImportCatalogueArticles(state.catImportFile);
      toast.show(`Import terminé : ${res.imported_rows || 0} ajoutée(s), ${res.skipped_existing_rows || 0} déjà existante(s).`, 'success');
      closeCatImportModal();
      state.catPage = 1;
      state.catCategories = []; state.catTerritories = []; state.catSuppliers = [];
      await loadCatalogue();
      await loadCatalogueFiltersOnce();
    } catch (e) {
      state.catImportModalOpen = true;
      setState({ catImporting: false });
      toast.show(e?.message || "Erreur import catalogue", 'error');
    }
  }


  // --- import ---
  function openImportModal() {
    state.importPreview = null; state.importFile = null; state.importModalOpen = true;
    render();
  }
  function closeImportModal() {
    state.importModalOpen = false; state.importPreview = null; state.importFile = null;
    render();
  }

  async function onImportFileChange(file) {
    if (!file) return;
    state.importFile = file;
    state.importModalOpen = true;
    setState({ importing: true });
    try {
      const preview = await chiffrageApi.previewImportStandardArticleCosts(file);
      state.importPreview = preview;
      state.importModalOpen = true;
      setState({ importing: false });
    } catch (e) {
      state.importModalOpen = true;
      setState({ importing: false });
      toast.show(e?.message || 'Erreur aperçu import', 'error');
    }
  }

  async function applyImport() {
    if (!state.importFile) { toast.show('Sélectionnez un fichier.', 'error'); return; }
    state.importModalOpen = true;
    setState({ importing: true });
    try {
      const res = await chiffrageApi.applyImportStandardArticleCosts(state.importFile);
      toast.show(`Import terminé : ${res.imported_rows || 0} ajoutée(s), ${res.skipped_existing_rows || 0} déjà existante(s).`, 'success');
      closeImportModal();
      state.page = 1;
      state.categories = [];
      await loadArticles();
      await loadAllCategoriesOnce();
    } catch (e) {
      state.importModalOpen = true;
      setState({ importing: false });
      toast.show(e?.message || "Erreur import articles", 'error');
    }
  }

  // --- Analyse articles (Article Cost vs Catalogue vs Cout reel) ---
  async function loadUnitConversions() {
    state.anaConvLoading = true;
    state.anaConvError = null;
    try { render(); } catch (_) {}
    try {
      const res = await chiffrageApi.listUnitConversions({ q: state.anaQ || undefined });
      state.anaConvItems = Array.isArray(res) ? res : (res?.items || []);
    } catch (e) {
      state.anaConvError = e?.message || 'Erreur chargement conversions unit?s';
      state.anaConvItems = [];
    } finally {
      state.anaConvLoading = false;
      try { render(); } catch (_) {}
    }
  }

  async function loadArticleAnalysis() {
    state.anaLoading = true;
    state.anaError = null;
    try { render(); } catch (_) {}
    // S'assurer que les filtres cat?gories/territoires/fournisseurs sont disponibles
    if (!(state.catCategories || []).length || !(state.catTerritories || []).length) {
      loadCatalogueFiltersOnce().catch(() => {});
    }
    try {
      const res = await chiffrageApi.getArticleCostAnalysis({
        q: state.anaQ || undefined,
        category: state.anaCategory || undefined,
        territory: state.anaTerritory || undefined,
        supplier: state.anaSupplier || undefined,
        min_score: Number(state.anaMinScore ?? 50),
        reference: state.anaReference || 'article_cost',
        include_unmatched: !!state.anaIncludeUnmatched,
        limit: state.anaLimit || 200,
        offset: state.anaOffset || 0,
      });
      const _anaItems = res.items || [];
      const _anaMaxAbsDelta = (item) => {
        const comp = item?.comparison || {};
        let max = null;
        for (const t of Object.keys(comp)) {
          const v = comp[t]?.delta_pct;
          if (v === null || v === undefined || Number.isNaN(Number(v))) continue;
          const a = Math.abs(Number(v));
          if (max === null || a > max) max = a;
        }
        return max;
      };
      _anaItems.sort((a, b) => {
        const da = _anaMaxAbsDelta(a);
        const db = _anaMaxAbsDelta(b);
        if (da === null && db === null) return (Number(b?.matched_costs_count || 0) - Number(a?.matched_costs_count || 0));
        if (da === null) return 1;
        if (db === null) return -1;
        if (db !== da) return db - da;
        return (Number(b?.matched_costs_count || 0) - Number(a?.matched_costs_count || 0));
      });
      state.anaItems = _anaItems;
      state.anaTotal = res.total || 0;
      state.anaTerritories = res.territories || [];
    } catch (err) {
      console.error('[Analyse articles] load error', err);
      state.anaError = err?.message || 'Erreur chargement analyse articles';
      state.anaItems = [];
      state.anaTotal = 0;
    } finally {
      state.anaLoading = false;
      try { render(); } catch (e) {
        console.error('[Analyse articles] render error', e);
        state.anaError = 'Erreur affichage analyse: ' + (e?.message || e);
        state.anaItems = [];
        try { render(); } catch (_) {}
      }
    }
  }

  function deltaBadge(deltaPct) {
    if (deltaPct === null || deltaPct === undefined || Number.isNaN(deltaPct)) return '<span class="badge badge-secondary">-</span>';
    const v = Number(deltaPct);
    const sign = v > 0 ? '+' : '';
    const color = v <= 0 ? 'background:#dcfce7;color:#166534;' : (v <= 10 ? 'background:#fef3c7;color:#92400e;' : 'background:#fee2e2;color:#991b1b;');
    return `<span class="badge" style="${color}">${sign}${v.toFixed(1)}%</span>`;
  }

  function scoreBadge(score) {
    const s = Number(score || 0);
    const color = s >= 90 ? 'background:#dcfce7;color:#166534;' : (s >= 70 ? 'background:#dbeafe;color:#1d4ed8;' : (s >= 50 ? 'background:#fef3c7;color:#92400e;' : 'background:#fee2e2;color:#991b1b;'));
    return `<span class="badge" style="${color}">${s}%</span>`;
  }

  function fmtMoney(v) {
    if (v === null || v === undefined || v === '') return '-';
    const n = Number(v);
    if (Number.isNaN(n)) return '-';
    return n.toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function renderAnalyseTab() {
    const rows = state.anaItems || [];
    const territories = (state.anaTerritories && state.anaTerritories.length ? state.anaTerritories : ['France', 'Guadeloupe']).filter(Boolean);
    const showTerritories = state.anaTerritory ? [state.anaTerritory] : territories;

    if (state.anaLoading) return '<div class="empty-state">Chargement analyse articles...</div>';
    if (state.anaError) return `<div class="alert alert-danger">${escapeHtml(state.anaError)}</div>`;
    if (!rows.length) return '<div class="empty-state">Aucune donnée chargée. Cliquez sur <strong>Actualiser</strong> pour lancer l\'analyse (comparaison par code article / référence).</div>';

    return `
      <div class="alert alert-info" style="margin-bottom:12px;">
        Comparaison par article. Le co?t r?el affich? est une <strong>moyenne</strong> des lignes co?t r?el PMC correspondantes. R?f?rence ?cart : Article Cost en priorit?, sinon Catalogue.
      </div>
      <div class="table-wrapper" style="max-height:calc(100vh - 360px);overflow:auto;">
        <table class="users-table" style="font-size:12px;table-layout:auto;width:100%;">
          <thead>
            <tr>
              <th style="white-space:nowrap;">Code STD</th>
              <th style="white-space:nowrap;">Code HuB</th>
              <th style="min-width:140px;">D?signation</th>
              <th>Cat.</th>
              ${showTerritories.map(t => `<th style="white-space:nowrap;">${escapeHtml(t)}<br><span class="text-muted" style="font-weight:400;">r?f.</span></th><th style="white-space:nowrap;">${escapeHtml(t)}<br><span class="text-muted" style="font-weight:400;">r?el moy.</span></th><th style="white-space:nowrap;">${escapeHtml(t)}<br><span class="text-muted" style="font-weight:400;">?cart</span></th>`).join('')}
              <th>Fiab.</th>
              <th>Nb</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            ${rows.map(r => {
              const detailId = `ana-${String(r.key || '').replace(/[^a-zA-Z0-9_-]/g,'_')}`;
              const comp = r.comparison || {};
              return `
                <tr>
                  <td style="white-space:nowrap;">${escapeHtml(r.code_std || '-')}</td>
                  <td style="white-space:nowrap;">${escapeHtml(r.code_hub || '-')}</td>
                  <td title="${escapeHtml(r.title || '')}" style="max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(r.title || '-')}</td>
                  <td style="white-space:nowrap;">${escapeHtml(r.category || '-')}</td>
                  ${showTerritories.map(t => {
                    const c = comp[t] || {};
                    const avg = c.real_avg;
                    const ref = c.reference_price;
                    const deltaPct = c.delta_pct;
                    const refLabel = (c.article_cost_price !== null && c.article_cost_price !== undefined) ? 'AC' : ((c.catalogue_price !== null && c.catalogue_price !== undefined) ? 'Cat' : '');
                    const refUnit = c.reference_unit ? `/${escapeHtml(c.reference_unit)}` : '';
                    const realUnit = c.real_unit ? `/${escapeHtml(c.real_unit)}` : '';
                    const conv = c.conversion_applied ? `<div class="text-muted" style="font-size:10px;color:#0f766e;" title="${escapeHtml(c.conversion_note || 'Conversion appliqu?e')}">conv.</div>` : '';
                    const unitWarn = (c.unit_status === 'mismatch_unknown_factor') ? `<div style="font-size:10px;color:#b45309;" title="Unit?s diff?rentes, facteur de conversion non d?tect?">unit? ?</div>` : '';
                    const rawRef = (c.conversion_applied && c.reference_price_raw != null) ? `<div class="text-muted" style="font-size:10px;" title="${escapeHtml(c.conversion_note || '')}">r?f brute ${fmtMoney(c.reference_price_raw)}${c.reference_unit_raw ? '/' + escapeHtml(c.reference_unit_raw) : ''}</div>` : '';
                    return `
                      <td style="white-space:nowrap;" title="${escapeHtml(c.conversion_note || '')}">${fmtMoney(ref)}${refLabel ? `<div class="text-muted" style="font-size:10px;">${refLabel}${refUnit}</div>` : (refUnit ? `<div class="text-muted" style="font-size:10px;">${refUnit.slice(1)}</div>` : '')}${rawRef}</td>
                      <td style="white-space:nowrap;">${avg !== null && avg !== undefined ? `<strong>${fmtMoney(avg)}</strong><div class="text-muted" style="font-size:10px;">n=${c.real_count||0}${realUnit}</div>${conv}${unitWarn}` : '-'}</td>
                      <td style="white-space:nowrap;">${deltaBadge(deltaPct)}${(c.delta !== null && c.delta !== undefined) ? `<div class="text-muted" style="font-size:10px;">${fmtMoney(c.delta)} ?</div>` : ''}</td>`;
                  }).join('')}
                  <td>${scoreBadge(r.best_match_score || 0)}</td>
                  <td style="text-align:center;">${r.matched_costs_count || 0}</td>
                  <td><button class="btn btn-secondary btn-sm" data-ana-toggle="${escapeHtml(detailId)}">Voir</button></td>
                </tr>
                <tr id="${escapeHtml(detailId)}" style="display:none;background:var(--color-bg-secondary,#f8fafc);">
                  <td colspan="${5 + (showTerritories.length * 3) + 3}">
                    <div style="padding:8px 4px;">
                      <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:8px;">
                                            <div style="padding:8px 4px;">
                      <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:8px;">
                        <div><strong>R?f?rence utilis?e:</strong> ${escapeHtml(state.anaReference === 'article_cost' ? 'Article Cost' : 'Catalogue')}</div>
                        <div><strong>Match Article Cost:</strong> ${r.article_cost_match ? `${escapeHtml(r.article_cost_match.code || '')} - ${escapeHtml(r.article_cost_match.designation || '')} (${r.article_cost_match.score || 0}% ${escapeHtml(r.article_cost_match.reason || '')})` : '-'}</div>
                      </div>
                      <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px;">
                        ${Object.entries(r.comparison || {}).map(([terr, c]) => {
                          const conv = c.conversion_applied ? ` <span style="color:#0f766e;">(${escapeHtml(c.conversion_note || 'conversion appliqu?e')})</span>` : '';
                          const warn = (c.unit_status === 'mismatch_unknown_factor') ? ` <span style="color:#b45309;">(unit?s diff?rentes: r?el ${escapeHtml(c.real_unit || '-')} / r?f ${escapeHtml(c.reference_unit || '-')} - facteur inconnu)</span>` : '';
                          const eq = (c.unit_status === 'equivalent' && c.real_unit && c.reference_unit && norm(c.real_unit) !== norm(c.reference_unit)) ? ` <span class="text-muted">(unit?s ?quivalentes)</span>` : '';
                          return `<div><strong>${escapeHtml(terr)}:</strong> r?f ${escapeHtml(c.reference_unit || '-')} ? r?el ${escapeHtml(c.real_unit || '-')} ${conv}${warn}${eq}</div>`;
                        }).join('')}
                      </div>
                      <div style="margin-bottom:6px;"><strong>Lignes co?t r?el rapproch?es (?chantillon, 2 derni?res ann?es)</strong></div>
                      ${(r.matched_costs_sample || []).length ? `
                        <div class="table-responsive"><table class="table"><thead><tr>
                          <th>Score</th><th>Motif</th><th>Projet</th><th>Territoire</th><th>Item code</th><th>Description</th><th>Qt?</th><th>Unit?</th><th>Montant unit.</th><th>Date</th>
                        </tr></thead><tbody>
                          ${(r.matched_costs_sample || []).map(m => `
                            <tr>
                              <td>${scoreBadge(m.match_score)}</td>
                              <td>${escapeHtml(m.match_reason || '')}</td>
                              <td>${escapeHtml(m.project_number || '')} ${escapeHtml(m.project_name || '')}</td>
                              <td>${escapeHtml(m.project_territory || '-')}</td>
                              <td>${escapeHtml(m.item_code || '-')}</td>
                              <td title="${escapeHtml(m.transaction_description || '')}">${escapeHtml(m.transaction_description || '-')}</td>
                              <td>${escapeHtml(m.quantity != null ? fmtNum(m.quantity, 2) : '-')}</td>
                              <td>${escapeHtml(m.base_uom || '-')}</td>
                              <td>${fmtMoney(m.extended_cost)}</td>
                              <td>${escapeHtml((m.document_date || '').slice(0,10) || '-')}</td>
                            </tr>`).join('')}
                        </tbody></table></div>
                      ` : '<div class="text-muted">Aucune ligne coût réel rapprochée.</div>'}
                    </div>
                  </td>
                </tr>`;
            }).join('')}
          </tbody>
        </table>
      </div>
      ${renderUnitConversionsBlock()}`;
  }

  function renderUnitConversionsBlock() {
    const items = state.anaConvItems || [];
    const f = state.anaConvForm || {};
    return `
      <div class="card" style="margin-top:16px;">
        <div class="card-body">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:8px;">
            <div>
              <h3 style="margin:0 0 4px 0;">Mappings conversions d'unit?s (analyse article)</h3>
              <div class="text-muted" style="font-size:12px;">R?gle: la r?f?rence est convertie dans l'unit? du r?el pour garder le co?t r?el lisible. <code>r?f_convertie = prix_r?f ? facteur</code>, o? <strong>facteur = nb d'unit?s r?f. dans 1 unit? r?elle</strong> (ex: 1 seau = 25 kg ? facteur 25).</div>
            </div>
            <button class="btn btn-secondary btn-sm" id="stdconv-refresh" ${state.anaConvLoading ? 'disabled' : ''}>${state.anaConvLoading ? 'Chargement...' : 'Actualiser mappings'}</button>
          </div>
          ${state.anaConvError ? `<div class="alert alert-danger" style="margin-bottom:8px;">${escapeHtml(state.anaConvError)}</div>` : ''}
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;align-items:end;margin-bottom:10px;">
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Code HuB</span><input class="form-input" id="stdconv-code_hub" value="${escapeHtml(f.code_hub||'')}" placeholder="ex: 6519"></label>
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Code STD</span><input class="form-input" id="stdconv-code_std" value="${escapeHtml(f.code_std||'')}" placeholder="optionnel"></label>
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Libell?</span><input class="form-input" id="stdconv-label" value="${escapeHtml(f.label||'')}" placeholder="article"></label>
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Unit? r?el</span><input class="form-input" id="stdconv-real_unit" value="${escapeHtml(f.real_unit||'')}" placeholder="bx / ea"></label>
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Unit? r?f.</span><input class="form-input" id="stdconv-ref_unit" value="${escapeHtml(f.ref_unit||'')}" placeholder="Unit? / Bo?te"></label>
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Facteur (nb r?f. / 1 r?el)</span><input class="form-input" id="stdconv-factor" value="${escapeHtml(f.factor_real_to_ref||'')}" placeholder="ex: 25 (1 seau=25 kg)"></label>
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Note</span><input class="form-input" id="stdconv-note" value="${escapeHtml(f.note||'')}" placeholder="optionnel"></label>
            <div style="display:flex;gap:6px;align-items:end;">
              <button class="btn btn-primary btn-sm" id="stdconv-save">${f.id ? 'Enregistrer' : 'Ajouter'}</button>
              ${f.id ? `<button class="btn btn-secondary btn-sm" id="stdconv-cancel">Annuler</button>` : ''}
            </div>
          </div>
          <div class="table-wrapper" style="max-height:260px;overflow:auto;">
            <table class="users-table" style="font-size:12px;">
              <thead><tr><th>Code HuB</th><th>Code STD</th><th>Libell?</th><th>Unit? r?el</th><th>Unit? r?f.</th><th>Facteur</th><th>Source</th><th>Note</th><th>Actions</th></tr></thead>
              <tbody>
                ${items.length ? items.map(it => `
                  <tr style="${Number(f.id)===Number(it.id)?'background:#fff7ed;':''}">
                    <td>${escapeHtml(it.code_hub || '-')}</td>
                    <td>${escapeHtml(it.code_std || '-')}</td>
                    <td title="${escapeHtml(it.label || '')}">${escapeHtml(it.label || '-')}</td>
                    <td>${escapeHtml(it.real_unit || '-')}</td>
                    <td>${escapeHtml(it.ref_unit || '-')}</td>
                    <td>${escapeHtml(String(it.factor_real_to_ref ?? ''))}</td>
                    <td>${escapeHtml(it.source || '-')}</td>
                    <td title="${escapeHtml(it.note || '')}">${escapeHtml(it.note || '-')}</td>
                    <td style="white-space:nowrap;">
                      <button class="btn btn-secondary btn-sm" data-stdconv-edit="${it.id}">Modifier</button>
                      <button class="btn btn-secondary btn-sm" data-stdconv-del="${it.id}">Suppr.</button>
                    </td>
                  </tr>`).join('') : `<tr><td colspan="9" class="text-muted">${state.anaConvLoading ? 'Chargement...' : 'Aucun mapping.'}</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>
      </div>`;
  }

  // --- referentiels (existing, preserved) ---
  async function loadStandards() {
    try { const r = await chiffrageApi.listStandards(); state.stdItems = r.items || []; render(); }
    catch (e) { toast.show(e?.message || 'Erreur chargement standards', 'error'); }
  }
  async function loadProjects() {
    try { const r = await chiffrageApi.listProjects({ page:1, page_size:200 }); state.stdProjects = r.items || []; }
    catch (_) {}
  }
  async function loadVersions(projectId) {
    state.stdVersions = []; state.stdVersionId = '';
    if (!projectId) return;
    try {
      const b = await chiffrageApi.listBudgets(projectId);
      let v = [];
      for (const bud of (b.items || [])) {
        const vr = await chiffrageApi.listVersions(bud.id);
        (vr.items || []).forEach(x => v.push({ ...x, budget_name: bud.name }));
      }
      v.sort((a,b) => (b.version_number-a.version_number)||(b.id-a.id));
      state.stdVersions = v;
    } catch (e) { toast.show(e?.message || 'Erreur versions', 'error'); }
  }
  async function saveStandard() {
    try {
      const payload = { ...state.stdForm, lines: state.stdLines.map(l => ({...l, amount: Number(l.amount)})) };
      await chiffrageApi.createStandard(payload);
      toast.show('Standard créé.', 'success');
      state.stdLines = [];
      state.stdForm = { ...state.stdForm, name:'', notes:'', version_label:'' };
      await loadStandards();
    } catch (e) { toast.show(e?.message || 'Erreur création standard', 'error'); }
  }
  async function openStandard(id) {
    try { const r = await chiffrageApi.getStandard(id); state.stdSelected = r; render(); }
    catch (e) { toast.show(e?.message || 'Erreur détail standard', 'error'); }
  }
  async function runCompare() {
    if (!state.stdVersionId || !state.stdSelected) { toast.show('Sélectionnez une version et un standard.', 'error'); return; }
    try { const r = await chiffrageApi.compareVersionToStandard(state.stdVersionId, state.stdSelected.id, { level: 4 }); state.stdCompare = r; render(); }
    catch (e) { toast.show(e?.message || 'Erreur comparaison standard', 'error'); }
  }

  function bind() {
    // tabs
    container.querySelectorAll('[data-tab]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const tab = btn.getAttribute('data-tab');
        state.activeTab = tab;
        try { render(); } catch (e) { console.error('[Standards] render error', e); }
        try {
          if (tab === 'articles' && !state.items.length && !state.loading) await loadArticles();
          if (tab === 'catalogue' && !state.catItems.length && !state.catLoading) { await loadCatalogue(); await loadCatalogueFiltersOnce(); }
          if (tab === 'analyse') {
            if (!(state.catCategories || []).length || !(state.catTerritories || []).length) {
              loadCatalogueFiltersOnce(); // charge les listes filtres (cat?gories/territoires/fournisseurs) sans bloquer l'analyse
            }
            if (!state.anaConvItems.length && !state.anaConvLoading) loadUnitConversions();
            if (!state.anaItems.length) {
              await loadArticleAnalysis();
            }
          }
          if (tab === 'referentiels' && !state.stdItems.length) { await loadStandards(); await loadProjects(); render(); }
        } catch (e) {
          console.error('[Standards] tab load error', e);
          if (tab === 'analyse') { state.anaError = e?.message || String(e); state.anaLoading = false; try { render(); } catch(_) {} }
        }
      });
    });

    // article cost
    container.querySelector('#stdac-refresh')?.addEventListener('click', async () => { await loadArticles(); });
    container.querySelector('#stdac-open-import')?.addEventListener('click', openImportModal);
    container.querySelector('#stdac-close-import')?.addEventListener('click', closeImportModal);
    container.querySelector('#stdac-cancel-import')?.addEventListener('click', closeImportModal);
    container.querySelector('#stdac-file')?.addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (f) onImportFileChange(f);
    });
    container.querySelector('#stdac-apply-import')?.addEventListener('click', applyImport);

    const qInput = container.querySelector('#stdac-q');
    if (qInput) {
      let t = null;
      qInput.addEventListener('input', (e) => {
        clearTimeout(t);
        const v = e.target.value;
        t = setTimeout(() => { state.q = v; state.page = 1; loadArticles(); }, 300);
      });
    }
    container.querySelector('#stdac-category')?.addEventListener('change', (e) => { state.category = e.target.value; state.page = 1; loadArticles(); });

    container.querySelectorAll('[data-stdac-toggle]').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-stdac-toggle');
        state.expanded = { ...state.expanded, [id]: !state.expanded[id] };
        render();
      });
    });

    container.querySelector('#stdac-prev')?.addEventListener('click', async () => { if (state.page > 1) { state.page -= 1; await loadArticles(); } });
    container.querySelector('#stdac-next')?.addEventListener('click', async () => {
      const maxPage = Math.max(1, Math.ceil((state.total || 0) / state.page_size));
      if (state.page < maxPage) { state.page += 1; await loadArticles(); }
    });

    // catalogue
    container.querySelector('#stdcat-refresh')?.addEventListener('click', async () => { await loadCatalogue(); });
    container.querySelector('#stdcat-open-import')?.addEventListener('click', openCatImportModal);
    container.querySelector('#stdcat-close-import')?.addEventListener('click', closeCatImportModal);
    container.querySelector('#stdcat-cancel-import')?.addEventListener('click', closeCatImportModal);
    container.querySelector('#stdcat-file')?.addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (f) onCatImportFileChange(f);
    });
    container.querySelector('#stdcat-apply-import')?.addEventListener('click', applyCatImport);
    const cqInput = container.querySelector('#stdcat-q');
    if (cqInput) {
      let t = null;
      cqInput.addEventListener('input', (e) => {
        clearTimeout(t);
        const v = e.target.value;
        t = setTimeout(() => { state.catQ = v; state.catPage = 1; loadCatalogue(); }, 300);
      });
    }
    container.querySelector('#stdcat-category')?.addEventListener('change', (e) => { state.catCategory = e.target.value; state.catPage = 1; loadCatalogue(); });
    container.querySelector('#stdcat-territory')?.addEventListener('change', (e) => { state.catTerritory = e.target.value; state.catPage = 1; loadCatalogue(); });
    container.querySelector('#stdcat-supplier')?.addEventListener('change', (e) => { state.catSupplier = e.target.value; state.catPage = 1; loadCatalogue(); });
    container.querySelectorAll('[data-stdcat-toggle]').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-stdcat-toggle');
        state.catExpanded = { ...state.catExpanded, [id]: !state.catExpanded[id] };
        render();
      });
    });

    // analyse articles
    const aqInput = container.querySelector('#stdana-q');
    if (aqInput) {
      let t = null;
      aqInput.addEventListener('input', (e) => {
        clearTimeout(t);
        const v = e.target.value;
        t = setTimeout(() => { state.anaQ = v; state.anaOffset = 0; loadArticleAnalysis(); }, 300);
      });
    }
    container.querySelector('#stdana-category')?.addEventListener('change', (e) => { state.anaCategory = e.target.value; state.anaOffset = 0; loadArticleAnalysis(); });
    container.querySelector('#stdana-territory')?.addEventListener('change', (e) => { state.anaTerritory = e.target.value; state.anaOffset = 0; loadArticleAnalysis(); });
    container.querySelector('#stdana-supplier')?.addEventListener('change', (e) => { state.anaSupplier = e.target.value; state.anaOffset = 0; loadArticleAnalysis(); });
    container.querySelector('#stdana-reference')?.addEventListener('change', (e) => { state.anaReference = e.target.value; state.anaOffset = 0; loadArticleAnalysis(); });
    container.querySelector('#stdana-minscore')?.addEventListener('change', (e) => {
      const v = Math.max(0, Math.min(100, Number(e.target.value || 0)));
      state.anaMinScore = v;
      state.anaOffset = 0;
      loadArticleAnalysis();
    });
    container.querySelector('#stdana-unmatched')?.addEventListener('change', (e) => { state.anaIncludeUnmatched = !!e.target.checked; state.anaOffset = 0; loadArticleAnalysis(); });

    // unit conversions (C)
    container.querySelector('#stdconv-refresh')?.addEventListener('click', () => { loadUnitConversions(); });
    ['code_hub','code_std','label','real_unit','ref_unit','note'].forEach(k => {
      container.querySelector(`#stdconv-${k}`)?.addEventListener('input', (e) => { state.anaConvForm[k] = e.target.value; });
    });
    container.querySelector('#stdconv-factor')?.addEventListener('input', (e) => { state.anaConvForm.factor_real_to_ref = e.target.value; });
    container.querySelector('#stdconv-save')?.addEventListener('click', async () => {
      const f = state.anaConvForm || {};
      const factor = Number(String(f.factor_real_to_ref || '').replace(',', '.'));
      if (!factor || Number.isNaN(factor)) { toast.show('Facteur invalide (nombre attendu).', 'error'); return; }
      const payload = {
        code_hub: f.code_hub || null,
        code_std: f.code_std || null,
        label: f.label || null,
        real_unit: f.real_unit || null,
        ref_unit: f.ref_unit || null,
        factor_real_to_ref: factor,
        note: f.note || null,
        is_active: true,
        source: 'manual',
      };
      try {
        if (f.id) {
          await chiffrageApi.updateUnitConversion(f.id, payload);
          toast.show('Mapping unit? modifi?.', 'success');
        } else {
          await chiffrageApi.createUnitConversion(payload);
          toast.show('Mapping unit? ajout?.', 'success');
        }
        state.anaConvForm = { id:null, code_hub:'', code_std:'', label:'', real_unit:'', ref_unit:'', factor_real_to_ref:'', note:'' };
        await loadUnitConversions();
        await loadArticleAnalysis();
      } catch (e) { toast.show(e?.message || 'Erreur enregistrement mapping unit?', 'error'); }
    });
    container.querySelector('#stdconv-cancel')?.addEventListener('click', () => {
      state.anaConvForm = { id:null, code_hub:'', code_std:'', label:'', real_unit:'', ref_unit:'', factor_real_to_ref:'', note:'' };
      try { render(); } catch (_) {}
    });
    container.querySelectorAll('[data-stdconv-edit]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.getAttribute('data-stdconv-edit'));
      const it = (state.anaConvItems || []).find(x => Number(x.id) === id);
      if (!it) return;
      state.anaConvForm = {
        id: it.id,
        code_hub: it.code_hub || '',
        code_std: it.code_std || '',
        label: it.label || '',
        real_unit: it.real_unit || '',
        ref_unit: it.ref_unit || '',
        factor_real_to_ref: it.factor_real_to_ref != null ? String(it.factor_real_to_ref) : '',
        note: it.note || '',
      };
      try { render(); } catch (_) {}
      container.querySelector('#stdconv-code_hub')?.focus();
    }));
    container.querySelectorAll('[data-stdconv-del]').forEach(btn => btn.addEventListener('click', async () => {
      const id = Number(btn.getAttribute('data-stdconv-del'));
      if (!id) return;
      if (!confirm('Supprimer ce mapping unit? ?')) return;
      try {
        await chiffrageApi.deleteUnitConversion(id);
        toast.show('Mapping supprim?.', 'success');
        if (Number(state.anaConvForm?.id) === id) state.anaConvForm = { id:null, code_hub:'', code_std:'', label:'', real_unit:'', ref_unit:'', factor_real_to_ref:'', note:'' };
        await loadUnitConversions();
        await loadArticleAnalysis();
      } catch (e) { toast.show(e?.message || 'Erreur suppression mapping', 'error'); }
    }));
    container.querySelectorAll('[data-ana-toggle]').forEach(btn => {
      btn.addEventListener('click', () => {
        const id = btn.getAttribute('data-ana-toggle');
        const row = container.querySelector(`#${CSS.escape(id)}`);
        if (row) row.style.display = row.style.display === 'none' ? '' : 'none';
      });
    });
    container.querySelector('#stdcat-prev')?.addEventListener('click', async () => { if (state.catPage > 1) { state.catPage -= 1; await loadCatalogue(); } });
    container.querySelector('#stdcat-next')?.addEventListener('click', async () => {
      const maxPage = Math.max(1, Math.ceil((state.catTotal || 0) / state.catPageSize));
      if (state.catPage < maxPage) { state.catPage += 1; await loadCatalogue(); }
    });

    // referentiels
    container.querySelector('#std-refresh')?.addEventListener('click', loadStandards);
    container.querySelectorAll('[data-action="open-std"]').forEach(btn => btn.addEventListener('click', () => openStandard(Number(btn.dataset.id))));
    container.querySelector('#std-save')?.addEventListener('click', saveStandard);
    container.querySelector('#std-add-line')?.addEventListener('click', () => {
      const f = state.stdLineForm;
      if (!f.amount) { toast.show('Montant ligne requis', 'error'); return; }
      state.stdLines.push({ ...f });
      state.stdLineForm = { area_code:'',element_code:'',subelement_code:'',label:'',amount:'',unit_code:'' };
      render();
    });
    ['name','typology','unit_code','currency_code','version_label','notes'].forEach(k => {
      container.querySelector(`#std-${k}`)?.addEventListener('change', (e) => { state.stdForm[k] = e.target.value; });
    });
    ['area_code','element_code','subelement_code','label','amount','unit_code'].forEach(k => {
      container.querySelector(`#stdl-${k}`)?.addEventListener('input', (e) => { state.stdLineForm[k] = e.target.value; });
    });
    container.querySelector('#std-project')?.addEventListener('change', async (e) => { state.stdProjectId = e.target.value; await loadVersions(state.stdProjectId); render(); });
    container.querySelector('#std-version')?.addEventListener('change', (e) => { state.stdVersionId = e.target.value; });
    container.querySelector('#std-compare')?.addEventListener('click', runCompare);
  }

  function renderImportModal() {
    const p = state.importPreview;
    const previewHtml = p ? `
      <div style="margin-top:12px;">
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
          <span class="badge" style="background:var(--color-bg-tertiary,#eef2ff);color:var(--color-text-primary,#3730a3);">${p.total_rows || 0} ligne(s) lues</span>
          <span class="badge" style="background:#dcfce7;color:#166534;">${p.new_rows || 0} nouvelle(s)</span>
          <span class="badge" style="background:var(--color-bg-tertiary,#f3f4f6);color:var(--color-text-primary,#374151);">${p.existing_rows || 0} déjà existante(s)</span>
        </div>
        <div class="text-muted" style="font-size:12px;margin-bottom:8px;">Source : ${escapeHtml(p.source_file || '-')} ${p.sheet_name ? `(onglet ${escapeHtml(p.sheet_name)})` : ''}</div>
        ${(p.sample_rows || []).length ? `
          <div class="table-wrapper" style="max-height:220px;overflow:auto;">
            <table class="users-table" style="min-width:700px;">
              <thead><tr><th>Code</th><th>Désignation</th><th>Catégorie</th><th>Unité</th><th>PU FRA</th></tr></thead>
              <tbody>
                ${(p.sample_rows || []).map(r => `<tr>
                  <td>${escapeHtml(r.code || '-')}</td>
                  <td>${escapeHtml(r.designation || '-')}</td>
                  <td>${escapeHtml(r.category || '-')}</td>
                  <td>${escapeHtml(r.unit || '-')}</td>
                  <td>${escapeHtml(fmtNum(r.pu_fra))}</td>
                </tr>`).join('')}
              </tbody>
            </table>
          </div>
          <div class="text-muted" style="font-size:12px;margin-top:6px;">Aperçu des ${Math.min((p.sample_rows||[]).length, 20)} premières nouvelles lignes.</div>
        ` : '<div class="text-muted">Aucune nouvelle ligne à importer (tout existe déjà).</div>'}
      </div>` : '<div class="text-muted" style="margin-top:10px;">Sélectionnez le fichier Excel (onglet Articles) pour afficher l’aperçu.</div>';

    return `
      <div id="stdac-import-modal" style="display:${state.importModalOpen ? 'flex' : 'none'};position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:1000;align-items:center;justify-content:center;padding:16px;">
        <div class="card" style="max-width:980px;width:100%;max-height:85vh;overflow:auto;padding:16px;">
          <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:8px;">
            <div>
              <h3 style="margin:0;">Actualiser les Article Costs</h3>
              <div class="text-muted" style="font-size:12px;">Import de l’onglet <strong>Articles</strong> (sans doublons : seules les nouvelles lignes sont ajoutées).</div>
            </div>
            <button class="btn btn-secondary btn-sm" id="stdac-close-import">Fermer</button>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <input type="file" id="stdac-file" class="form-input" accept=".xlsx,.xlsm,.xls" style="max-width:420px;">
            <span class="text-muted" style="font-size:12px;">${state.importFile ? escapeHtml(state.importFile.name) : 'Aucun fichier sélectionné'}</span>
          </div>
          ${state.importing ? '<div class="text-muted" style="margin-top:10px;">Traitement en cours...</div>' : ''}
          ${previewHtml}
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:14px;">
            <button class="btn btn-secondary" id="stdac-cancel-import">Annuler</button>
            <button class="btn btn-primary" id="stdac-apply-import" ${state.importing || !state.importFile ? 'disabled' : ''}>Importer les nouvelles lignes</button>
          </div>
        </div>
      </div>`;
  }

  function renderArticlesTab() {
    const items = state.items || [];
    const maxPage = Math.max(1, Math.ceil((state.total || 0) / state.page_size));

    return `
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;align-items:center;font-size:12px;">
        <span class="text-muted">Comparaison des coûts articles (prix effectifs par territoire). Détail (PU local / date / var / remarque) au clic sur une ligne.</span>
        <span class="badge" style="background:var(--color-bg-tertiary,#eef2ff);color:var(--color-text-primary,#3730a3);">${state.total || 0} article(s)</span>
      </div>

      ${state.error ? `<div class="alert alert-danger">${escapeHtml(state.error)}</div>` : ''}
      ${state.loading ? '<div class="empty-state">Chargement des articles...</div>' : ''}
      ${(!state.loading && !items.length) ? '<div class="empty-state">Aucun article. Importez le fichier de référence (onglet Articles) via “Importer / Actualiser”.</div>' : ''}

      ${items.length ? `
      <div class="table-wrapper" style="max-height:calc(100vh - 360px);overflow:auto;">
        <table class="users-table" style="min-width:1700px;">
          <thead>
            <tr>
              <th style="min-width:90px;">Code</th>
              <th style="min-width:260px;">Désignation</th>
              <th style="min-width:140px;">Catégorie</th>
              <th style="min-width:70px;">Unit?</th>
              <th style="min-width:110px;background:var(--color-bg-secondary,#f8fafc);">PU FRA (réf.)</th>
              ${TERRITORIES.filter(t => t.key !== 'fra').map(t => `<th style="min-width:105px;">${t.label} <span class="text-muted" style="font-weight:400;">(${t.currency})</span></th>`).join('')}
            </tr>
          </thead>
          <tbody>
            ${items.map(it => renderArticleRow(it)).join('')}
          </tbody>
        </table>
      </div>

      <div class="pagination-bar" style="margin-top:12px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
        <div class="text-muted" style="font-size:12px;">Page ${state.page} / ${maxPage} ? ${state.total || 0} article(s)</div>
        <div style="display:flex;gap:8px;">
          <button class="btn btn-secondary btn-sm" id="stdac-prev" ${state.page <= 1 ? 'disabled' : ''}>Précédent</button>
          <button class="btn btn-secondary btn-sm" id="stdac-next" ${state.page >= maxPage ? 'disabled' : ''}>Suivant</button>
        </div>
      </div>` : ''}
    `;
  }

  function renderArticleRow(it) {
    const id = String(it.id);
    const expanded = !!state.expanded[id];
    const fraEff = it.eff_fra ?? it.pu_fra;
    const main = `
      <tr data-stdac-toggle="${escapeHtml(id)}" style="cursor:pointer;${expanded ? 'background:var(--color-bg-secondary,#f8fafc);' : ''}">
        <td><code>${escapeHtml(it.code || '-')}</code></td>
        <td>
          <div style="font-weight:600;color:var(--color-text-primary,#111827);">${escapeHtml(it.designation || '-')}</div>
          ${it.item_name_en ? `<div class="text-muted" style="font-size:11px;">${escapeHtml(it.item_name_en)}</div>` : ''}
        </td>
        <td>${escapeHtml(it.category || '-')}</td>
        <td>${escapeHtml(it.unit || '-')}</td>
        <td style="background:var(--color-bg-secondary,#f8fafc);font-weight:700;">${escapeHtml(fmtNum(fraEff))}</td>
        ${TERRITORIES.filter(t => t.key !== 'fra').map(t => {
          const eff = it[`eff_${t.key}`];
          const base = fraEff;
          const has = eff !== null && eff !== undefined;
          let color = 'var(--color-text-primary,inherit)';
          if (has && base !== null && base !== undefined && Number(base) !== 0) {
            const ratio = Number(eff) / Number(base);
            if (ratio > 1.05) color = 'var(--color-danger,#dc2626)';
            else if (ratio < 0.95) color = 'var(--color-success,#16a34a)';
          }
          return `<td style="color:${color};${has && Number(eff) !== Number(base || 0) ? 'font-weight:600;' : ''}">${has ? escapeHtml(fmtNum(eff)) : '<span class="text-muted">-</span>'}</td>`;
        }).join('')}
      </tr>`;

    if (!expanded) return main;

    const detailCells = TERRITORIES.filter(t => t.key !== 'fra').map(t => {
      const pu = it[`pu_${t.key}`];
      const dt = it[`pu_${t.key}_date`];
      const vr = it[`pu_${t.key}_var`];
      const eff = it[`eff_${t.key}`];
      return `
        <div style="min-width:150px;padding:8px;border:1px solid var(--color-border,#e5e7eb);border-radius:8px;background:var(--color-bg-primary,#fff);">
          <div style="font-weight:700;margin-bottom:4px;">${t.label} <span class="text-muted" style="font-weight:400;">(${t.currency})</span></div>
          <div style="font-size:12px;"><span class="text-muted">PU local :</span> ${pu == null ? '-' : escapeHtml(fmtNum(pu))}</div>
          <div style="font-size:12px;"><span class="text-muted">Effectif :</span> ${eff == null ? '-' : escapeHtml(fmtNum(eff))}</div>
          <div style="font-size:12px;"><span class="text-muted">Date :</span> ${escapeHtml(fmtDate(dt))}</div>
          <div style="font-size:12px;"><span class="text-muted">Var / FRA :</span> ${vr == null ? '-' : escapeHtml(fmtPct(vr))}</div>
        </div>`;
    }).join('');

    const detail = `
      <tr>
        <td colspan="${5 + (TERRITORIES.length - 1)}" style="background:var(--color-bg-secondary,#f8fafc);padding:12px;">
          <div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:10px;font-size:12px;">
            <div><span class="text-muted">Code :</span> <strong>${escapeHtml(it.code || '-')}</strong></div>
            <div><span class="text-muted">EN :</span> ${escapeHtml(it.item_name_en || '-')}</div>
            <div><span class="text-muted">Remarque :</span> ${escapeHtml(it.remark || '-')}</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            ${detailCells}
          </div>
        </td>
      </tr>`;
    return main + detail;
  }


  function renderCatImportModal() {
    const p = state.catImportPreview;
    const previewHtml = p ? `
      <div style="margin-top:12px;">
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">
          <span class="badge" style="background:var(--color-bg-tertiary,#eef2ff);color:var(--color-text-primary,#3730a3);">${p.total_rows || 0} ligne(s) lues</span>
          <span class="badge" style="background:#dcfce7;color:#166534;">${p.new_rows || 0} nouvelle(s)</span>
          <span class="badge" style="background:var(--color-bg-tertiary,#f3f4f6);color:var(--color-text-primary,#374151);">${p.existing_rows || 0} déjà existante(s)</span>
        </div>
        <div class="text-muted" style="font-size:12px;margin-bottom:8px;">Source : ${escapeHtml(p.source_file || '-')} ${p.sheet_name ? `(onglet ${escapeHtml(p.sheet_name)})` : ''}</div>
        ${(p.sample_rows || []).length ? `
          <div class="table-wrapper" style="max-height:220px;overflow:auto;">
            <table class="users-table" style="min-width:760px;">
              <thead><tr><th>Code STD</th><th>Code HuB</th><th>Désignation</th><th>Catégorie</th><th>Fournisseur</th><th>Prix base</th></tr></thead>
              <tbody>
                ${(p.sample_rows || []).map(r => `<tr>
                  <td>${escapeHtml(r.code_std || '-')}</td>
                  <td>${escapeHtml(r.code_hub || '-')}</td>
                  <td>${escapeHtml(r.title || '-')}</td>
                  <td>${escapeHtml(r.category || '-')}</td>
                  <td>${escapeHtml(r.supplier || '-')}</td>
                  <td>${escapeHtml(fmtNum(r.base_unit_price))}</td>
                </tr>`).join('')}
              </tbody>
            </table>
          </div>
          <div class="text-muted" style="font-size:12px;margin-top:6px;">Aperçu des ${Math.min((p.sample_rows||[]).length, 20)} premières nouvelles lignes.</div>
        ` : '<div class="text-muted">Aucune nouvelle ligne à importer (tout existe déjà).</div>'}
      </div>` : '<div class="text-muted" style="margin-top:10px;">Sélectionnez le fichier Excel du catalogue pour afficher l’aperçu.</div>';

    return `
      <div id="stdcat-import-modal" style="display:${state.catImportModalOpen ? 'flex' : 'none'};position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:1000;align-items:center;justify-content:center;padding:16px;">
        <div class="card" style="max-width:980px;width:100%;max-height:85vh;overflow:auto;padding:16px;">
          <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:8px;">
            <div>
              <h3 style="margin:0;">Actualiser le Catalogue article</h3>
              <div class="text-muted" style="font-size:12px;">Import du fichier <strong>Catalogue d'articles</strong> (sans doublons : seules les nouvelles lignes sont ajoutées).</div>
            </div>
            <button class="btn btn-secondary btn-sm" id="stdcat-close-import">Fermer</button>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <input type="file" id="stdcat-file" class="form-input" accept=".xlsx,.xlsm,.xls" style="max-width:420px;">
            <span class="text-muted" style="font-size:12px;">${state.catImportFile ? escapeHtml(state.catImportFile.name) : 'Aucun fichier sélectionné'}</span>
          </div>
          ${state.catImporting ? '<div class="text-muted" style="margin-top:10px;">Traitement en cours...</div>' : ''}
          ${previewHtml}
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:14px;">
            <button class="btn btn-secondary" id="stdcat-cancel-import">Annuler</button>
            <button class="btn btn-primary" id="stdcat-apply-import" ${state.catImporting || !state.catImportFile ? 'disabled' : ''}>Importer les nouvelles lignes</button>
          </div>
        </div>
      </div>`;
  }

  function renderCatalogueRow(it, territories) {
    const id = String(it.key || it.id || Math.random());
    const expanded = !!state.catExpanded[id];
    const terrs = territories || (state.catTerritories || []);
    const priceCells = terrs.map(t => {
      const row = (it.byTerritory || {})[t];
      if (!row) return `<td style="text-align:right;"><span class="text-muted">-</span></td>`;
      const val = row.base_unit_price;
      const last = row.last_purchase_price;
      const title = last != null ? `Dernier prix: ${fmtNum(last)}` : '';
      return `<td style="text-align:right;" title="${escapeHtml(title)}">${escapeHtml(fmtNum(val))}</td>`;
    }).join('');

    const main = `
      <tr data-stdcat-toggle="${escapeHtml(id)}" style="cursor:pointer;${expanded ? 'background:var(--color-bg-secondary,#f8fafc);' : ''}">
        <td><code>${escapeHtml(it.code_std || '-')}</code></td>
        <td>${escapeHtml(it.code_hub || '-')}</td>
        <td>${escapeHtml(it.category || '-')}</td>
        <td>
          <div style="font-weight:600;color:var(--color-text-primary,#111827);">${escapeHtml(it.title || '-')}</div>
          ${it.item_type ? `<div class="text-muted" style="font-size:11px;">${escapeHtml(it.item_type)}</div>` : ''}
        </td>
        <td>${escapeHtml(it.manufacturer || '-')}</td>
        <td>${escapeHtml(it.supplier || '-')}</td>
        <td>${escapeHtml(it.base_unit || '-')}</td>
        ${priceCells}
      </tr>`;
    if (!expanded) return main;

    const detailCols = 7 + terrs.length;
    const perTerr = terrs.map(t => {
      const row = (it.byTerritory || {})[t];
      if (!row) return `
        <div style="min-width:180px;padding:8px;border:1px solid var(--color-border,#e5e7eb);border-radius:8px;background:var(--color-bg-primary,#fff);">
          <div style="font-weight:700;margin-bottom:4px;">${escapeHtml(t)}</div>
          <div class="text-muted" style="font-size:12px;">Aucune donnée</div>
        </div>`;
      return `
        <div style="min-width:180px;padding:8px;border:1px solid var(--color-border,#e5e7eb);border-radius:8px;background:var(--color-bg-primary,#fff);">
          <div style="font-weight:700;margin-bottom:4px;">${escapeHtml(t)}</div>
          <div style="font-size:12px;"><span class="text-muted">Prix base :</span> ${escapeHtml(fmtNum(row.base_unit_price))}</div>
          <div style="font-size:12px;"><span class="text-muted">Dernier prix :</span> ${escapeHtml(fmtNum(row.last_purchase_price))}</div>
          <div style="font-size:12px;"><span class="text-muted">Unité achat :</span> ${escapeHtml(row.purchase_unit || '-')}</div>
          <div style="font-size:12px;"><span class="text-muted">Prix unité achat :</span> ${escapeHtml(fmtNum(row.purchase_unit_price))}</div>
          <div style="font-size:12px;"><span class="text-muted">Réf produit :</span> ${escapeHtml(row.product_ref || '-')}</div>
          <div style="font-size:12px;"><span class="text-muted">Réf fournisseur :</span> ${escapeHtml(row.supplier_ref || '-')}</div>
          <div style="font-size:12px;"><span class="text-muted">Date facture :</span> ${escapeHtml(fmtDate(row.last_invoice_date))}</div>
          <div style="font-size:12px;"><span class="text-muted">Mise à jour :</span> ${escapeHtml(fmtDate(row.updated_date))}</div>
        </div>`;
    }).join('');

    const rep = it._rep || {};
    const detail = `
      <tr>
        <td colspan="${detailCols}" style="background:var(--color-bg-secondary,#f8fafc);padding:12px;">
          <div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:10px;font-size:12px;">
            <div><span class="text-muted">Code STD :</span> <strong>${escapeHtml(it.code_std || '-')}</strong></div>
            <div><span class="text-muted">Code HuB :</span> ${escapeHtml(it.code_hub || '-')}</div>
            <div><span class="text-muted">Outil chiffrage :</span> ${escapeHtml(rep.quoting_tool || '-')}</div>
            <div><span class="text-muted">Image :</span> ${escapeHtml(rep.image_name || '-')}</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;">${perTerr}</div>
          <div style="font-size:12px;margin-bottom:4px;"><span class="text-muted">Description fournisseur :</span> ${escapeHtml(rep.supplier_description || '-')}</div>
          <div style="font-size:12px;margin-bottom:4px;"><span class="text-muted">Remarque :</span> ${escapeHtml(rep.remark || '-')}</div>
          <div style="font-size:12px;"><span class="text-muted">Path :</span> ${escapeHtml(rep.path || '-')}</div>
        </td>
      </tr>`;
    return main + detail;
  }

  function renderCatalogueTab() {
    const items = state.catItems || [];
    const territories = (state.catTerritories && state.catTerritories.length) ? state.catTerritories : ['France', 'Guadeloupe'];
    return `
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;align-items:center;font-size:12px;">
        <span class="text-muted">Base articles (catalogue), comparée par territoire. Détail complet au clic sur une ligne.</span>
        <span class="badge" style="background:var(--color-bg-tertiary,#eef2ff);color:var(--color-text-primary,#3730a3);">${state.catTotal || 0} article(s)</span>
        ${state.catRawTotal ? `<span class="text-muted">(${state.catRawTotal} lignes source)</span>` : ''}
      </div>

      ${state.catError ? `<div class="alert alert-danger">${escapeHtml(state.catError)}</div>` : ''}
      ${state.catLoading ? '<div class="empty-state">Chargement du catalogue...</div>' : ''}
      ${(!state.catLoading && !items.length) ? '<div class="empty-state">Aucun article catalogue. Importez le fichier “Catalogue d’articles” via “Importer / Actualiser”.</div>' : ''}

      ${items.length ? `
      <div class="table-wrapper" style="max-height:calc(100vh - 360px);overflow:auto;">
        <table class="users-table" style="min-width:1400px;">
          <thead>
            <tr>
              <th style="min-width:100px;">Code STD</th>
              <th style="min-width:90px;">Code HuB</th>
              <th style="min-width:120px;">Catégorie</th>
              <th style="min-width:260px;">Désignation</th>
              <th style="min-width:140px;">Fabricant</th>
              <th style="min-width:150px;">Fournisseur</th>
              <th style="min-width:60px;">Unité</th>
              ${territories.map(t => `<th style="min-width:120px;text-align:right;">${escapeHtml(t)} <span class="text-muted" style="font-weight:400;">(prix base)</span></th>`).join('')}
            </tr>
          </thead>
          <tbody>
            ${items.map(it => renderCatalogueRow(it, territories)).join('')}
          </tbody>
        </table>
      </div>` : ''}
    `;
  }

  function renderReferentielsTab() {
    const sel = state.stdSelected;
    const cmp = state.stdCompare;
    return `

      <div class="grid grid-2" style="gap:16px;align-items:start;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));">
        <div class="card"><div class="card-body">
          <h2 style="margin-top:0;">Standards</h2>
          <div class="table-wrapper" style="max-height:calc(100vh - 420px);overflow:auto;"><table class="users-table"><thead><tr><th>Nom</th><th>Typologie</th><th>Unit?</th><th>Devise</th><th>Actif</th><th></th></tr></thead>
          <tbody>${(state.stdItems||[]).map(st => `<tr><td>${escapeHtml(st.name)}</td><td>${escapeHtml(st.typology)}</td><td>${escapeHtml(st.unit_code)}</td><td>${escapeHtml(st.currency_code)}</td><td>${st.is_active?'Oui':'Non'}</td><td><button class="btn btn-sm btn-secondary" data-action="open-std" data-id="${st.id}">Ouvrir</button></td></tr>`).join('') || '<tr><td colspan="6" class="text-muted">Aucun standard.</td></tr>'}</tbody></table></div>
          <hr/>
          <h3>Créer un standard</h3>
          <div class="form-grid-2" style="gap:8px;display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));">
            <label class="form-group"><span>Nom</span><input class="form-input" id="std-name" value="${escapeHtml(state.stdForm.name)}"></label>
            <label class="form-group"><span>Typologie</span><select class="form-input" id="std-typology"><option value="SALLE_DE_CULTE" ${state.stdForm.typology==='SALLE_DE_CULTE'?'selected':''}>SALLE_DE_CULTE</option><option value="LOGEMENT" ${state.stdForm.typology==='LOGEMENT'?'selected':''}>LOGEMENT</option></select></label>
            <label class="form-group"><span>Unité</span><select class="form-input" id="std-unit_code">${['m2_batiment','m2_plancher','m2_habitable','logement','place','forfait','unite'].map(u=>`<option value="${u}" ${state.stdForm.unit_code===u?'selected':''}>${u}</option>`).join('')}</select></label>
            <label class="form-group"><span>Devise</span><input class="form-input" id="std-currency_code" value="${escapeHtml(state.stdForm.currency_code)}"></label>
            <label class="form-group"><span>Version</span><input class="form-input" id="std-version_label" value="${escapeHtml(state.stdForm.version_label||'')}"></label>
            <label class="form-group"><span>Notes</span><input class="form-input" id="std-notes" value="${escapeHtml(state.stdForm.notes||'')}"></label>
          </div>
          <h4>Lignes de standard</h4>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;">
            <input class="form-input" id="stdl-area_code" placeholder="Area" value="${escapeHtml(state.stdLineForm.area_code)}">
            <input class="form-input" id="stdl-element_code" placeholder="Element" value="${escapeHtml(state.stdLineForm.element_code)}">
            <input class="form-input" id="stdl-subelement_code" placeholder="Subelement" value="${escapeHtml(state.stdLineForm.subelement_code)}">
            <input class="form-input" id="stdl-label" placeholder="Libell?" value="${escapeHtml(state.stdLineForm.label)}">
            <input class="form-input" id="stdl-amount" placeholder="Montant / unité std" value="${escapeHtml(state.stdLineForm.amount)}">
            <input class="form-input" id="stdl-unit_code" placeholder="Unité (optionnel)" value="${escapeHtml(state.stdLineForm.unit_code)}">
          </div>
          <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;"><button class="btn btn-secondary" id="std-add-line">Ajouter ligne</button><button class="btn btn-primary" id="std-save">Créer standard</button></div>
          <div class="text-muted" style="margin-top:8px;">${state.stdLines.length} ligne(s) en attente.</div>
        </div></div>

        <div class="card"><div class="card-body">
          <h2 style="margin-top:0;">Détail / comparaison</h2>
          ${sel ? `<div><strong>${escapeHtml(sel.name)}</strong> ? ${escapeHtml(sel.typology)} ? ${escapeHtml(sel.unit_code)} ? ${escapeHtml(sel.currency_code)}</div>
          <div class="table-wrapper" style="margin-top:8px;max-height:320px;overflow:auto;"><table class="users-table"><thead><tr><th>Code</th><th>Libell?</th><th>Montant std</th><th>Unit?</th></tr></thead><tbody>${(sel.lines||[]).map(l=>`<tr><td>${escapeHtml([l.area_code,l.element_code,l.subelement_code].filter(Boolean).join(' / ')||'-')}</td><td>${escapeHtml(l.label||'')}</td><td>${escapeHtml(fmtNum(l.amount))}</td><td>${escapeHtml(l.unit_code||'')}</td></tr>`).join('') || '<tr><td colspan="4" class="text-muted">Aucune ligne.</td></tr>'}</tbody></table></div>
          <hr/>
          <h3>Comparer ? une version</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;align-items:end;">
            <label class="form-group"><span>Projet</span><select class="form-input" id="std-project"><option value="">Sélectionner...</option>${state.stdProjects.map(p=>`<option value="${p.id}" ${String(state.stdProjectId)===String(p.id)?'selected':''}>${escapeHtml(p.name)}</option>`).join('')}</select></label>
            <label class="form-group"><span>Version</span><select class="form-input" id="std-version"><option value="">Sélectionner...</option>${state.stdVersions.map(v=>`<option value="${v.id}" ${String(state.stdVersionId)===String(v.id)?'selected':''}>v${v.version_number} - ${escapeHtml(v.label||'')}</option>`).join('')}</select></label>
            <div><button class="btn btn-primary" id="std-compare">Comparer</button></div>
          </div>` : '<div class="empty-state">Sélectionnez un standard.</div>'}
          ${cmp ? `<div style="margin-top:12px;" class="alert ${cmp.is_comparable?'alert-info':'alert-warning'}">${cmp.is_comparable?'Comparaison calculée.':'Comparaison non comparable / partielle.'} ${escapeHtml(cmp.incomparability_reason||'')}</div>
          <div class="table-wrapper" style="max-height:calc(100vh - 420px);overflow:auto;"><table class="users-table"><thead><tr><th>Code</th><th>Libellé</th><th>Std (unité)</th><th>Attendu</th><th>Réel</th><th>Écart €</th><th>Écart %</th><th>Sévérité</th><th>Note</th></tr></thead>
          <tbody>${(cmp.rows||[]).map(r=>`<tr class="${r.severity==='critical'?'row-danger':(r.severity==='warning'?'row-warning':'')}"><td>${escapeHtml([r.area_code,r.element_code,r.subelement_code].filter(Boolean).join(' / ')||'-')}</td><td>${escapeHtml(r.label||'')}</td><td>${escapeHtml(fmtNum(r.standard_amount_unit))}</td><td>${escapeHtml(fmtNum(r.expected_amount))}</td><td>${escapeHtml(fmtNum(r.actual_amount))}</td><td>${escapeHtml(fmtNum(r.delta_amount))}</td><td>${r.delta_percent==null?'-':escapeHtml(Number(r.delta_percent).toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2})+' %')}</td><td>${escapeHtml(r.severity||'N/A')}</td><td>${escapeHtml(r.note||'')}</td></tr>`).join('') || '<tr><td colspan="9" class="text-muted">Aucune ligne.</td></tr>'}</tbody></table></div>` : ''}
        </div></div>
      </div>`;
  }

  function render() {
    if (!container) return;
    const categories = state.categories || [];
    const catCategories = state.catCategories || [];
    const catTerritories = state.catTerritories || [];
    const catSuppliers = state.catSuppliers || [];
    const countLabel = state.activeTab === 'articles'
      ? `${state.total || 0} article(s)`
      : (state.activeTab === 'catalogue' ? `${state.catTotal || 0} article(s)` : (state.activeTab === 'analyse' ? `${state.anaTotal || 0} ligne(s)` : `${(state.stdItems||[]).length} standard(s)`));
    container.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1>Standards</h1>
        </div>
        <div class="page-header-right">
          <span class="page-info">${countLabel}</span>
        </div>
      </div>

      <div class="admin-tabs" role="tablist" aria-label="Navigation standards">
        <button role="tab" class="admin-tab" data-tab="articles" aria-selected="${state.activeTab === 'articles'}">Article Cost</button>
        <button role="tab" class="admin-tab" data-tab="catalogue" aria-selected="${state.activeTab === 'catalogue'}">Catalogue article</button>
        <button role="tab" class="admin-tab" data-tab="analyse" aria-selected="${state.activeTab === 'analyse'}">Analyse articles</button>
        <button role="tab" class="admin-tab" data-tab="referentiels" aria-selected="${state.activeTab === 'referentiels'}">Référentiels</button>
      </div>

      ${state.activeTab === 'articles' ? `
      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <label class="sr-only" for="stdac-q">Rechercher</label>
        <input id="stdac-q" type="search" class="form-input" placeholder="Rechercher (code, désignation, catégorie...)" value="${escapeHtml(state.q || '')}" style="min-width:180px;flex:1 1 260px;">
        <select id="stdac-category" class="form-input" style="width:220px;min-width:180px;flex:0 0 220px;">
          <option value="">Toutes les catégories</option>
          ${categories.map(c => `<option value="${escapeHtml(c)}" ${state.category === c ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
        </select>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;flex:0 0 auto;">
          <button class="btn btn-secondary" id="stdac-refresh" ${state.loading ? 'disabled' : ''}>${state.loading ? 'Chargement...' : 'Actualiser'}</button>
          <button class="btn btn-primary" id="stdac-open-import">Importer / Actualiser</button>
        </div>
      </div>
      ` : state.activeTab === 'catalogue' ? `
      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <label class="sr-only" for="stdcat-q">Rechercher</label>
        <input id="stdcat-q" type="search" class="form-input" placeholder="Rechercher (code, désignation, fournisseur...)" value="${escapeHtml(state.catQ || '')}" style="width:220px;min-width:160px;flex:0 1 220px;">
        <select id="stdcat-category" class="form-input" style="width:170px;min-width:140px;flex:0 0 170px;">
          <option value="">Toutes les catégories</option>
          ${catCategories.map(c => `<option value="${escapeHtml(c)}" ${state.catCategory === c ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
        </select>
        <select id="stdcat-territory" class="form-input" style="width:150px;min-width:120px;flex:0 0 150px;">
          <option value="">Tous les territoires</option>
          ${catTerritories.map(c => `<option value="${escapeHtml(c)}" ${state.catTerritory === c ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
        </select>
        <select id="stdcat-supplier" class="form-input" style="width:180px;min-width:140px;flex:0 0 180px;">
          <option value="">Tous les fournisseurs</option>
          ${catSuppliers.map(c => `<option value="${escapeHtml(c)}" ${state.catSupplier === c ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
        </select>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;flex:0 0 auto;">
          <button class="btn btn-secondary" id="stdcat-refresh" ${state.catLoading ? 'disabled' : ''}>${state.catLoading ? 'Chargement...' : 'Actualiser'}</button>
          <button class="btn btn-primary" id="stdcat-open-import">Importer / Actualiser</button>
        </div>
      </div>
      ` : state.activeTab === 'analyse' ? `
      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <input id="stdana-q" type="search" class="form-input" placeholder="Rechercher (code, désignation...)" value="${escapeHtml(state.anaQ || '')}" style="width:220px;min-width:160px;flex:0 1 220px;">
        <select id="stdana-category" class="form-input" style="width:170px;min-width:140px;flex:0 0 170px;">
          <option value="">Toutes les catégories</option>
          ${(state.catCategories||[]).map(c => `<option value="${escapeHtml(c)}" ${state.anaCategory === c ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
        </select>
        <select id="stdana-territory" class="form-input" style="width:150px;min-width:120px;flex:0 0 150px;">
          <option value="">Tous les territoires</option>
          ${(state.catTerritories||state.anaTerritories||[]).map(c => `<option value="${escapeHtml(c)}" ${state.anaTerritory === c ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
        </select>
        <select id="stdana-supplier" class="form-input" style="width:170px;min-width:130px;flex:0 0 170px;">
          <option value="">Tous les fournisseurs</option>
          ${(state.catSuppliers||[]).map(c => `<option value="${escapeHtml(c)}" ${state.anaSupplier === c ? 'selected' : ''}>${escapeHtml(c)}</option>`).join('')}
        </select>
        <label style="font-size:12px;white-space:nowrap;">Fiabilit? min.
          <input id="stdana-minscore" type="number" min="0" max="100" class="form-input" value="${Number(state.anaMinScore ?? 50)}" style="width:78px;margin-left:4px;">
        </label>
        <select id="stdana-reference" class="form-input" style="width:150px;min-width:130px;flex:0 0 150px;">
              <option value="article_cost" ${state.anaReference === 'article_cost' ? 'selected' : ''}>Réf: Article Cost</option>
              <option value="catalogue" ${state.anaReference === 'catalogue' ? 'selected' : ''}>Réf: Catalogue</option>
            </select>
        <label style="font-size:12px;white-space:nowrap;display:flex;align-items:center;gap:4px;">
          <input id="stdana-unmatched" type="checkbox" ${state.anaIncludeUnmatched ? 'checked' : ''}> Inclure sans match
        </label>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;flex:0 0 auto;">
          <span class="text-muted" style="font-size:12px;">${state.anaLoading ? 'Chargement...' : ''}</span>
        </div>
      </div>
      ` : `
      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <div class="text-muted" style="font-size:12px;">Référentiels de standards (comparaison version / standard).</div>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;flex:0 0 auto;">
          <button class="btn btn-secondary" id="std-refresh">Actualiser</button>
        </div>
      </div>
      `}

      ${state.activeTab === 'articles' ? renderArticlesTab() : (state.activeTab === 'catalogue' ? renderCatalogueTab() : (state.activeTab === 'analyse' ? renderAnalyseTab() : renderReferentielsTab()))}

      ${renderImportModal()}
      ${renderCatImportModal()}
    `;
    bind();
  }

  return {
    async render() {
      container = document.createElement('div');
      container.className = 'page chiffrage-standards-page';
      render();
      await loadArticles();
      await loadAllCategoriesOnce();
      return container;
    },
    unmount() { container = null; },
  };
}
