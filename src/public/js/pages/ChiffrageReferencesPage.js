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


export function createChiffrageReferencesPage(){
  let container=null; let state={ratios:[],articles:[],q:'',territory:'',file:null,loading:false,tab:'ratios'};
  function setState(p){ state={...state,...p}; render(); }
  async function load(){ setState({loading:true}); try{ const [r,a]=await Promise.all([chiffrageApi.listRatioReferences({q:state.q||undefined,limit:500}), chiffrageApi.listArticleReferences({q:state.q||undefined,territory:state.territory||undefined,limit:500})]); setState({ratios:r.items||[],articles:a.items||[],loading:false}); }catch(e){ setState({loading:false}); toast.show(e?.message||'Erreur chargement références','error'); } }
  async function doImport(){ if(!state.file){ toast.show('Sélectionnez un fichier XLSX.','error'); return; } try{ const r=await chiffrageApi.importReferences(state.file,false); toast.show(`Import références: ratios=${r.ratios}, articles=${r.articles}`,'success'); await load(); }catch(e){ toast.show(e?.message||'Erreur import références','error'); } }
  function bind(){
    container.querySelector('#ref-q')?.addEventListener('input',e=>state.q=e.target.value);
    container.querySelector('#ref-ter')?.addEventListener('input',e=>state.territory=e.target.value);
    container.querySelector('#ref-search')?.addEventListener('click',load);
    container.querySelector('#ref-file')?.addEventListener('change',e=>state.file=e.target.files?.[0]||null);
    container.querySelector('#ref-import')?.addEventListener('click',doImport);
    container.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>setState({tab:b.dataset.tab})));
  }
  function render(){ if(!container) return; container.innerHTML=`
    <div class="page-header"><div><h1>Chiffrage — Références Ratios / Articles</h1><p class="text-muted">Import et consultation des références Excel (Ratios/Articles). Aucune application automatique aux budgets.</p></div></div>
    <div class="card" style="margin-bottom:16px;"><div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end;">
      <label class="form-group"><span>Recherche</span><input class="form-control" id="ref-q" value="${escapeHtml(state.q)}"></label>
      <label class="form-group"><span>Territoire (articles)</span><input class="form-control" id="ref-ter" value="${escapeHtml(state.territory)}"></label>
      <button class="btn btn-secondary" id="ref-search">Rechercher</button>
      <label class="form-group"><span>Import XLSX Ratios/Articles</span><input type="file" id="ref-file" accept=".xlsx"></label>
      <button class="btn btn-primary" id="ref-import">Importer</button>
    </div></div>
    <div class="card"><div style="display:flex;gap:8px;margin-bottom:8px;"><button class="btn ${state.tab==='ratios'?'btn-primary':'btn-secondary'}" data-tab="ratios">Ratios (${state.ratios.length})</button><button class="btn ${state.tab==='articles'?'btn-primary':'btn-secondary'}" data-tab="articles">Articles (${state.articles.length})</button></div>
    ${state.tab==='ratios' ? `<div class="table-responsive"><table class="table"><thead><tr><th>Code</th><th>Libellé</th><th>Unité</th><th>Typologie</th><th>Valeur</th><th>Devise</th><th>Source</th></tr></thead><tbody>${state.ratios.map(r=>`<tr><td>${escapeHtml(r.code||'')}</td><td>${escapeHtml(r.label||'')}</td><td>${escapeHtml(r.unit_code||'')}</td><td>${escapeHtml(r.typology_scope||'')}</td><td>${r.value??''}</td><td>${escapeHtml(r.currency_code||'')}</td><td>${escapeHtml(r.source_name||'')}</td></tr>`).join('')||'<tr><td colspan="7" class="empty-state">Aucune référence ratio.</td></tr>'}</tbody></table></div>` :
    `<div class="table-responsive"><table class="table"><thead><tr><th>Code</th><th>Libellé</th><th>Unité</th><th>Territoire</th><th>Prix</th><th>Devise</th><th>Source</th></tr></thead><tbody>${state.articles.map(r=>`<tr><td>${escapeHtml(r.code||'')}</td><td>${escapeHtml(r.label||'')}</td><td>${escapeHtml(r.unit_code||'')}</td><td>${escapeHtml(r.territory||'')}</td><td>${r.price??''}</td><td>${escapeHtml(r.currency_code||'')}</td><td>${escapeHtml(r.source_name||'')}</td></tr>`).join('')||'<tr><td colspan="7" class="empty-state">Aucune référence article.</td></tr>'}</tbody></table></div>`}
    </div>`; bind(); }
  return { async render(){ container=document.createElement('div'); container.className='page chiffrage-references-page'; render(); await load(); return container; }, unmount(){ container=null; } };
}
