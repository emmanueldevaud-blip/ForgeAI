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


function fmt(n){ if(n===null||n===undefined||n==='') return 'non disponible'; const x=Number(n); if(Number.isNaN(x)) return String(n); return x.toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2}); }
function fmtPct(n){ if(n===null||n===undefined||n==='') return 'N/A'; const x=Number(n); if(Number.isNaN(x)) return 'N/A'; return `${x.toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2})} %`; }
function sevBadge(sev){ const m={ok:['OK','badge-success'],warning:['Alerte','badge-warning'],critical:['Critique','badge-danger']}; const [l,c]=m[sev]||['N/A','badge-secondary']; return `<span class="badge ${c}">${l}</span>`; }
function changeLabel(t){ return ({added:'Ajout',removed:'Suppression',modified:'Modifié',unchanged:'Inchangé'})[t]||t||'-'; }

export function createChiffrageComparisonPage(){
  let container=null;
  let state={projects:[], projectId:'', versions:[], refVersionId:'', curVersionId:'', level:'2', comp:null, loading:false,
    projectIds:[], projectCmp:null, projectLevel:'2'};

  function setState(p){ state={...state,...p}; render(); }

  async function loadProjects(){
    try{ const res=await chiffrageApi.listProjects({page:1,page_size:200}); setState({projects:res.items||[]}); }
    catch(e){ toast.show(e?.message||'Erreur chargement projets','error'); }
  }
  async function loadVersions(projectId){
    if(!projectId){ setState({versions:[], refVersionId:'', curVersionId:''}); return; }
    try{
      // get budgets then versions
      const budgets = await chiffrageApi.listBudgets(projectId);
      let versions=[];
      for(const b of (budgets.items||[])){
        const vr = await chiffrageApi.listVersions(b.id);
        (vr.items||[]).forEach(v=>versions.push({...v, budget_name:b.name}));
      }
      versions.sort((a,b)=>(b.version_number-a.version_number)||(b.id-a.id));
      const baseline = versions.find(v=>v.is_baseline);
      setState({versions, refVersionId: baseline?String(baseline.id): (versions[1]?String(versions[1].id):''), curVersionId: versions[0]?String(versions[0].id):''});
    }catch(e){ toast.show(e?.message||'Erreur chargement versions','error'); }
  }

  async function runCompare(){
    if(!state.projectId){ toast.show('Sélectionnez un projet.','error'); return; }
    setState({loading:true});
    try{
      const params={level:state.level};
      if(state.refVersionId) params.reference_version_id=state.refVersionId;
      if(state.curVersionId) params.current_version_id=state.curVersionId;
      const comp = await chiffrageApi.compareVersions(state.projectId, params);
      setState({comp, loading:false});
    }catch(e){ toast.show(e?.message||'Erreur comparaison','error'); setState({loading:false}); }
  }

  async function runProjectCompare(){
    const ids = state.projectIds.map(Number).filter(Boolean);
    if(ids.length < 2){ toast.show('Sélectionnez au moins 2 projets.','error'); return; }
    setState({loading:true});
    try{
      const comp = await chiffrageApi.compareProjects({project_ids: ids, level: Number(state.projectLevel)});
      setState({projectCmp: comp, loading:false});
    }catch(e){ toast.show(e?.message||'Erreur comparaison projets','error'); setState({loading:false}); }
  }

  async function setBaseline(versionId){
    try{
      await chiffrageApi.setBaseline(versionId);
      toast.show('Baseline définie (action explicite).','success');
      await loadVersions(state.projectId);
    }catch(e){ toast.show(e?.message||'Impossible de définir la baseline (version validée requise).','error'); }
  }
  async function validateVersion(versionId){
    try{ await chiffrageApi.validateVersion(versionId); toast.show('Version validée.','success'); await loadVersions(state.projectId); }
    catch(e){ toast.show(e?.message||'Validation impossible','error'); }
  }

  function bind(){
    container.querySelector('#cmp-project')?.addEventListener('change', async (e)=>{ state.projectId=e.target.value; await loadVersions(state.projectId); render(); });
    container.querySelector('#cmp-ref')?.addEventListener('change',(e)=>{ state.refVersionId=e.target.value; });
    container.querySelector('#cmp-cur')?.addEventListener('change',(e)=>{ state.curVersionId=e.target.value; });
    container.querySelector('#cmp-level')?.addEventListener('change',(e)=>{ state.level=e.target.value; });
    container.querySelector('#cmp-run')?.addEventListener('click', runCompare);
    container.querySelector('#cmp-run-projects')?.addEventListener('click', runProjectCompare);
    container.querySelector('#cmp-level-proj')?.addEventListener('change',(e)=>{ state.projectLevel=e.target.value; });
    container.querySelectorAll('[data-action="set-baseline"]').forEach(btn=>btn.addEventListener('click',()=>setBaseline(Number(btn.dataset.id))));
    container.querySelectorAll('[data-action="validate-version"]').forEach(btn=>btn.addEventListener('click',()=>validateVersion(Number(btn.dataset.id))));
    container.querySelectorAll('.cmp-proj-check').forEach(cb=>cb.addEventListener('change',()=>{
      const id=Number(cb.value); const set=new Set(state.projectIds);
      if(cb.checked) set.add(id); else set.delete(id); state.projectIds=[...set];
    }));
  }

  function renderVersionCompare(){
    const c = state.comp;
    if(!c) return '<div class="text-muted">Lancez une comparaison.</div>';
    const rows = c.rows || [];
    const top = c.top_deltas || [];
    const l5 = c.l5_rows || [];
    return `
      <div class="alert ${c.is_comparable ? 'alert-info':'alert-warning'}" style="margin-bottom:12px;">
        <strong>${c.is_comparable ? 'Comparaison calculée' : 'Comparaison non fiable / incomplète'}</strong>
        ${c.incomparability_reason ? `<div>${escapeHtml(c.incomparability_reason)}</div>`:''}
        ${(c.warnings||[]).map(w=>`<div>${escapeHtml(w)}</div>`).join('')}
      </div>
      ${c.total ? `<div class="card" style="margin-bottom:12px;"><h3>Synthèse totale</h3>
        <div style="display:flex;gap:16px;flex-wrap:wrap;">
          <div><span class="text-muted">Référence</span><div><strong>${fmt(c.total.reference_amount)}</strong></div></div>
          <div><span class="text-muted">Courant</span><div><strong>${fmt(c.total.current_amount)}</strong></div></div>
          <div><span class="text-muted">Écart €</span><div><strong>${fmt(c.total.delta_amount)}</strong></div></div>
          <div><span class="text-muted">Écart %</span><div><strong>${fmtPct(c.total.delta_percent)}</strong></div></div>
          <div><span class="text-muted">Sévérité</span><div>${sevBadge(c.total.severity)}</div></div>
        </div></div>`:''}

      <div class="card" style="margin-bottom:12px;"><h3>Top écarts (niveau sélectionné)</h3>
        <div class="table-responsive"><table class="table"><thead><tr><th>Poste</th><th>Type</th><th>Réf.</th><th>Courant</th><th>Écart €</th><th>Écart %</th><th>Sévérité</th></tr></thead>
        <tbody>${top.map(r=>`<tr><td>${escapeHtml(r.label||'')}</td><td>${changeLabel(r.change_type)}</td><td>${fmt(r.reference_amount)}</td><td>${fmt(r.current_amount)}</td><td>${fmt(r.delta_amount)}</td><td>${fmtPct(r.delta_percent)}</td><td>${sevBadge(r.severity)}</td></tr>`).join('') || '<tr><td colspan="7" class="empty-state">Aucun écart calculable.</td></tr>'}</tbody></table></div></div>

      <div class="card" style="margin-bottom:12px;"><h3>Détail par poste (Area/Élément/Sous-élément)</h3>
        <div class="table-responsive"><table class="table"><thead><tr><th>Niveau</th><th>Code</th><th>Libellé</th><th>Type</th><th>Réf.</th><th>Courant</th><th>Écart €</th><th>Écart %</th><th>Sévérité</th><th>Note</th></tr></thead>
        <tbody>${rows.map(r=>`<tr class="${r.severity==='critical'?'row-danger':(r.severity==='warning'?'row-warning':'')}"><td>L${r.level}</td><td>${escapeHtml([r.area_code,r.element_code,r.subelement_code].filter(Boolean).join(' / ')||'-')}</td><td>${escapeHtml(r.label||'')}</td><td>${changeLabel(r.change_type)}</td><td>${fmt(r.reference_amount)}</td><td>${fmt(r.current_amount)}</td><td>${fmt(r.delta_amount)}</td><td>${fmtPct(r.delta_percent)}</td><td>${sevBadge(r.severity)}</td><td>${escapeHtml(r.incomparability_reason||'')}</td></tr>`).join('') || '<tr><td colspan="10" class="empty-state">Aucune ligne.</td></tr>'}</tbody></table></div></div>

      <div class="card"><h3>Détail L5 — quantités / prix unitaires (lignes comparables)</h3>
        <p class="text-muted">Comparaison ligne à ligne L5. Les quantités/prix unitaires ne sont pas comparés quand les unités sont incompatibles ou la donnée absente.</p>
        <div class="table-responsive"><table class="table">
          <thead><tr><th>Code</th><th>Libellé</th><th>Type</th><th>UdM réf.</th><th>UdM cour.</th><th>Qté réf.</th><th>Qté cour.</th><th>Δ Qté</th><th>Δ Qté %</th><th>PU réf.</th><th>PU cour.</th><th>Δ PU</th><th>Δ PU %</th><th>Montant réf.</th><th>Montant cour.</th><th>Δ Montant</th><th>Note</th></tr></thead>
          <tbody>${l5.map(r=>`<tr class="${r.change_type==='added'?'row-info':(r.change_type==='removed'?'row-warning':'')}">
            <td>${escapeHtml([r.area_code,r.element_code,r.subelement_code,r.ratio_code].filter(Boolean).join(' / ')||'-')}</td>
            <td>${escapeHtml(r.label||'')}</td>
            <td>${changeLabel(r.change_type)}</td>
            <td>${escapeHtml(r.unit_code_reference||'')}</td>
            <td>${escapeHtml(r.unit_code_current||'')}</td>
            <td>${r.quantity_reference==null?'<span class="text-muted">non disponible</span>':fmt(r.quantity_reference)}</td>
            <td>${r.quantity_current==null?'<span class="text-muted">non disponible</span>':fmt(r.quantity_current)}</td>
            <td>${r.quantity_delta==null?'<span class="text-muted">N/A</span>':fmt(r.quantity_delta)}</td>
            <td>${r.quantity_delta_percent==null?'<span class="text-muted">N/A</span>':fmtPct(r.quantity_delta_percent)}</td>
            <td>${r.unit_cost_reference==null?'<span class="text-muted">non disponible</span>':fmt(r.unit_cost_reference)}</td>
            <td>${r.unit_cost_current==null?'<span class="text-muted">non disponible</span>':fmt(r.unit_cost_current)}</td>
            <td>${r.unit_cost_delta==null?'<span class="text-muted">N/A</span>':fmt(r.unit_cost_delta)}</td>
            <td>${r.unit_cost_delta_percent==null?'<span class="text-muted">N/A</span>':fmtPct(r.unit_cost_delta_percent)}</td>
            <td>${fmt(r.amount_reference)}</td>
            <td>${fmt(r.amount_current)}</td>
            <td>${fmt(r.amount_delta)}</td>
            <td>${escapeHtml(r.incomparability_reason||'')}</td>
          </tr>`).join('') || '<tr><td colspan="17" class="empty-state">Aucune ligne L5 comparable (versions non matérialisées ou aucune ligne).</td></tr>'}</tbody>
        </table></div></div>`;
  }

  function renderProjectCompare(){
    const c = state.projectCmp;
    if(!c) return '<div class="text-muted">Sélectionnez des projets puis lancez la comparaison.</div>';
    const cards = c.cards||[];
    const rows = c.rows||[];
    const indicatorCell = (ind)=> ind && ind.available ? fmt(ind.value) : `<span class="text-muted">${escapeHtml(ind?.reason||'non disponible')}</span>`;
    return `
      <div class="alert ${c.is_comparable ? 'alert-info':'alert-warning'}" style="margin-bottom:12px;">
        <strong>${c.is_comparable ? 'Comparaison projets calculée' : 'Comparaison partielle / non comparable'}</strong>
        ${c.incomparability_reason ? `<div>${escapeHtml(c.incomparability_reason)}</div>`:''}
        ${(c.warnings||[]).map(w=>`<div>${escapeHtml(w)}</div>`).join('')}
      </div>
      <div class="card" style="margin-bottom:12px;"><h3>Synthèse projets</h3>
        <div class="table-responsive"><table class="table"><thead><tr><th>Projet</th><th>Typologie</th><th>Version</th><th>Total HT</th><th>€/m² bâtiment</th><th>€/m² plancher</th><th>€/m² habitable</th><th>€/logement</th><th>€/place</th></tr></thead>
        <tbody>${cards.map(card=>`<tr><td>${escapeHtml(card.project.name)}</td><td>${escapeHtml(card.project.typology)}</td><td>${card.version?`v${card.version.version_number}${card.version.is_baseline?' (baseline)':''}`:'<span class="text-muted">non disponible</span>'}</td><td>${fmt(card.indicators?.total_excl_inflation)}</td><td>${indicatorCell(card.indicators?.cost_per_building_m2)}</td><td>${indicatorCell(card.indicators?.cost_per_floor_m2)}</td><td>${indicatorCell(card.indicators?.cost_per_habitable_m2)}</td><td>${indicatorCell(card.indicators?.cost_per_housing_unit)}</td><td>${indicatorCell(card.indicators?.cost_per_seat)}</td></tr>`).join('')}</tbody></table></div></div>

      <div class="card"><h3>Écarts par poste (vs premier projet de référence)</h3>
        <div class="table-responsive"><table class="table"><thead><tr><th>Code</th><th>Libellé</th>${cards.map(c=>`<th>${escapeHtml(c.project.name)} (montant)</th><th>Écart %</th>`).join('')}</tr></thead>
        <tbody>${rows.map(r=>`<tr><td>${escapeHtml([r.area_code,r.element_code,r.subelement_code].filter(Boolean).join(' / ')||'-')}</td><td>${escapeHtml(r.label||'')}</td>${(r.cells||[]).map(cell=>`<td>${fmt(cell.amount)}</td><td>${fmtPct(cell.delta_percent)} ${sevBadge(cell.severity)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${2 + cards.length*2}" class="empty-state">Aucune ligne comparable.</td></tr>`}</tbody></table></div>
      </div>`;
  }

  function render(){
    if(!container) return;
    const versions = state.versions||[];
    container.innerHTML = `
      <div class="page-header"><div><h1>Chiffrage — Comparaison</h1><p class="text-muted">Comparaison versions (baseline/courante) et projets comparables. Calculs serveur, aucune modification des versions/baselines source.</p></div></div>

      <div class="card" style="margin-bottom:16px;"><h2>1. Comparer deux versions d'un projet</h2>
        <div style="display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;align-items:end;">
          <label class="form-group"><span>Projet</span><select class="form-control" id="cmp-project"><option value="">Sélectionner...</option>${state.projects.map(p=>`<option value="${p.id}" ${String(state.projectId)===String(p.id)?'selected':''}>${escapeHtml((p.reference? p.reference+' - ':'')+p.name)}</option>`).join('')}</select></label>
          <label class="form-group"><span>Version de référence (baseline/antérieure)</span><select class="form-control" id="cmp-ref"><option value="">Auto (baseline)</option>${versions.map(v=>`<option value="${v.id}" ${String(state.refVersionId)===String(v.id)?'selected':''}>v${v.version_number} - ${escapeHtml(v.label||v.budget_name||'')}${v.is_baseline?' [baseline]':''}</option>`).join('')}</select></label>
          <label class="form-group"><span>Version courante / comparée</span><select class="form-control" id="cmp-cur"><option value="">Auto (dernière)</option>${versions.map(v=>`<option value="${v.id}" ${String(state.curVersionId)===String(v.id)?'selected':''}>v${v.version_number} - ${escapeHtml(v.label||v.budget_name||'')}${v.is_baseline?' [baseline]':''}</option>`).join('')}</select></label>
          <label class="form-group"><span>Niveau analytique</span><select class="form-control" id="cmp-level"><option value="2" ${state.level==='2'?'selected':''}>Area (L2)</option><option value="3" ${state.level==='3'?'selected':''}>Élément (L3)</option><option value="4" ${state.level==='4'?'selected':''}>Sous-élément (L4)</option><option value="1" ${state.level==='1'?'selected':''}>Total (L1)</option></select></label>
          <div><button class="btn btn-primary" id="cmp-run" ${state.loading?'disabled':''}>Comparer</button></div>
        </div>
        ${versions.length ? `<details style="margin-top:10px;"><summary>Versions du projet (baseline/validation explicite)</summary><div class="table-responsive"><table class="table"><thead><tr><th>Version</th><th>Budget</th><th>Statut</th><th>Baseline</th><th>Total HT</th><th>Actions</th></tr></thead><tbody>${versions.map(v=>`<tr><td>v${v.version_number}</td><td>${escapeHtml(v.budget_name||'-')}</td><td>${escapeHtml(v.status)}</td><td>${v.is_baseline?'Oui':'Non'}</td><td>${fmt(v.total_excl_inflation)}</td><td>${v.status!=='validated'?`<button class="btn btn-sm btn-secondary" data-action="validate-version" data-id="${v.id}">Valider</button>`:''} ${v.status==='validated' && !v.is_baseline ? `<button class="btn btn-sm btn-secondary" data-action="set-baseline" data-id="${v.id}">Définir baseline</button>`:''} <a class="btn btn-sm btn-secondary" href="#/chiffrage/versions/${v.id}">Lignes</a></td></tr>`).join('')}</tbody></table></div></details>`:''}
      </div>

      <div style="margin-bottom:16px;">${renderVersionCompare()}</div>

      <div class="card" style="margin-bottom:16px;"><h2>2. Comparer des projets (même typologie)</h2>
        <p class="text-muted">Sélectionnez au moins 2 projets. Les indicateurs non disponibles ne sont jamais affichés comme 0.</p>
        <div style="display:flex;gap:16px;flex-wrap:wrap;margin-bottom:12px;">${state.projects.map(p=>`<label style="display:flex;gap:6px;align-items:center;"><input type="checkbox" class="cmp-proj-check" value="${p.id}" ${state.projectIds.includes(p.id)?'checked':''}> ${escapeHtml(p.name)} <span class="text-muted">(${escapeHtml(p.typology)})</span></label>`).join('')}</div>
        <div style="display:flex;gap:12px;align-items:end;flex-wrap:wrap;">
          <label class="form-group"><span>Niveau analytique</span><select class="form-control" id="cmp-level-proj"><option value="2" ${state.projectLevel==='2'?'selected':''}>Area (L2)</option><option value="3" ${state.projectLevel==='3'?'selected':''}>Élément (L3)</option><option value="4" ${state.projectLevel==='4'?'selected':''}>Sous-élément (L4)</option></select></label>
          <div><button class="btn btn-primary" id="cmp-run-projects" ${state.loading?'disabled':''}>Comparer les projets</button></div>
        </div>
      </div>

      <div>${renderProjectCompare()}</div>
    `;
    bind();
  }

  return {
    async render(){
      container=document.createElement('div');
      container.className='page chiffrage-comparison-page';
      render();
      await loadProjects();
      return container;
    },
    unmount(){ container=null; }
  };
}
