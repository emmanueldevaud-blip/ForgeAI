import { chiffrageApi } from '../services/chiffrageApi.js';
import { toast } from '../components/Toast.js';
import { EDE_GROUPING, normalizeDimCode } from '../utils/chiffrageGrouping.js';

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
  return n.toLocaleString('fr-FR', { maximumFractionDigits: 4 });
}

const _RATIO_CODE_INDEX = (() => {
  const m = new Map();
  for (const serie of EDE_GROUPING) {
    for (const sub of (serie.children || [])) {
      for (const item of (sub.children || [])) {
        m.set(normalizeDimCode(item.code), { ...item, subCode: sub.code, subLabel: sub.label, serieCode: serie.code, serieLabel: serie.label });
      }
    }
  }
  return m;
})();

function ratioHierarchy(code, groupCode) {
  const c = normalizeDimCode(code);
  const mapLetterCode = (letter, digits) => {
    const l = String(letter || '').toUpperCase();
    const d = String(digits || '');
    // S-codes ratios (S1110, S2020, S3000...) => 10S1 / 15S2 / 19S3
    if (l === 'S') {
      const serieNum = d.startsWith('1') ? '10' : d.startsWith('2') ? '15' : d.startsWith('3') ? '19' : '';
      if (serieNum) {
        const subNum = d.charAt(0); // 1/2/3
        const ede = `${serieNum}S${d}`; // ex 10S1110
        const hit = _RATIO_CODE_INDEX.get(ede);
        if (hit) return hit;
        const subCode = `${serieNum}S${subNum}`;
        const subLabel = subCode === '10S1' ? 'Études, surveillance de chantier et installations temporaires' : subCode === '15S2' ? 'Frais de personnel' : subCode === '19S3' ? 'Charges annexes' : '';
        const serieLabel = serieNum === '10' ? 'Frais de mise en œuvre' : serieNum === '15' ? 'Frais de personnel' : 'Charges annexes';
        return { code: c, label: '', subCode, subLabel, subShort: `S${subNum}`, serieCode: serieNum, serieLabel };
      }
    }
    // 20G vs 60G disambiguation
    if (l === 'G') {
      const as20 = `20G${d}`;
      const h20 = _RATIO_CODE_INDEX.get(as20);
      if (h20) return h20;
      const as60 = `60G${d}`;
      const h60 = _RATIO_CODE_INDEX.get(as60);
      if (h60) return h60;
      // heuristic: 0xxx/1xxx/2xxx/3xxx/4xxx/5xxx common in 20G list
      if (/^(0\d{3}|10\d{2}|20\d{2}|30\d{2}|40\d{2}|50\d{2})$/.test(d)) {
        return { code: c, label: '', subCode: '20G', subLabel: 'Aménagements extérieurs', subShort: 'G', serieCode: '20', serieLabel: 'Aménagement du site' };
      }
      return { code: c, label: '', subCode: '60G', subLabel: 'Aménagements extérieurs', subShort: 'G', serieCode: '60', serieLabel: 'Salle du Royaume' };
    }
    const ede = `60${l}${d}`;
    const hit = _RATIO_CODE_INDEX.get(ede);
    if (hit) return hit;
    return { code: c, label: '', subCode: `60${l}`, subLabel: '', subShort: l, serieCode: '60', serieLabel: 'Salle du Royaume' };
  };

  // ratio codes like A1010-001
  const m = c.match(/^([A-Z])(\d{4})/);
  if (m) return mapLetterCode(m[1], m[2]);

  // explicit EDE-like code 10S1110
  const m2 = c.match(/^(\d{2})([A-Z])(\d{4})/);
  if (m2) {
    const ede = `${m2[1]}${m2[2]}${m2[3]}`;
    const hit = _RATIO_CODE_INDEX.get(ede);
    if (hit) return hit;
  }

  // fallback by groupCode
  const gc = normalizeDimCode(groupCode);
  const mg = gc.match(/^([A-Z])(\d{4})/);
  if (mg) return mapLetterCode(mg[1], mg[2]);
  const mg2 = gc.match(/^(\d{2})([A-Z])(\d{4})/);
  if (mg2) {
    const ede = `${mg2[1]}${mg2[2]}${mg2[3]}`;
    const hit = _RATIO_CODE_INDEX.get(ede);
    if (hit) return hit;
  }
  return null;
}

