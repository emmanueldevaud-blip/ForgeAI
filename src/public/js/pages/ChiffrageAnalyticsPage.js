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


function fmtMoney(v){ if(v===null||v===undefined||v==='') return '-'; const n=Number(v); if(Number.isNaN(n)) return String(v); return n.toLocaleString('fr-FR',{minimumFractionDigits:2, maximumFractionDigits:2}); }
function sevClass(s){ if(s==='critical') return 'badge-danger'; if(s==='warning') return 'badge-warning'; return 'badge-secondary'; }

export function createChiffrageAnalyticsPage(){
  let container=null; let state={projectId:null, data:null, loading:false};
  function setState(p){ state={...state,...p}; render(); }
  async function load(projectId){ if(!projectId) return; setState({loading:true, projectId}); try{ const data = await chiffrageApi.getProjectAnalytics(projectId); setState({data, loading:false}); } catch(e){ setState({loading:false}); showToast(e?.message||'Erreur analytics','error'); } }
  function bind(){
    container.querySelector('#ana-project-id')?.addEventListener('change', e=> state.projectId = Number(e.target.value)||null);
    container.querySelector('#ana-load')?.addEventListener('click', ()=> load(state.projectId || Number(container.querySelector('#ana-project-id')?.value)));
  }
  function tableRows(items, cols){ return (items||[]).map(r=>`<tr>${cols.map(c=>`<td>${c(r)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${cols.length}" class="empty-state">Aucune donnée.</td></tr>`; }
  function render(){ if(!container) return; const d=state.data; container.innerHTML = `
    <div class="page-header"><div><h1>Chiffrage — Dashboard analytique</h1><p class="text-muted">Synthèse, ventilations, écarts baseline/standards, top contributeurs. Aucune donnée inventée.</p></div></div>
    <div class="card" style="margin-bottom:16px;"><div style="display:flex;gap:8px;align-items:end;flex-wrap:wrap;">
      <label class="form-group"><span>ID projet</span><input class="form-control" id="ana-project-id" type="number" min="1" value="${state.projectId||''}" placeholder="Ex: 1"></label>
      <button class="btn btn-primary" id="ana-load" ${state.loading?'disabled':''}>${state.loading?'Chargement...':'Charger'}</button>
      ${d?.project ? `<span class="text-muted">Projet: <strong>${escapeHtml(d.project.name||'')}</strong> (${escapeHtml(d.project.typology||'')})</span>`:''}
    </div></div>
    ${!d ? `<div class="card"><p class="empty-state">Saisir un ID projet puis charger.</p></div>` : `
    <div class="card" style="margin-bottom:16px;"><h2>Synthèse</h2>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;">
        <div><div class="text-muted">Baseline</div><div><strong>${d.baseline?('v'+d.baseline.version_number+' — '+fmtMoney(d.baseline.total_excl_inflation)):'Non définie'}</strong></div></div>
        <div><div class="text-muted">Version courante</div><div><strong>${d.current?('v'+d.current.version_number+' — '+fmtMoney(d.current.total_excl_inflation)):'Non disponible'}</strong></div></div>
        <div><div class="text-muted">Écart vs baseline</div><div><strong>${d.baseline_vs_current?.total? fmtMoney(d.baseline_vs_current.total.delta_amount)+' ('+(d.baseline_vs_current.total.delta_percent??'N/A')+' %)':'N/A'}</strong></div></div>
        <div><div class="text-muted">Indicateurs</div><div>${d.indicators ? Object.entries(d.indicators).map(([k,v])=> v!=null?`<span class="badge badge-secondary" style="margin:2px;">${escapeHtml(k)}: ${escapeHtml(String(v))}</span>`:'').join('') || '-' : '-'}</div></div>
      </div>
      ${(d.alerts||[]).length?`<div style="margin-top:12px;">${d.alerts.map(a=>`<div class="alert ${a.severity==='critical'?'alert-danger':a.severity==='warning'?'alert-warning':'alert-info'}" style="margin-bottom:6px;">${escapeHtml(a.message||'')}</div>`).join('')}</div>`:''}
      ${(d.warnings||[]).length?`<div class="text-muted" style="margin-top:8px;">${d.warnings.map(w=>escapeHtml(w)).join('<br>')}</div>`:''}
    </div>

    <div class="card" style="margin-bottom:16px;"><h2>Ventilation par phase / option</h2>
      <div class="table-responsive"><table class="table"><thead><tr><th>Phase/option</th><th>Montant</th><th>Part %</th><th>Option</th></tr></thead><tbody>
      ${tableRows(d.by_phase_option, [r=>escapeHtml(r.phase||'-'), r=>fmtMoney(r.amount), r=>r.share_percent??'', r=>r.is_option?'Oui':'Non'])}
      </tbody></table></div></div>

    <div class="card" style="margin-bottom:16px;"><h2>Ventilation par Area / Element / Subelement</h2>
      <div style="display:grid;grid-template-columns:1fr;gap:16px;">
        <div><h3>Par Area</h3><div class="table-responsive"><table class="table"><thead><tr><th>Area</th><th>Montant</th><th>Part %</th></tr></thead><tbody>${tableRows(d.by_area,[r=>escapeHtml(r.area_code||'-'),r=>fmtMoney(r.amount),r=>r.share_percent??''])}</tbody></table></div></div>
        <div><h3>Par Element (top 20)</h3><div class="table-responsive"><table class="table"><thead><tr><th>Area</th><th>Element</th><th>Montant</th><th>Part %</th></tr></thead><tbody>${tableRows((d.by_element||[]).slice(0,20),[r=>escapeHtml(r.area_code||'-'),r=>escapeHtml(r.element_code||'-'),r=>fmtMoney(r.amount),r=>r.share_percent??''])}</tbody></table></div></div>
        <div><h3>Par Subelement (top 30)</h3><div class="table-responsive"><table class="table"><thead><tr><th>Area</th><th>Element</th><th>Subelement</th><th>Montant</th><th>Part %</th></tr></thead><tbody>${tableRows((d.by_subelement||[]).slice(0,30),[r=>escapeHtml(r.area_code||'-'),r=>escapeHtml(r.element_code||'-'),r=>escapeHtml(r.subelement_code||'-'),r=>fmtMoney(r.amount),r=>r.share_percent??''])}</tbody></table></div></div>
      </div></div>

    <div class="card" style="margin-bottom:16px;"><h2>Écarts vs baseline (top contributeurs)</h2>
      <div class="table-responsive"><table class="table"><thead><tr><th>Code</th><th>Libellé</th><th>Réf</th><th>Courant</th><th>Écart</th><th>%</th><th>Sévérité</th></tr></thead><tbody>
      ${tableRows(d.baseline_vs_current?.top_deltas||[], [r=>escapeHtml([r.area_code,r.element_code,r.subelement_code].filter(Boolean).join('.')||'-'), r=>escapeHtml(r.label||'-'), r=>fmtMoney(r.reference_amount), r=>fmtMoney(r.current_amount), r=>fmtMoney(r.delta_amount), r=>r.delta_percent??'', r=>`<span class="badge ${sevClass(r.severity)}">${escapeHtml(r.severity||'-')}</span>`])}
      </tbody></table></div>
      <p class="text-muted">Heatmap simplifiée: sévérité couleur (critical/warning/info) sur les écarts.</p>
    </div>

    <div class="card" style="margin-bottom:16px;"><h2>Comparaison aux standards disponibles</h2>
      <div class="table-responsive"><table class="table"><thead><tr><th>Standard</th><th>Devise</th><th>Comparable</th><th>Écart total</th><th>%</th><th>Raison</th></tr></thead><tbody>
      ${tableRows(d.standards_summary||[], [r=>escapeHtml(r.name||('Standard #'+r.standard_id)), r=>escapeHtml(r.currency_code||'-'), r=>r.is_comparable===true?'Oui':r.is_comparable===false?'Non':'N/A', r=>fmtMoney(r.total?.delta_amount), r=>r.total?.delta_percent??'', r=>escapeHtml(r.incomparability_reason||'-')])}
      </tbody></table></div></div>
    `}`; bind(); }
  return { async render(route){ container=document.createElement('div'); container.className='page chiffrage-analytics-page'; const pid = route?.params?.projectId || route?.query?.projectId; render(); if(pid) await load(Number(pid)); return container; }, unmount(){ container=null; } };
}
