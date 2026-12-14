import { ApiClient } from '../services/api.js';

const api = new ApiClient('');

export function createAdminInboxPage() {
  let container = null;
  let state = {
    loading: false,
    scanning: false,
    rules: [],
    runs: [],
    handlers: [],
    error: null,
    notice: null,
  };

  function esc(s) {
    return String(s ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
  }

  function fmtDate(v) {
    if (!v) return '-';
    try { return new Date(v).toLocaleString('fr-FR'); } catch { return String(v); }
  }

  function badge(status) {
    const map = { success: 'active', error: 'cancelled', skipped: 'pending', running: 'draft' };
    const cls = map[status] || 'draft';
    return `<span class="status-badge ${cls}">${esc(status || '-')}</span>`;
  }

  async function load() {
    state.loading = true;
    state.error = null;
    render();
    try {
      const [rulesRes, runsRes] = await Promise.all([
        api.request('/inbox/rules'),
        api.request('/inbox/runs?limit=30'),
      ]);
      state.rules = rulesRes.items || [];
      state.handlers = rulesRes.handlers || [];
      state.runs = runsRes.items || [];
    } catch (e) {
      state.error = e?.message || 'Erreur de chargement';
    } finally {
      state.loading = false;
      render();
    }
  }

  async function scanNow(ruleId = null) {
    state.scanning = true;
    state.notice = null;
    state.error = null;
    render();
    try {
      const qs = ruleId ? `?rule_id=${encodeURIComponent(ruleId)}` : '';
      const res = await api.request(`/inbox/scan${qs}`, { method: 'POST' });
      state.notice = `Scan terminé: ${res.processed || 0} traité(s), ${res.skipped || 0} ignoré(s), ${res.errors || 0} erreur(s).`;
      await load();
    } catch (e) {
      state.error = e?.message || 'Erreur scan';
      state.scanning = false;
      render();
    }
  }

  async function seedDefaults() {
    try {
      await api.request('/inbox/seed-defaults', { method: 'POST' });
      state.notice = 'Règles par défaut créées.';
      await load();
    } catch (e) {
      state.error = e?.message || 'Erreur création règles par défaut';
      render();
    }
  }

  async function toggleRule(rule) {
    try {
      await api.request(`/inbox/rules/${rule.id}`, { method: 'PUT', body: JSON.stringify({ enabled: !rule.enabled }) });
      await load();
    } catch (e) {
      state.error = e?.message || 'Erreur mise à jour règle';
      render();
    }
  }

  async function deleteRule(rule) {
    if (!confirm(`Supprimer la règle "${rule.name}" ?`)) return;
    try {
      await api.request(`/inbox/rules/${rule.id}`, { method: 'DELETE' });
      await load();
    } catch (e) {
      state.error = e?.message || 'Erreur suppression';
      render();
    }
  }

  function renderRules() {
    if (!state.rules.length) {
      return `<div class="empty-state" style="padding:16px;">Aucune règle. <button class="btn btn-sm btn-secondary" id="inbox-seed">Créer les règles Chiffrage par défaut</button></div>`;
    }
    return `
      <div class="table-wrapper" style="overflow:auto;">
        <table class="users-table">
          <thead><tr>
            <th>Nom</th><th>Module</th><th>Pattern fichier</th><th>Handler</th><th>Actif</th><th>Dernier run</th><th>Statut</th><th>Actions</th>
          </tr></thead>
          <tbody>
            ${state.rules.map(r => `
              <tr>
                <td>${esc(r.name)}</td>
                <td>${esc(r.module)}</td>
                <td><code>${esc(r.path_pattern)}</code></td>
                <td><code>${esc(r.handler_key)}</code></td>
                <td>${r.enabled ? 'Oui' : 'Non'}</td>
                <td>${esc(fmtDate(r.last_run_at))}</td>
                <td>${badge(r.last_status)} ${r.last_error ? `<div class="text-muted" style="font-size:12px;max-width:260px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(r.last_error)}">${esc(r.last_error)}</div>` : ''}</td>
                <td>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;">
                    <button class="btn btn-sm btn-secondary" data-action="scan-rule" data-id="${r.id}" ${state.scanning ? 'disabled' : ''}>Scanner</button>
                    <button class="btn btn-sm btn-secondary" data-action="toggle-rule" data-id="${r.id}">${r.enabled ? 'Désactiver' : 'Activer'}</button>
                    <button class="btn btn-sm btn-danger" data-action="delete-rule" data-id="${r.id}">Suppr.</button>
                  </div>
                </td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  }

  function renderRuns() {
    if (!state.runs.length) return '<div class="empty-state" style="padding:16px;">Aucune exécution.</div>';
    return `
      <div class="table-wrapper" style="overflow:auto;max-height:320px;">
        <table class="users-table">
          <thead><tr><th>Date</th><th>Fichier</th><th>Handler</th><th>Statut</th><th>Message</th></tr></thead>
          <tbody>
            ${state.runs.map(r => `
              <tr>
                <td>${esc(fmtDate(r.started_at))}</td>
                <td title="${esc(r.file_path)}">${esc(r.file_name || r.file_path)}</td>
                <td><code>${esc(r.handler_key)}</code></td>
                <td>${badge(r.status)}</td>
                <td style="max-width:420px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${esc(r.message || '')}">${esc(r.message || '-')}</td>
              </tr>`).join('')}
          </tbody>
        </table>
      </div>`;
  }

  function render() {
    if (!container) return;
    container.innerHTML = `
      <div class="admin-page-content">
        <div class="card" style="padding:16px;margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start;flex-wrap:wrap;">
            <div>
              <h2 style="margin:0 0 6px 0;">Inbox fichiers (import automatique)</h2>
              <div class="text-muted" style="font-size:13px;">
                Dépose des fichiers dans <code>data/inbox/&lt;module&gt;/</code> sur le serveur. ForgeAI scanne automatiquement et importe selon les règles.
              </div>
              <div class="text-muted" style="font-size:12px;margin-top:6px;">Handlers disponibles: ${state.handlers.map(h => `<code>${esc(h)}</code>`).join(' ') || '-'}</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-secondary" id="inbox-refresh" ${state.loading ? 'disabled' : ''}>Actualiser</button>
              <button class="btn btn-primary" id="inbox-scan" ${state.scanning ? 'disabled' : ''}>${state.scanning ? 'Scan...' : 'Scanner maintenant'}</button>
            </div>
          </div>
          ${state.notice ? `<div class="alert alert-success" style="margin-top:12px;">${esc(state.notice)}</div>` : ''}
          ${state.error ? `<div class="alert alert-danger" style="margin-top:12px;">${esc(state.error)}</div>` : ''}
        </div>

        <div class="card" style="padding:16px;margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
            <h3 style="margin:0;">Règles</h3>
            <button class="btn btn-sm btn-secondary" id="inbox-seed-top">Créer règles par défaut</button>
          </div>
          ${state.loading ? '<div class="empty-state">Chargement...</div>' : renderRules()}
        </div>

        <div class="card" style="padding:16px;">
          <h3 style="margin:0 0 10px 0;">Historique d'exécution</h3>
          ${state.loading ? '<div class="empty-state">Chargement...</div>' : renderRuns()}
        </div>
      </div>`;

    container.querySelector('#inbox-refresh')?.addEventListener('click', load);
    container.querySelector('#inbox-scan')?.addEventListener('click', () => scanNow());
    container.querySelector('#inbox-seed')?.addEventListener('click', seedDefaults);
    container.querySelector('#inbox-seed-top')?.addEventListener('click', seedDefaults);
    container.querySelectorAll('[data-action="scan-rule"]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.getAttribute('data-id'));
      if (id) scanNow(id);
    }));
    container.querySelectorAll('[data-action="toggle-rule"]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.getAttribute('data-id'));
      const rule = state.rules.find(r => r.id === id);
      if (rule) toggleRule(rule);
    }));
    container.querySelectorAll('[data-action="delete-rule"]').forEach(btn => btn.addEventListener('click', () => {
      const id = Number(btn.getAttribute('data-id'));
      const rule = state.rules.find(r => r.id === id);
      if (rule) deleteRule(rule);
    }));
  }

  return {
    async initialize() {},
    render() {
      container = document.createElement('div');
      container.className = 'admin-inbox-page';
      render();
      load();
      return container;
    },
    destroy() { container = null; },
  };
}