export function createChiffrageRatiosPage({ embedded = false } = {}) {
  let container = null;
  let state = {
    loading: false,
    error: null,
    q: '',
    items: [],
    total: 0,
    expanded: {},
    importOpen: false,
    importFile: null,
    importPreview: null,
    importing: false,
  };

  function setState(patch) { state = { ...state, ...patch }; render(); }

  async function load() {
    setState({ loading: true, error: null });
    try {
      const res = await chiffrageApi.listRatios({ q: state.q || undefined, limit: 1000, offset: 0 });
      setState({ loading: false, items: res.items || [], total: res.total || 0 });
    } catch (e) {
      setState({ loading: false, error: e?.message || 'Erreur chargement ratios' });
    }
  }

  function grouped() {
    const seriesMap = new Map();
    for (const r of state.items) {
      const h = ratioHierarchy(r.code, r.group_code);
      const serieCode = h?.serieCode || '(sans-serie)';
      const serieLabel = h?.serieLabel || 'Sans série';
      let subCode = h?.subCode || '(sans-sous-groupe)';
      let subLabel = h?.subLabel || '';
      let subShort = h?.subShort || (subCode ? subCode.replace(/^\d{2}/,'') : '');
      // 10/15/19 : garder le sous-niveau S1/S2/S3 (structure canonique)
      // Regrouper par code ratio (G2020-xxx => G2020) plutôt que par group_code importé
      // car certains imports mettent plusieurs sous-codes sous le même group_code.
      const codeNorm = normalizeDimCode(r.code || '');
      const mCode = codeNorm.match(/^([A-Z]\d{4})/);
      const derivedGroupCode = mCode ? `${mCode[1]}-000` : (r.group_code || '__nogroup__');
      const gk = derivedGroupCode || '__nogroup__';
      // libellé canonique du groupe dérivé
      const gh = mCode ? ratioHierarchy(`${mCode[1]}-000`, `${mCode[1]}-000`) : null;
      const groupLabel = (gh && gh.label) ? gh.label : (r.group_label || 'Sans groupe');

      if (!seriesMap.has(serieCode)) seriesMap.set(serieCode, { serie_code: serieCode, serie_label: serieLabel, subs: new Map() });
      const serie = seriesMap.get(serieCode);
      if (!serie.subs.has(subCode)) serie.subs.set(subCode, { sub_code: subCode, sub_label: subLabel, sub_short: subShort, groups: new Map() });
      const sub = serie.subs.get(subCode);
      if (!sub.groups.has(gk)) sub.groups.set(gk, { group_code: derivedGroupCode || '', group_label: groupLabel, items: [] });
      sub.groups.get(gk).items.push(r);
    }
    // S'assurer que les séries canoniques 10/15/19/20/60 apparaissent au 1er niveau (sauf en recherche)
    const isFiltering = !!String(state.q || '').trim();
    if (!isFiltering) {
      for (const sc of (EDE_GROUPING || [])) {
        if (!seriesMap.has(sc.code)) {
          seriesMap.set(sc.code, { serie_code: sc.code, serie_label: sc.label || '', subs: new Map() });
        }
        const serie = seriesMap.get(sc.code);
        // Pré-remplir les sous-groupes canoniques pour 10/15/19 (S1/S2/S3) + leurs codes
        if (!['10','15','19'].includes(String(sc.code))) continue;
        for (const sub of (sc.children || [])) {
          if (!serie.subs.has(sub.code)) {
            serie.subs.set(sub.code, { sub_code: sub.code, sub_label: sub.label || '', sub_short: sub.short || sub.code.replace(/^\d{2}/,''), groups: new Map() });
          }
          const subNode = serie.subs.get(sub.code);
          for (const item of (sub.children || [])) {
            // Clé au format ratio (S1110-000) pour éviter doublon avec les données importées
            const m = String(item.code || '').match(/^\d{2}S(\d)(\d{3})$/);
            const ratioGroupCode = m ? `S${m[1]}${m[2]}-000` : item.code;
            if (!subNode.groups.has(ratioGroupCode) && !subNode.groups.has(item.code)) {
              subNode.groups.set(ratioGroupCode, { group_code: ratioGroupCode, group_label: item.label || '', items: [] });
            }
          }
        }
      }
    }

    let series = Array.from(seriesMap.values()).sort((a,b)=>String(a.serie_code).localeCompare(String(b.serie_code),'fr',{numeric:true,sensitivity:'base'}));
    for (const sr of series) {
      sr.subs = Array.from(sr.subs.values()).sort((a,b)=>String(a.sub_code).localeCompare(String(b.sub_code),'fr',{numeric:true,sensitivity:'base'}));
      for (const sub of sr.subs) {
        sub.groups = Array.from(sub.groups.values()).sort((a,b)=>String(a.group_code).localeCompare(String(b.group_code),'fr',{numeric:true,sensitivity:'base'}));
        if (isFiltering) sub.groups = sub.groups.filter(g => (g.items || []).length > 0);
      }
      if (isFiltering) sr.subs = sr.subs.filter(sub => sub.groups.length > 0);
      sr.ratioCount = sr.subs.reduce((acc,sub)=>acc + sub.groups.reduce((a,g)=>a+g.items.length,0),0);
    }
    if (isFiltering) series = series.filter(sr => sr.ratioCount > 0);
    return series;
  }

  function toggle(key) { state._focusKey = key; setState({ expanded: { ...state.expanded, [key]: !state.expanded[key] } }); }

  function allExpandableKeys() {
    const keys = [];
    const series = grouped();
    for (const serie of series) {
      keys.push(`s:${serie.serie_code}`);
      for (const sub of (serie.subs || [])) {
        if (sub.sub_code !== '__serie_direct__') keys.push(`sub:${serie.serie_code}:${sub.sub_code}`);
        for (const g of (sub.groups || [])) {
          keys.push(`g:${g.group_code || 'none'}`);
          for (const r of (g.items || [])) keys.push(`r:${r.id}`);
        }
      }
    }
    return keys;
  }

  function toggleAllExpanded() {
    const keys = allExpandableKeys();
    const allOpen = keys.length > 0 && keys.every(k => !!state.expanded[k]);
    if (allOpen) {
      setState({ expanded: {} });
    } else {
      const next = { ...state.expanded };
      keys.forEach(k => { next[k] = true; });
      setState({ expanded: next });
    }
  }

  async function onFile(file) {
    if (!file) return;
    state.importFile = file; state.importOpen = true; state.importPreview = null;
    setState({ importing: true });
    try {
      const preview = await chiffrageApi.previewImportRatios(file);
      setState({ importing: false, importPreview: preview, importOpen: true });
    } catch (e) {
      setState({ importing: false, importOpen: true });
      toast.show(e?.message || 'Erreur aperçu import ratios', 'error');
    }
  }

  async function applyImport() {
    if (!state.importFile) { toast.show('Sélectionnez un fichier.', 'error'); return; }
    setState({ importing: true });
    try {
      const res = await chiffrageApi.applyImportRatios(state.importFile);
      toast.show(`Import ratios termine : ${res.ratios_created || 0} ratio(s), ${res.lines_created || 0} ligne(s).`, 'success');
      state.importOpen = false; state.importFile = null; state.importPreview = null;
      setState({ importing: false });
      await load();
    } catch (e) {
      setState({ importing: false });
      toast.show(e?.message || 'Erreur import ratios', 'error');
    }
  }

  function renderImportModal() {
    if (!state.importOpen) return '';
    const p = state.importPreview;
    return `
      <div class="modal-overlay" id="ratio-import-overlay" style="position:fixed;inset:0;background:rgba(0,0,0,.35);display:flex;align-items:center;justify-content:center;z-index:1000;">
        <div class="card" style="width:min(960px,94vw);max-height:90vh;overflow:auto;padding:16px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:12px;">
            <h3 style="margin:0;">Importer Ratios (onglet Ratios)</h3>
            <button class="btn btn-secondary btn-sm" id="ratio-import-close">Fermer</button>
          </div>
          <div style="display:flex;gap:8px;align-items:end;flex-wrap:wrap;margin-bottom:12px;">
            <label class="form-group" style="margin:0;"><span style="font-size:12px;">Fichier Excel</span><input type="file" id="ratio-import-file" class="form-input" accept=".xlsx,.xlsm,.xls"></label>
            <button class="btn btn-primary" id="ratio-import-apply" ${state.importing ? 'disabled' : ''}>${state.importing ? 'Traitement...' : 'Confirmer import'}</button>
          </div>
          ${p ? `
            <div class="text-muted" style="margin-bottom:10px;font-size:12px;">
              Fichier: <strong>${escapeHtml(p.source_file || '-')}</strong>  - Onglet: <strong>${escapeHtml(p.sheet_name || '-')}</strong>  - Lignes lues: <strong>${p.total_rows_read || 0}</strong>  - Ratios: <strong>${p.ratios_detected || 0}</strong>  - Lignes articles: <strong>${p.lines_detected || 0}</strong>  - Groupes: <strong>${p.groups_detected || 0}</strong>
            </div>
            <div class="table-wrapper" style="max-height:50vh;overflow:auto;"><table class="users-table"><thead><tr><th>Code</th><th>Ratio</th><th>Unite</th><th>Nb articles</th><th>PU total</th></tr></thead><tbody>
              ${(p.sample || []).map(r => `<tr><td><code>${escapeHtml(r.code || '')}</code></td><td>${escapeHtml(r.title || '')}</td><td>${escapeHtml(r.unit_code || '-')}</td><td style="text-align:center;">${r.lines_count || 0}</td><td style="text-align:right;">${fmtNum(r.total_pu)}</td></tr>`).join('') || '<tr><td colspan="5" class="text-muted">Aucun ratio détecté.</td></tr>'}
            </tbody></table></div>
          ` : `<div class="text-muted">Sélectionnez un fichier pour afficher l'aperçu.</div>`}
        </div>
      </div>`;
  }

  function renderRatioLines(r) {
    const lines = r.lines || [];
    if (!lines.length) return '<div class="text-muted" style="padding:8px 0;">Aucune ligne article.</div>';
    return `
      <div class="table-wrapper" style="max-height:45vh;overflow:auto;margin-top:8px;"><table class="users-table" style="font-size:12px;">
        <thead><tr><th>#</th><th>Article</th><th>Qte unitaire</th><th>Unite</th><th>PU article</th><th>PU ligne</th><th>Remarque</th><th>Lien catalogue</th></tr></thead>
        <tbody>
          ${lines.map((ln, i) => {
            const linked = ln.matched_catalogue_code_std || ln.matched_catalogue_code_hub || ln.matched_catalogue_label;
            const linkLabel = linked ? `${escapeHtml(ln.matched_catalogue_code_std || ln.matched_catalogue_code_hub || '')}${ln.matched_catalogue_label ? ` - ${escapeHtml(ln.matched_catalogue_label)}` : ''}` : '<span class="text-muted">Non li?</span>';
            return `<tr>
              <td>${i + 1}</td>
              <td>${escapeHtml(ln.article_name || '-')}</td>
              <td style="text-align:right;">${fmtNum(ln.quantity)}</td>
              <td>${escapeHtml(ln.unit_code || '-')}</td>
              <td style="text-align:right;">${fmtNum(ln.unit_price)}</td>
              <td style="text-align:right;">${fmtNum(ln.line_total)}</td>
              <td title="${escapeHtml(ln.remark || '')}">${escapeHtml(ln.remark || '-')}</td>
              <td>${linkLabel}${ln.match_score ? ` <span class="text-muted">(${ln.match_score}%)</span>` : ''}</td>
            </tr>`;
          }).join('')}
        </tbody>
      </table></div>`;
  }

  function render() {
    if (!container) return;
    const prevScrollEl = container.querySelector('.table-wrapper');
    const prevScrollTop = prevScrollEl?.scrollTop || 0;
    const prevScrollLeft = prevScrollEl?.scrollLeft || 0;
    const focusKey = state._focusKey || null;
    state._focusKey = null;
    const series = grouped();
    const isFiltering = !!String(state.q || '').trim();
    const totalLines = state.items.reduce((sum, r) => sum + (r.lines_count || 0), 0);
    const totalLinked = state.items.reduce((sum, r) => sum + (r.linked_count || 0), 0);
    const totalPages = Math.max(1, Math.ceil((state.total || 0) / (state.pageSize || 200)));

    const renderRatioRow = (r) => {
      const rKey = `r:${r.id}`;
      const rOpen = isFiltering || !!state.expanded[rKey];
      return `
        <div style="border-top:1px solid var(--color-border,#eef2f7);padding:8px 0;">
          <div data-toggle="${escapeHtml(rKey)}" tabindex="0" style="cursor:pointer;display:grid;grid-template-columns:minmax(120px,150px) minmax(260px,2fr) 90px 100px 120px 170px minmax(120px,1fr);gap:8px;align-items:center;">
            <div><span aria-hidden="true">${rOpen ? '&#9662;' : '&#9656;'}</span> <code>${escapeHtml(r.code || '')}</code></div>
            <div>
              <div>${escapeHtml(r.title || '-')}</div>
              ${r.rate_label ? `<div class="text-muted" style="font-size:11px;">${escapeHtml(r.rate_label)}</div>` : ''}
            </div>
            <div>${escapeHtml(r.unit_code || '-')}</div>
            <div>${r.hours_per_unit != null ? fmtNum(r.hours_per_unit) : '-'}</div>
            <div style="text-align:right;"><strong>${(() => { const v = (r.total_pu != null && Number(r.total_pu) !== 0) ? r.total_pu : (r.lines||[]).reduce((sum,ln)=>sum+(Number(ln.line_total)||0), 0) || r.total_pu; return fmtNum(v); })()}</strong></div>
            <div style="text-align:center;">${r.lines_count || 0} <span class="text-muted" style="font-size:11px;">(${r.linked_count || 0} lies / ${Math.max((r.lines_count||0)-(r.linked_count||0),0)} non lies)</span></div>
            <div class="text-muted" style="font-size:11px;text-align:right;">${r.remark ? escapeHtml(r.remark).slice(0,40) : ''}</div>
          </div>
          ${rOpen ? `
            <div style="padding:8px 0 4px 18px;">
              <div class="text-muted" style="font-size:12px;">${r.hours_per_unit != null ? `Heures/unité : ${fmtNum(r.hours_per_unit)} ? ` : ''}${r.unit_code ? `Unite : ${escapeHtml(r.unit_code)} ? ` : ''}Coût total : ${fmtNum((r.total_pu != null && Number(r.total_pu) !== 0) ? r.total_pu : (r.lines||[]).reduce((sum,ln)=>sum+(Number(ln.line_total)||0), 0) || r.total_pu)}${r.remark ? ` ? Remarque : ${escapeHtml(r.remark)}` : ''}</div>
              ${renderRatioLines(r)}
            </div>` : ''}
        </div>`;
    };

    const renderGroups = (groups, padLeft = 10) => groups.map(g => {
      const gKey = `g:${g.group_code || 'none'}`;
      const gOpen = isFiltering || !!state.expanded[gKey];
      return `
        <div style="border-top:1px solid var(--color-border,#eef2f7);padding:6px 0;">
          <div data-toggle="${escapeHtml(gKey)}" tabindex="0" style="padding:6px 4px;cursor:pointer;display:flex;justify-content:space-between;gap:8px;align-items:center;font-weight:600;">
            <div><span aria-hidden="true">${gOpen ? '&#9662;' : '&#9656;'}</span> ${(() => {
              const gc = String(g.group_code || '-');
              const m = gc.match(/^([A-Z])(\d{4})/);
              let displayCode = m ? ((m[1].toUpperCase() === 'S') ? m[2].slice(-3) : m[2]) : gc.replace(/-000$/, '');
              if (!m) {
                const m2 = gc.match(/^\d{2}[A-Z]\d(\d{3})$/);
                const m3 = gc.match(/^\d{2}[A-Z](\d{4})$/);
                if (m2) displayCode = m2[1]; else if (m3) displayCode = m3[1];
              }
              const h = ratioHierarchy(gc, gc);
              let label = (h && h.label) ? h.label : (g.group_label || '');
              label = String(label).replace(/^[A-Z]?\d{4}\s*-\s*/,'').replace(/^G?\d{3,4}\s*-\s*/,'').trim();
              if (!label) label = g.group_label || '';
              return `${escapeHtml(displayCode)} - ${escapeHtml(label)}`;
            })()}</div>
            <div class="text-muted" style="font-weight:500;">${g.items.length} ratio(s)</div>
          </div>
          ${gOpen ? `<div style="padding:4px 0 4px ${padLeft}px;">${g.items.map(renderRatioRow).join('')}</div>` : ''}
        </div>`;
    }).join('');

    container.innerHTML = `
      ${embedded ? '' : `<div class="page-header">
        <div class="page-header-left">
          <h1>Ratios</h1>
        </div>
        <div class="page-header-right">
          <span class="page-info">${state.total} ratio(s)</span>
        </div>
      </div>`}

      <div class="users-toolbar" style="display:flex;flex-wrap:nowrap;gap:8px;align-items:center;overflow-x:auto;margin-bottom:16px;">
        <label class="sr-only" for="ratio-q">Rechercher</label>
        <input id="ratio-q" type="search" class="form-input" placeholder="Rechercher (code, titre, groupe)..." value="${escapeHtml(state.q)}" style="width:320px;min-width:220px;flex:0 1 320px;">
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:nowrap;align-items:center;flex:0 0 auto;">
          <button class="btn btn-secondary" id="ratio-toggle-all">${(() => { const keys = allExpandableKeys(); const allOpen = keys.length > 0 && keys.every(k => !!state.expanded[k]); return allOpen ? 'Tout replier' : 'Tout d?plier'; })()}</button>
          <button class="btn btn-primary" id="ratio-import-open">Actualiser</button>
        </div>
      </div>

      ${state.loading ? '<div class="card"><div class="empty-state">Chargement...</div></div>' : ''}
      ${state.error ? `<div class="card"><div class="text-danger" style="padding:8px;">${escapeHtml(state.error)}</div></div>` : ''}
      ${(!state.loading && !state.error && state.items.length) ? `
        <div class="card" style="padding:0;overflow:hidden;width:100%;">
          <div class="table-wrapper" style="max-height:calc(100vh - 280px);overflow:auto;width:100%;">
            <div style="display:grid;grid-template-columns:minmax(120px,150px) minmax(260px,2fr) 90px 100px 120px 170px minmax(120px,1fr);gap:8px;padding:10px 12px;border-bottom:1px solid var(--color-border,#e5e7eb);font-size:11px;color:var(--color-text-muted,#64748b);font-weight:600;position:sticky;top:0;background:var(--color-bg-secondary,#f8fafc);z-index:1;">
              <div>Code</div><div>Ratio</div><div>Unité</div><div>Heures/u</div><div style="text-align:right;">Coût (PU)</div><div style="text-align:center;">Articles / liaison</div><div style="text-align:right;">Remarque</div>
            </div>
            <div style="padding:0 8px 8px 8px;width:100%;box-sizing:border-box;">
              ${series.map(serie => {
                const sKey = `s:${serie.serie_code}`;
                const sOpen = isFiltering || !!state.expanded[sKey];
                return `
                  <div style="border:1px solid var(--color-border,#e5e7eb);border-radius:8px;margin-top:10px;overflow:hidden;">
                    <div data-toggle="${escapeHtml(sKey)}" tabindex="0" style="padding:10px 12px;background:var(--color-bg-secondary,#f8fafc);cursor:pointer;display:flex;justify-content:space-between;gap:8px;align-items:center;font-weight:700;">
                      <div>
                        <span aria-hidden="true">${sOpen ? '&#9662;' : '&#9656;'}</span>
                        ${escapeHtml(serie.serie_code === '(sans-serie)' ? 'Sans série' : `${serie.serie_code} - ${serie.serie_label || ''}`)}
                      </div>
                      <div class="text-muted" style="font-weight:500;">${serie.ratioCount} ratio(s)</div>
                    </div>
                    ${sOpen ? `<div style="padding:6px 8px 8px 8px;">
                      ${(!serie.subs || !serie.subs.length) ? '<div class="text-muted" style="padding:8px 4px;">Aucun ratio dans cette série.</div>' : ''}
                      ${(() => {
                        const directSubs = serie.subs.filter(sub => sub.sub_code === '__serie_direct__');
                        const normalSubs = serie.subs.filter(sub => sub.sub_code !== '__serie_direct__');
                        const directHtml = directSubs.map(sub => renderGroups(sub.groups, 10)).join('');
                        const subsHtml = normalSubs.map(sub => {
                          const subKey = `sub:${serie.serie_code}:${sub.sub_code}`;
                          const subOpen = isFiltering || !!state.expanded[subKey];
                          const subRatioCount = sub.groups.reduce((a,g)=>a+g.items.length,0);
                          const subLabel = (sub.sub_code && sub.sub_code !== '(sans-sous-groupe)')
                            ? `${(sub.sub_short || sub.sub_code.replace(/^\d{2}/,''))} - ${sub.sub_label || ''}`
                            : 'Sans sous-groupe';
                          return `
                            <div style="border:1px solid var(--color-border,#eef2f7);border-radius:6px;margin:6px 0;overflow:hidden;">
                              <div data-toggle="${escapeHtml(subKey)}" tabindex="0" style="padding:8px 10px;background:var(--color-bg-tertiary,#f3f4f6);cursor:pointer;display:flex;justify-content:space-between;gap:8px;align-items:center;font-weight:600;">
                                <div><span aria-hidden="true">${subOpen ? '&#9662;' : '&#9656;'}</span> ${escapeHtml(subLabel)}</div>
                                <div class="text-muted" style="font-weight:500;">${subRatioCount} ratio(s)</div>
                              </div>
                              ${subOpen ? `<div style="padding:4px 8px 8px 8px;">${sub.groups.length ? renderGroups(sub.groups, 10) : '<div class="text-muted" style="padding:8px 4px;">Aucun ratio dans ce sous-groupe.</div>'}</div>` : ''}
                            </div>`;
                        }).join('');
                        return directHtml + subsHtml;
                      })()}
                    </div>` : ''}
                  </div>`;
              }).join('')}
            </div>
          </div>

          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 12px;flex-wrap:wrap;border-top:1px solid var(--color-border,#e5e7eb);background:var(--color-bg-secondary,#f8fafc);">
            <div class="text-muted" style="font-size:12px;">${state.total} ratio(s) · ${totalLines} ligne(s) · ${totalLinked} liée(s) catalogue</div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <label class="text-muted" style="font-size:12px;">Taille page
                <select id="ratio-page-size" class="form-input" style="width:90px;display:inline-block;margin-left:6px;">
                  ${[50,100,200,500].map(n => `<option value="${n}" ${Number(state.pageSize)===n?'selected':''}>${n}</option>`).join('')}
                </select>
              </label>
              <button class="btn btn-secondary btn-sm" id="ratio-prev" ${state.page <= 1 ? 'disabled' : ''}>Précédent</button>
              <span class="text-muted" style="font-size:12px;">Page ${state.page} / ${totalPages}</span>
              <button class="btn btn-secondary btn-sm" id="ratio-next" ${state.page >= totalPages ? 'disabled' : ''}>Suivant</button>
            </div>
          </div>
        </div>
        ` : ''}
      ${(!state.loading && !state.error && !state.items.length) ? '<div class="card"><div class="empty-state">Aucun ratio importé. Utilisez ? Importer ?.</div></div>' : ''}

      ${renderImportModal()}
    `;

    bind();
    const newScroll = container.querySelector('.table-wrapper');
    if (newScroll) { newScroll.scrollTop = prevScrollTop; newScroll.scrollLeft = prevScrollLeft; }
    if (focusKey) {
      const row = container.querySelector(`[data-toggle="${CSS.escape(focusKey)}"]`);
      if (row) { row.focus?.(); row.scrollIntoView({ block: 'nearest' }); }
    }
  }

  function bind() {
    container.querySelector('#ratio-q')?.addEventListener('keydown', (e) => { if (e.key === 'Enter') { state.q = e.target.value?.trim() || ''; state.page = 1; load(); } });
    container.querySelector('#ratio-toggle-all')?.addEventListener('click', () => toggleAllExpanded());
    container.querySelector('#ratio-import-open')?.addEventListener('click', () => setState({ importOpen: true }));
    container.querySelector('#ratio-import-close')?.addEventListener('click', () => setState({ importOpen: false }));
    container.querySelector('#ratio-import-overlay')?.addEventListener('click', (e) => { if (e.target?.id === 'ratio-import-overlay') setState({ importOpen: false }); });
    container.querySelector('#ratio-import-file')?.addEventListener('change', (e) => onFile(e.target.files?.[0] || null));
    container.querySelector('#ratio-import-apply')?.addEventListener('click', () => applyImport());
    container.querySelector('#ratio-prev')?.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; load(); } });
    container.querySelector('#ratio-next')?.addEventListener('click', () => { const totalPages = Math.max(1, Math.ceil((state.total || 0) / (state.pageSize || 200))); if (state.page < totalPages) { state.page += 1; load(); } });
    container.querySelector('#ratio-page-size')?.addEventListener('change', (e) => { state.pageSize = Number(e.target.value) || 200; state.page = 1; load(); });
    container.querySelectorAll('[data-toggle]').forEach(el => {
      el.addEventListener('click', () => toggle(el.getAttribute('data-toggle')));
      el.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(el.getAttribute('data-toggle')); } });
    });
  }

  return {
    async render() {
      container = document.createElement('div');
      container.className = 'page-content chiffrage-ratios-page';
      container.style.maxWidth = '100%';
      container.style.width = '100%';
      container.style.padding = '12px 16px';
      render();
      await load();
      return container;
    },
    unmount() { container = null; }
  };
}
