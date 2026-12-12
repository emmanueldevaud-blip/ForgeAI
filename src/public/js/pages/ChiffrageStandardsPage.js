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
function fmtPct(n){ if(n===null||n===undefined) return 'N/A'; const x=Number(n); if(Number.isNaN(x)) return 'N/A'; return x.toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2})+' %'; }

export function createChiffrageStandardsPage(){
  let container=null;
  let state={items:[], selected:null, projects:[], versions:[], projectId:'', versionId:'', compare:null, loading:false, form:{name:'',typology:'SALLE_DE_CULTE',unit_code:'m2_batiment',currency_code:'EUR',version_label:'',notes:''}, lineForm:{area_code:'',element_code:'',subelement_code:'',label:'',amount:'',unit_code:''}, lines:[]};
  function setState(p){ state={...state,...p}; render(); }
  async function load(){ try{ const r=await chiffrageApi.listStandards(); setState({items:r.items||[]}); }catch(e){ toast.show(e?.message||'Erreur chargement standards','error'); } }
  async function loadProjects(){ try{ const r=await chiffrageApi.listProjects({page:1,page_size:200}); state.projects=r.items||[]; }catch{} }
  async function loadVersions(projectId){ state.versions=[]; state.versionId=''; if(!projectId) return; try{ const b=await chiffrageApi.listBudgets(projectId); let v=[]; for(const bud of (b.items||[])){ const vr=await chiffrageApi.listVersions(bud.id); (vr.items||[]).forEach(x=>v.push({...x,budget_name:bud.name})); } v.sort((a,b)=> (b.version_number-a.version_number)||(b.id-a.id)); state.versions=v; }catch(e){ toast.show(e?.message||'Erreur versions','error'); } }
  async function saveStandard(){ try{
    const payload={...state.form, lines: state.lines.map(l=>({...l, amount:Number(l.amount)}))};
    await chiffrageApi.createStandard(payload); toast.show('Standard créé.','success'); state.lines=[]; state.form={...state.form,name:'',notes:'',version_label:''}; await load(); render();
  }catch(e){ toast.show(e?.message||'Erreur création standard','error'); } }
  async function openStandard(id){ try{ const r=await chiffrageApi.getStandard(id); setState({selected:r}); }catch(e){ toast.show(e?.message||'Erreur détail standard','error'); } }
  async function runCompare(){ if(!state.versionId||!state.selected){ toast.show('Sélectionnez une version et un standard.','error'); return; } try{ const r=await chiffrageApi.compareVersionToStandard(state.versionId, state.selected.id, {level:4}); setState({compare:r}); }catch(e){ toast.show(e?.message||'Erreur comparaison standard','error'); } }
  function bind(){
    container.querySelector('#std-refresh')?.addEventListener('click', load);
    container.querySelectorAll('[data-action="open-std"]').forEach(btn=>btn.addEventListener('click',()=>openStandard(Number(btn.dataset.id))));
    container.querySelector('#std-save')?.addEventListener('click', saveStandard);
    container.querySelector('#std-add-line')?.addEventListener('click',()=>{ const f=state.lineForm; if(!f.amount){ toast.show('Montant ligne requis','error'); return; } state.lines.push({...f}); state.lineForm={area_code:'',element_code:'',subelement_code:'',label:'',amount:'',unit_code:''}; render(); });
    ['name','typology','unit_code','currency_code','version_label','notes'].forEach(k=>{ container.querySelector(`#std-${k}`)?.addEventListener('change',(e)=>{ state.form[k]=e.target.value; }); });
    ['area_code','element_code','subelement_code','label','amount','unit_code'].forEach(k=>{ container.querySelector(`#stdl-${k}`)?.addEventListener('input',(e)=>{ state.lineForm[k]=e.target.value; }); });
    container.querySelector('#std-project')?.addEventListener('change', async (e)=>{ state.projectId=e.target.value; await loadVersions(state.projectId); render(); });
    container.querySelector('#std-version')?.addEventListener('change',(e)=>{ state.versionId=e.target.value; });
    container.querySelector('#std-compare')?.addEventListener('click', runCompare);
  }
  function render(){
    if(!container) return;
    const sel=state.selected; const cmp=state.compare;
    container.innerHTML = `
      <div class="page-header"><div><h1>Chiffrage — Standards de coûts</h1><p class="text-muted">Référentiels de standards (Lot 6). Comparaison au standard uniquement si typologie/devise/unité/périmètre compatibles.</p></div><div><button class="btn btn-secondary" id="std-refresh">Actualiser</button></div></div>
      <div class="grid grid-2" style="gap:16px;align-items:start;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));">
        <div class="card"><h2>Standards</h2>
          <div class="table-responsive"><table class="table"><thead><tr><th>Nom</th><th>Typologie</th><th>Unité</th><th>Devise</th><th>Actif</th><th></th></tr></thead>
          <tbody>${(state.items||[]).map(s=>`<tr><td>${escapeHtml(s.name)}</td><td>${escapeHtml(s.typology)}</td><td>${escapeHtml(s.unit_code)}</td><td>${escapeHtml(s.currency_code)}</td><td>${s.is_active?'Oui':'Non'}</td><td><button class="btn btn-sm btn-secondary" data-action="open-std" data-id="${s.id}">Ouvrir</button></td></tr>`).join('') || '<tr><td colspan="6" class="empty-state">Aucun standard.</td></tr>'}</tbody></table></div>
          <hr/>
          <h3>Créer un standard</h3>
          <div class="form-grid-2" style="gap:8px;">
            <label class="form-group"><span>Nom</span><input class="form-control" id="std-name" value="${escapeHtml(state.form.name)}"></label>
            <label class="form-group"><span>Typologie</span><select class="form-control" id="std-typology"><option value="SALLE_DE_CULTE" ${state.form.typology==='SALLE_DE_CULTE'?'selected':''}>SALLE_DE_CULTE</option><option value="LOGEMENT" ${state.form.typology==='LOGEMENT'?'selected':''}>LOGEMENT</option></select></label>
            <label class="form-group"><span>Unité</span><select class="form-control" id="std-unit_code">${['m2_batiment','m2_plancher','m2_habitable','logement','place','forfait','unite'].map(u=>`<option value="${u}" ${state.form.unit_code===u?'selected':''}>${u}</option>`).join('')}</select></label>
            <label class="form-group"><span>Devise</span><input class="form-control" id="std-currency_code" value="${escapeHtml(state.form.currency_code)}"></label>
            <label class="form-group"><span>Version</span><input class="form-control" id="std-version_label" value="${escapeHtml(state.form.version_label||'')}"></label>
            <label class="form-group"><span>Notes</span><input class="form-control" id="std-notes" value="${escapeHtml(state.form.notes||'')}"></label>
          </div>
          <h4>Lignes de standard (L4 par défaut)</h4>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px;">
            <input class="form-control" id="stdl-area_code" placeholder="Area" value="${escapeHtml(state.lineForm.area_code)}">
            <input class="form-control" id="stdl-element_code" placeholder="Element" value="${escapeHtml(state.lineForm.element_code)}">
            <input class="form-control" id="stdl-subelement_code" placeholder="Subelement" value="${escapeHtml(state.lineForm.subelement_code)}">
            <input class="form-control" id="stdl-label" placeholder="Libellé" value="${escapeHtml(state.lineForm.label)}">
            <input class="form-control" id="stdl-amount" placeholder="Montant / unité std" value="${escapeHtml(state.lineForm.amount)}">
            <input class="form-control" id="stdl-unit_code" placeholder="Unité (optionnel)" value="${escapeHtml(state.lineForm.unit_code)}">
          </div>
          <div style="margin-top:8px;display:flex;gap:8px;"><button class="btn btn-secondary" id="std-add-line">Ajouter ligne</button><button class="btn btn-primary" id="std-save">Créer standard</button></div>
          <div class="text-muted" style="margin-top:8px;">${state.lines.length} ligne(s) en attente.</div>
        </div>

        <div class="card"><h2>Détail / comparaison</h2>
          ${sel ? `<div><strong>${escapeHtml(sel.name)}</strong> — ${escapeHtml(sel.typology)} — ${escapeHtml(sel.unit_code)} — ${escapeHtml(sel.currency_code)}</div>
          <div class="table-responsive" style="margin-top:8px;"><table class="table"><thead><tr><th>Code</th><th>Libellé</th><th>Montant std</th><th>Unité</th></tr></thead><tbody>${(sel.lines||[]).map(l=>`<tr><td>${escapeHtml([l.area_code,l.element_code,l.subelement_code].filter(Boolean).join(' / ')||'-')}</td><td>${escapeHtml(l.label||'')}</td><td>${fmt(l.amount)}</td><td>${escapeHtml(l.unit_code||'')}</td></tr>`).join('') || '<tr><td colspan="4" class="empty-state">Aucune ligne.</td></tr>'}</tbody></table></div>
          <hr/>
          <h3>Comparer à une version</h3>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;align-items:end;">
            <label class="form-group"><span>Projet</span><select class="form-control" id="std-project"><option value="">Sélectionner...</option>${state.projects.map(p=>`<option value="${p.id}" ${String(state.projectId)===String(p.id)?'selected':''}>${escapeHtml(p.name)}</option>`).join('')}</select></label>
            <label class="form-group"><span>Version</span><select class="form-control" id="std-version"><option value="">Sélectionner...</option>${state.versions.map(v=>`<option value="${v.id}" ${String(state.versionId)===String(v.id)?'selected':''}>v${v.version_number} - ${escapeHtml(v.label||'')}</option>`).join('')}</select></label>
            <div><button class="btn btn-primary" id="std-compare">Comparer</button></div>
          </div>` : '<div class="empty-state">Sélectionnez un standard.</div>'}
          ${cmp ? `<div style="margin-top:12px;" class="alert ${cmp.is_comparable?'alert-info':'alert-warning'}">${cmp.is_comparable?'Comparaison calculée.':'Comparaison non comparable / partielle.'} ${escapeHtml(cmp.incomparability_reason||'')}</div>
          <div class="table-responsive"><table class="table"><thead><tr><th>Code</th><th>Libellé</th><th>Std (unité)</th><th>Attendu</th><th>Réel</th><th>Écart €</th><th>Écart %</th><th>Sévérité</th><th>Note</th></tr></thead>
          <tbody>${(cmp.rows||[]).map(r=>`<tr class="${r.severity==='critical'?'row-danger':(r.severity==='warning'?'row-warning':'')}"><td>${escapeHtml([r.area_code,r.element_code,r.subelement_code].filter(Boolean).join(' / ')||'-')}</td><td>${escapeHtml(r.label||'')}</td><td>${fmt(r.standard_amount_unit)}</td><td>${fmt(r.expected_amount)}</td><td>${fmt(r.actual_amount)}</td><td>${fmt(r.delta_amount)}</td><td>${fmtPct(r.delta_percent)}</td><td>${escapeHtml(r.severity||'N/A')}</td><td>${escapeHtml(r.note||'')}</td></tr>`).join('') || '<tr><td colspan="9" class="empty-state">Aucune ligne.</td></tr>'}</tbody></table></div>` : ''}
        </div>
      </div>`;
    bind();
  }
  return { async render(){ container=document.createElement('div'); container.className='page chiffrage-standards-page'; render(); await load(); await loadProjects(); return container; }, unmount(){ container=null; } };
}
