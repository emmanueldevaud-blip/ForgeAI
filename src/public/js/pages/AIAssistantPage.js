import { authStore } from '../stores/auth.js';
import { sendAIMessage, listAIConversations, getAIConversation, getAIOptions, deleteAIConversation } from '../services/aiApi.js';
import { getDevelopmentStatus, commitDevelopment, deployDevelopment } from '../services/developmentApi.js';
import { ConfirmDialog } from '../components/ConfirmDialog.js';
import { confirmModal } from '../components/Modal.js';
import { toast } from '../components/Toast.js';

function formatTime(dateStr) {
  if (!dateStr) return '';
  const d = new Date(dateStr);
  return d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

const TASK_STATUS_LABELS = {
  pending: 'En attente',
  analyzing: 'Analyse...',
  planning: 'Planification...',
  developing: 'Exécution...',
  testing: 'Tests...',
  fixing: 'Correction...',
  ready_for_review: 'Vérification...',
  committed: 'Commit créé',
  pushed: 'Push effectué',
  deployed: 'Déployé',
  failed: 'Échec',
  cancelled: 'Annulé',
};

const TASK_STATUS_CLASSES = {
  failed: 'is-danger',
  cancelled: 'is-muted',
  ready_for_review: 'is-success',
  committed: 'is-success',
  pushed: 'is-success',
  deployed: 'is-success',
  analyzing: 'is-running',
  planning: 'is-running',
  developing: 'is-running',
  testing: 'is-running',
  fixing: 'is-running',
};

const ACTIVE_TASK_STATUSES = ['pending', 'analyzing', 'planning', 'developing', 'testing', 'fixing'];

const MODES = {
  assistant: {
    title: '🤖 Assistant IA',
    placeholder: 'Posez votre question...',
  },
  development: {
    title: '🛠 Développement',
    placeholder: 'Décrivez la demande de développement...',
  },
};

// Libellés des modules de conversation affichés dans la liste de gauche.
const MODULE_LABELS = {
  coach: 'Coach & Analyses',
  development: 'Développement',
  maintenance: 'Maintenance',
  sport: 'Sport',
};

export class AIAssistantPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.conversations = [];
    this.isSending = false;
    this.isActionRunning = false;
    this.mode = 'assistant';
    this.modes = {
      assistant: { conversationId: null, messages: [] },
      development: { conversationId: null, messages: [] },
    };
    this.devStatus = null;
    this.devAgentEnabled = null;
    this._devPollTimer = null;
    this.canDevelop = false;
    this.canCommit = false;
    this.canDeploy = false;
    this.confirmDialog = null;

    // Agent/LLM selection
    this.agents = ['Automatique', 'Assistant général'];
    this.llmProviders = [];
    this.selectedAgent = 'Automatique';
    this.selectedLLMProvider = 'Automatique';
    this.selectedLLMModel = 'Automatique';

    // Actual usage display
    this.actualAgent = null;
    this.actualProvider = null;
    this.actualModel = null;
    this.fallbackInfo = null;
    this.requestedAgent = null;
    this.requestedProvider = null;
    this.requestedModel = null;
  }

  async initialize() {}

  async loadData(options = {}) {
    await this._loadConversations();
    await this._loadAIOptions();
    this._renderConversationList();
    if (options.module === 'coach') {
      await this._openCoachConversation();
    }
    // La page peut être revenue en mode développement : si une tâche tourne
    // encore côté serveur, on reprend le suivi en direct.
    if (this.mode === 'development' && this.canDevelop) {
      await this._refreshDevStatus();
      if (this._devIsRunning(this.devStatus)) this._startDevPolling();
    }
  }

  async _loadAIOptions() {
    try {
      const r = await getAIOptions();
      this.agents = r.agents || ['Automatique', 'Assistant général'];
      this.llmProviders = r.llm_providers || [];
      // Ensure "Automatique" is first
      if (!this.agents.includes('Automatique')) {
        this.agents.unshift('Automatique');
      }
      // Set defaults
      this.selectedAgent = 'Automatique';
      this.selectedLLMProvider = 'Automatique';
      this.selectedLLMModel = 'Automatique';

      // Masquer le mode développement si l'agent n'est pas actif côté serveur
      if ('development_agent_enabled' in r) {
        this.devAgentEnabled = !!r.development_agent_enabled;
        this.canDevelop = authStore.hasPermission('development.execute') && this.devAgentEnabled;
        const devBtn = this.element?.querySelector('.ai-mode-btn[data-mode="development"]');
        if (devBtn) devBtn.hidden = !this.canDevelop;
        if (this.element && !this.canDevelop && this.mode === 'development') this._setMode('assistant');
      }

      // Re-render selectors if they exist
      const selectorsWrapper = this.element?.querySelector('.ai-config-section-wrapper');
      if (selectorsWrapper) {
        selectorsWrapper.innerHTML = this._renderAgentLLMSelectors();
        this._bindSelectorEvents();
        this._bindConfigToggle();
      }
    } catch (e) {
      console.error('Erreur chargement options IA:', e);
    }
  }

  _state() {
    return this.modes[this.mode];
  }

  async _loadConversations() {
    try {
      const r = await listAIConversations({});
      this.conversations = r.items || [];
    } catch (e) { this.conversations = []; }
  }

  _visibleConversations() {
    return this.conversations.filter((c) =>
      this.mode === 'development' ? c.module === 'development' : c.module !== 'development'
    );
  }

  _renderConversationList() {
    if (!this.element) return;
    const list = this.element.querySelector('[data-conversations]');
    if (!list) return;

    const items = this._visibleConversations();
    if (items.length === 0) {
      list.innerHTML = '<p class="empty-message">Aucune conversation</p>';
      return;
    }

    const currentId = this._state().conversationId;
    list.innerHTML = items.map(c => `
      <div class="conversation-item ${c.id === currentId ? 'conversation-item--active' : ''}" data-conv-id="${c.id}">
        <div class="conversation-content">
          <div class="conversation-title">${escapeHtml(c.title || 'Sans titre')}</div>
          <div class="conversation-meta">${MODULE_LABELS[c.module] || c.module || ''} - ${formatTime(c.created_at)}</div>
        </div>
        <div class="conversation-delete-btn" data-conv-id="${c.id}" title="Supprimer">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
          </svg>
        </div>
      </div>
    `).join('');

    list.querySelectorAll('.conversation-item').forEach(el => {
      const content = el.querySelector('.conversation-content');
      const deleteBtn = el.querySelector('.conversation-delete-btn');
      const convId = parseInt(el.dataset.convId);

      // Click to load conversation
      content?.addEventListener('click', () => this._loadConversation(convId));

      // Swipe to delete
      let startX = 0;
      let currentX = 0;
      let isSwiping = false;

      el.addEventListener('touchstart', (e) => {
        startX = e.touches[0].clientX;
        isSwiping = true;
      }, { passive: true });

      el.addEventListener('touchmove', (e) => {
        if (!isSwiping) return;
        currentX = e.touches[0].clientX;
        const deltaX = startX - currentX;
        if (deltaX > 0 && deltaX < 100) {
          e.preventDefault();
          // On déplace le contenu (et non la ligne entière) pour découvrir
          // le bouton de suppression sans décaler toute la rangée.
          content.style.transform = `translateX(-${deltaX}px)`;
        }
      }, { passive: false });

      el.addEventListener('touchend', () => {
        if (!isSwiping) return;
        isSwiping = false;
        const deltaX = startX - currentX;
        if (deltaX > 60) {
          // Swipe threshold reached - show delete button
          content.style.transform = 'translateX(-80px)';
          el.classList.add('swipe-open');
        } else {
          // Swipe cancelled - reset
          content.style.transform = '';
          el.classList.remove('swipe-open');
        }
      });

      // Delete button click
      deleteBtn?.addEventListener('click', (e) => {
        e.stopPropagation();
        this._deleteConversation(convId);
      });
    });
  }

  async _loadConversation(id) {
    try {
      const r = await getAIConversation(id);
      const state = this._state();
      state.conversationId = id;
      state.messages = r.messages || [];
      this._renderMessages();
      this._renderConversationList();
      // Restore focus to input after loading conversation
      setTimeout(() => {
        const input = this.element?.querySelector('[data-ai-input]');
        if (input) input.focus();
      }, 0);
    } catch (e) {
      console.error('Erreur chargement conversation:', e);
    }
  }

  async _openCoachConversation() {
    if (this.mode !== 'assistant') {
      this._setMode('assistant');
    }
    const coachConversation = this.conversations.find((c) => c.module === 'coach');
    if (coachConversation) {
      await this._loadConversation(coachConversation.id);
    }
  }

  _welcomeHtml() {
    if (this.mode === 'development') {
      return `
        <div class="ai-welcome">
          <div class="ai-welcome-icon">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
              <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>
            </svg>
          </div>
          <h3>Agent Développement</h3>
        </div>
      `;
    }

    return `
      <div class="ai-welcome">
        <div class="ai-welcome-icon">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M12 2a7 7 0 0 1 7 7c0 2.38-1.19 4.47-3 5.74V17a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2v-2.26C6.19 13.47 5 11.38 5 9a7 7 0 0 1 7-7z"/>
            <path d="M10 21v1a2 2 0 0 0 4 0v-1"/>
            <circle cx="10" cy="9" r="1" fill="currentColor"/>
            <circle cx="14" cy="9" r="1" fill="currentColor"/>
          </svg>
        </div>
        <h3>Assistant IA ForgeAI</h3>
      </div>
    `;
  }

  _renderMessages() {
    if (!this.element) return;
    const container = this.element.querySelector('[data-messages]');
    if (!container) return;

    const state = this._state();

    if (state.messages.length === 0) {
      container.innerHTML = this._welcomeHtml();
      container.querySelectorAll('.ai-suggestion-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          const input = this.element.querySelector('[data-ai-input]');
          if (input) {
            input.value = btn.dataset.suggestion;
            this._sendMessage();
          }
        });
      });
      return;
    }

    container.innerHTML = state.messages.map(m => {
      // Messages publiés automatiquement par le coach (analyses, conseils).
      const isCoach = m.role !== 'user' && m.model === 'coach';
      const badge = isCoach
        ? '<div class="ai-message-model"><span class="ai-message-agent">🏃 Coach sportif</span></div>'
        : (m.model || m.actual_model ? `
            <div class="ai-message-model" title="Modèle utilisé pour cette réponse">
              ${m.actual_agent ? `<span class="ai-message-agent">${escapeHtml(m.actual_agent)}</span> · ` : ''}
              🧠 ${escapeHtml(m.actual_model || m.model)}
            </div>
          ` : '');
      return `
      <div class="ai-message ai-message--${m.role}">
        <div class="ai-message-avatar">
          ${m.role === 'user' ? '👤' : isCoach ? '🏃' : '🤖'}
        </div>
        <div class="ai-message-content">
          <div class="ai-message-text">${escapeHtml(m.content)}</div>
          ${badge}
          <div class="ai-message-time">${formatTime(m.created_at)}</div>
        </div>
      </div>
    `;
    }).join('');

    container.scrollTop = container.scrollHeight;
    this._updateModelBadge();
  }

  _updateModelBadge() {
    const badge = this.element?.querySelector('[data-model-badge]');
    if (!badge) return;
    const messages = this._state().messages;
    let lastModel = null;
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'assistant' && messages[i].model) {
        lastModel = messages[i].model;
        break;
      }
    }
    badge.hidden = !lastModel;
    badge.textContent = lastModel || '';
    badge.title = lastModel ? `Modèle actuellement utilisé : ${lastModel}` : '';
  }

  async _sendMessage() {
    if (this.isSending) return;

    const input = this.element.querySelector('[data-ai-input]');
    if (!input) return;

    const message = input.value.trim();
    if (!message) return;

    const state = this._state();
    this.isSending = true;
    input.value = '';

    const sendBtn = this.element.querySelector('[data-action="send"]');
    if (sendBtn) sendBtn.disabled = true;

    state.messages.push({ role: 'user', content: message, created_at: new Date().toISOString() });
    this._renderMessages();

    const placeholder = {
      role: 'assistant',
      content: this.mode === 'development'
        ? '🚀 Agent Développement : démarrage…'
        : 'Réflexion en cours...',
      created_at: new Date().toISOString(),
    };
    state.messages.push(placeholder);
    this._renderMessages();

    // En mode développement : on suit l'avancement réel de l'agent
    // (statut + dernières étapes) plutôt que d'afficher un message figé.
    if (this.mode === 'development') this._startDevPolling(placeholder);
    else this._stopDevPolling();

    try {
      const payload = {
        message,
        conversation_id: state.conversationId,
        agent: this.mode === 'assistant' ? this.selectedAgent : undefined,
        llm_provider: this.mode === 'assistant' && this.selectedLLMProvider !== 'Automatique' ? this.selectedLLMProvider : undefined,
        llm_model: this.mode === 'assistant' && this.selectedLLMModel !== 'Automatique' ? this.selectedLLMModel : undefined,
      };
      if (this.mode === 'development') payload.module = 'development';

      const r = await sendAIMessage(payload);

      state.messages.pop();
      state.messages.push({
        role: 'assistant',
        content: r.response,
        model: r.model || null,
        actual_agent: r.actual_agent,
        actual_provider: r.actual_provider,
        actual_model: r.actual_model,
        created_at: new Date().toISOString(),
      });

      // Update actual usage display
      if (this.mode === 'assistant') {
        this.actualAgent = r.actual_agent || 'Assistant général';
        this.actualProvider = r.actual_provider;
        this.actualModel = r.actual_model;
        this.fallbackInfo = r.fallback_info;
        this.requestedAgent = r.requested_agent;
        this.requestedProvider = r.requested_provider;
        this.requestedModel = r.requested_model;
        this._updateCurrentUsageDisplay();
      }

      state.conversationId = r.conversation_id;
      await this._loadConversations();
      if (this.mode === 'development') await this._refreshDevStatus();
    } catch (e) {
      state.messages.pop();
      state.messages.push({
        role: 'assistant',
        content: this._errorText(e, 'Désolé, une erreur est survenue. Veuillez réessayer.'),
        created_at: new Date().toISOString(),
      });
    }

    this._stopDevPolling();

    this._renderMessages();
    this._renderConversationList();
    this.isSending = false;
    if (sendBtn) sendBtn.disabled = false;
  }

  // ------------------------------------------------------------------ #
  // Sélecteur de mode
  // ------------------------------------------------------------------ #

  _setMode(mode) {
    if (!MODES[mode] || mode === this.mode) return;
    if (mode === 'development' && !this.canDevelop) return;

    this.mode = mode;

    // Update mode buttons
    this.element.querySelectorAll('.ai-mode-btn').forEach((btn) => {
      const active = btn.dataset.mode === mode;
      btn.classList.toggle('ai-mode-btn--active', active);
      btn.setAttribute('aria-selected', String(active));
    });

    // Update input placeholder
    const input = this.element.querySelector('[data-ai-input]');
    if (input) input.placeholder = MODES[mode].placeholder;

    // Show/hide dev actions
    const devActions = this.element.querySelector('.ai-dev-actions');
    if (devActions) {
      devActions.hidden = !(mode === 'development' && (this.canCommit || this.canDeploy));
    }

    // Re-render selectors area
    const selectorsWrapper = this.element.querySelector('.ai-config-section-wrapper');
    if (selectorsWrapper) {
      selectorsWrapper.innerHTML = this._renderAgentLLMSelectors();
      this._bindSelectorEvents();
      this._bindConfigToggle();
    }

    // Update conversation list and messages for the new mode
    this._renderConversationList();
    this._renderMessages();

    // Suivi en direct : on (re)démarre le polling en entrant en mode
    // développement (reprise après fermeture/rafraîchissement de la page),
    // il s'arrête tout seul quand plus rien n'est en cours.
    if (mode === 'development') {
      this._refreshDevStatus().then(() => {
        if (this.mode === 'development') this._startDevPolling();
      });
    } else {
      this._stopDevPolling();
    }
  }

  _updateCurrentUsageDisplay() {
    const usageContainer = this.element?.querySelector('.ai-current-usage');

    if (!usageContainer) return;

    // Update agent/llm values
    const agentValueEl = usageContainer.querySelector('[data-current-agent]');
    const llmValueEl = usageContainer.querySelector('[data-current-llm]');
    const fallbackEl = usageContainer.querySelector('.ai-current-usage-fallback');

    if (agentValueEl) agentValueEl.textContent = this.actualAgent || '—';
    if (llmValueEl) llmValueEl.textContent = (this.actualProvider && this.actualModel) ? `${this.actualProvider} / ${this.actualModel}` : '—';

    // Handle fallback
    if (fallbackEl) {
      if (this.fallbackInfo) {
        if (this.fallbackInfo.startsWith('⏳') || this.fallbackInfo.startsWith('↪')) {
          fallbackEl.innerHTML = `<span class="ai-fallback-indicator">${escapeHtml(this.fallbackInfo)}</span>`;
        } else {
          fallbackEl.textContent = `ℹ️ ${this.fallbackInfo}`;
        }
        fallbackEl.style.display = 'block';
      } else {
        fallbackEl.style.display = 'none';
      }
    } else if (this.fallbackInfo) {
      const fbDiv = document.createElement('div');
      fbDiv.className = 'ai-current-usage-fallback';
      if (this.fallbackInfo.startsWith('⏳') || this.fallbackInfo.startsWith('↪')) {
        fbDiv.innerHTML = `<span class="ai-fallback-indicator">${escapeHtml(this.fallbackInfo)}</span>`;
      } else {
        fbDiv.textContent = `ℹ️ ${this.fallbackInfo}`;
      }
      usageContainer.appendChild(fbDiv);
    }
  }

  // ------------------------------------------------------------------ #
  // État Git + tâche de développement
  // ------------------------------------------------------------------ #

  async _refreshDevStatus() {
    try {
      this.devStatus = await getDevelopmentStatus();
    } catch (e) {
      this.devStatus = { unavailable: true, error: this._errorText(e) };
    }
    this._renderDevStatus();
  }

  _renderDevStatus() {
    if (!this.element) return;
    const box = this.element.querySelector('[data-dev-status]');
    if (!box) return;

    const visible = this.mode === 'development' && this.canDevelop;
    box.hidden = !visible;
    if (!visible) {
      box.innerHTML = '';
      return;
    }

    const s = this.devStatus;
    if (!s) {
      box.innerHTML = '<span class="ai-status-muted">Chargement du statut...</span>';
      return;
    }

    if (s.unavailable) {
      box.innerHTML = `<span class="ai-status-muted" title="${escapeHtml(s.error || '')}">Statut indisponible</span>`;
      return;
    }

    const git = s.git || {};
    let html = '';

    if (git.error) {
      html += `
        <div class="ai-status-item">
          <span class="ai-status-label">Git</span>
          <span class="ai-status-muted" title="${escapeHtml(git.error)}">Indisponible dans cet environnement</span>
        </div>`;
    } else {
      const count = (git.modified || []).length + (git.added || []).length
        + (git.deleted || []).length + (git.untracked || []).length;
      html += `
        <div class="ai-status-item"><span class="ai-status-label">Git</span></div>
        <div class="ai-status-item"><span class="ai-status-label">Branche</span> ${escapeHtml(git.branch || '—')}</div>
        <div class="ai-status-item"><span class="ai-status-label">Modifications</span> ${count === 0 ? 'Aucune' : `${count} fichier${count > 1 ? 's' : ''} modifié${count > 1 ? 's' : ''}`}</div>
        <div class="ai-status-item"><span class="ai-status-label">Commit</span> ${git.clean ? 'À jour' : 'Non effectué'}</div>`;
    }

    if (s.task) {
      const t = s.task;
      const label = TASK_STATUS_LABELS[t.status] || t.status;
      const cls = TASK_STATUS_CLASSES[t.status] || 'is-pending';
      html += `
        <div class="ai-status-item ai-status-task">
          <span class="ai-status-label">🛠 Développement</span>
          <span class="ai-status-badge ${cls}">${escapeHtml(label)}</span>
          <span class="ai-status-title" title="${escapeHtml(t.title || '')}">${escapeHtml(t.title || '')}</span>
        </div>`;
    }

    // Étapes en direct tant que l'exécution tourne (visible même après
    // fermeture/rafraîchissement de la page : les steps sont persistés).
    const exec = s.execution;
    if (exec && (exec.status === 'running' || exec.status === 'pending')) {
      const recent = (exec.steps || [])
        .map((st) => this._devStepText(st))
        .filter(Boolean)
        .slice(-3);
      if (recent.length) {
        html += `<div class="ai-dev-live">${recent
          .map((l) => `<div class="ai-dev-live-line">${escapeHtml(l)}</div>`)
          .join('')}</div>`;
      }
    }

    box.innerHTML = html;
  }

  // ------------------------------------------------------------------ #
  // Avancement en direct de l'Agent Développement
  // ------------------------------------------------------------------ #

  // Démarre le polling du statut de développement.
  // - avec `placeholder` (message en cours d'envoi) : met à jour le texte du
  //   message en direct jusqu'à la réponse, puis l'envoi arrête le polling ;
  // - sans placeholder (retour sur la page / changement de mode) : affiche les
  //   étapes dans le panneau de statut et s'arrête seul quand plus rien ne tourne.
  _startDevPolling(placeholder = null) {
    this._stopDevPolling();
    const tick = async () => {
      try {
        const s = await getDevelopmentStatus();
        this.devStatus = s;
        this._renderDevStatus();
        if (placeholder) {
          const text = this._devProgressText(s);
          if (text && placeholder.content !== text) {
            placeholder.content = text;
            this._renderMessages();
          }
        } else if (!this._devIsRunning(s)) {
          this._stopDevPolling();
        }
      } catch (e) {
        // Statut momentanément indisponible : on conserve l'état courant.
      }
    };
    this._devPollTimer = setInterval(tick, 2500);
    tick();
  }

  _stopDevPolling() {
    if (this._devPollTimer) {
      clearInterval(this._devPollTimer);
      this._devPollTimer = null;
    }
  }

  _devIsRunning(status) {
    if (!status || status.unavailable) return false;
    const exec = status.execution;
    if (exec && (exec.status === 'running' || exec.status === 'pending')) return true;
    const task = status.task;
    return !!task && ACTIVE_TASK_STATUSES.includes(task.status);
  }

  _devProgressText(status) {
    if (!status || status.unavailable) return null;
    const task = status.task;
    const exec = status.execution;
    const taskLabel = task ? (TASK_STATUS_LABELS[task.status] || task.status) : 'Analyse…';
    const lines = [`🛠 Agent Développement — ${taskLabel}`];

    const steps = (exec && exec.steps) || [];
    const recent = steps
      .slice(-3)
      .map((s) => this._devStepText(s))
      .filter(Boolean);
    for (const line of recent) lines.push(line);

    if (exec && exec.step_count > 1) lines.push(`Étape ${exec.step_count}`);
    return lines.join('\n');
  }

  _devStepText(step) {
    if (!step) return null;
    switch (step.phase) {
      case 'observe':
        return '👁 Observation du dépôt…';
      case 'timeout':
        return '⏳ Délai dépassé';
      case 'budget':
        return '⛔ Budget d\'étapes épuisé';
      case 'tool_call': {
        const mark = step.ok === false ? '✗' : '✓';
        const args = step.args ? ` — ${step.args}` : '';
        const err = step.error ? ` (${String(step.error).slice(0, 120)})` : '';
        return `🔧 ${mark} ${step.tool || 'outil'}${args}${err}`;
      }
      default:
        if (step.summary) return String(step.summary).slice(0, 200);
        if (step.type) return `Décision : ${step.type}`;
        return null;
    }
  }

  // ------------------------------------------------------------------ #
  // Actions : Commit / Déployer
  // ------------------------------------------------------------------ #

  _errorText(error, fallback = 'Erreur inconnue') {
    const detail = error?.data?.detail;
    if (typeof detail === 'string' && detail) return detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => d?.msg || JSON.stringify(d)).join(' — ');
    }
    return error?.message || fallback;
  }

  _setActionStatus(text, kind = '') {
    const el = this.element?.querySelector('[data-action-status]');
    if (!el) return;
    el.textContent = text;
    el.className = `ai-action-status${kind ? ` ai-action-status--${kind}` : ''}`;
  }

  _setActionBusy(kind, busy) {
    const btn = this.element?.querySelector(`[data-action="${kind}"]`);
    if (btn) btn.disabled = busy;
    this.isActionRunning = busy;
  }

  _commitMessage() {
    const task = this.devStatus?.task;
    const base = task?.title || 'Mise à jour via Assistant IA';
    return base.length > 72 ? `${base.slice(0, 72)}…` : base;
  }

  _pendingFiles() {
    const git = this.devStatus?.git;
    if (!git || git.error) return null;
    return [
      ...(git.modified || []),
      ...(git.added || []),
      ...(git.deleted || []),
      ...(git.untracked || []),
    ];
  }

  async _handleCommit() {
    if (!this.canCommit || this.isActionRunning) return;
    if (!this.devStatus) await this._refreshDevStatus();

    const message = this._commitMessage();
    const files = this._pendingFiles();
    let text = `Créer un commit avec les modifications actuelles ?\n\nMessage : ${message}`;
    if (files === null) {
      text += '\n\nFichiers : indisponibles (Git non disponible dans cet environnement).';
    } else if (files.length === 0) {
      text += '\n\nAucune modification détectée.';
    } else {
      const shown = files.slice(0, 15).map((f) => `• ${f}`).join('\n');
      text += `\n\nFichiers (${files.length}) :\n${shown}${files.length > 15 ? '\n…' : ''}`;
    }

    this.confirmDialog?.destroy();
    this.confirmDialog = new ConfirmDialog({
      onConfirm: () => this._doCommit(message),
    });
    this.confirmDialog.open({
      title: 'Créer un commit',
      message: text,
      confirmText: 'Confirmer le commit',
      cancelText: 'Annuler',
      variant: 'primary',
    });
  }

  async _doCommit(message) {
    this._setActionBusy('commit', true);
    this._setActionStatus('Commit en cours...', 'muted');
    try {
      const r = await commitDevelopment({ message, confirmed: true });
      const short = typeof r?.commit_hash === 'string' ? r.commit_hash.slice(0, 7) : '';
      this._setActionStatus(short ? `✓ Commit créé (${short})` : '✓ Commit créé', 'success');
      await this._refreshDevStatus();
    } catch (e) {
      this._setActionStatus(`✗ ${this._errorText(e)}`, 'error');
    } finally {
      this._setActionBusy('commit', false);
    }
  }

  async _handleDeploy() {
    if (!this.canDeploy || this.isActionRunning) return;

    this.confirmDialog?.destroy();
    this.confirmDialog = new ConfirmDialog({
      onConfirm: () => this._doDeploy(),
    });
    this.confirmDialog.open({
      title: '⚠️ Déploiement',
      message: 'Vous êtes sur le point de déployer la version actuelle.\nCette opération agit sur la production.',
      confirmText: 'Confirmer le déploiement',
      cancelText: 'Annuler',
      variant: 'danger',
    });
  }

  async _doDeploy() {
    this._setActionBusy('deploy', true);
    this._setActionStatus('Déploiement en cours...', 'muted');
    try {
      await deployDevelopment({ confirmed: true });
      this._setActionStatus('✓ Déploiement terminé', 'success');
      await this._refreshDevStatus();
    } catch (e) {
      this._setActionStatus(`✗ ${this._errorText(e)}`, 'error');
    } finally {
      this._setActionBusy('deploy', false);
    }
  }

  // ------------------------------------------------------------------ #
  // Rendu
  // ------------------------------------------------------------------ #

render() {
    this.canDevelop = authStore.hasPermission('development.execute') && this.devAgentEnabled !== false;
    this.canCommit = authStore.hasPermission('development.commit');
    this.canDeploy = authStore.hasPermission('development.deploy');

    this.element = document.createElement('div');
    this.element.className = 'page-content ai-page';
    this.element.innerHTML = `
      <div class="ai-layout">
        <div class="ai-sidebar">
          <div class="ai-sidebar-header">
            <h3>Conversations</h3>
            <button class="btn btn-primary btn-sm" data-action="new-chat">+ Nouvelle</button>
          </div>
          <div class="ai-conversations-list" data-conversations></div>
        </div>
        <div class="ai-main">
          <header class="ai-header">
            <div class="ai-header-main">
              <h1 class="ai-title">🤖 Assistant IA</h1>
              <div class="ai-mode-switch" role="tablist" aria-label="Mode de l'assistant">
                <button type="button" class="ai-mode-btn ${this.mode === 'assistant' ? 'ai-mode-btn--active' : ''}" role="tab" aria-selected="${this.mode === 'assistant'}" data-mode="assistant">Assistant</button>
                <button type="button" class="ai-mode-btn ${this.mode === 'development' ? 'ai-mode-btn--active' : ''}" role="tab" aria-selected="${this.mode === 'development'}" data-mode="development" ${this.canDevelop ? '' : 'hidden'}>Développement</button>
              </div>
            </div>
          </header>

          <section class="ai-config-section-wrapper">
            ${this._renderAgentLLMSelectors()}
          </section>

          <div class="ai-dev-actions" ${this.mode === 'development' && (this.canCommit || this.canDeploy) ? '' : 'hidden'}>
            ${this.canCommit ? '<button type="button" class="btn btn-secondary" data-action="commit">💾 Commit</button>' : ''}
            ${this.canDeploy ? '<button type="button" class="btn btn-danger" data-action="deploy">🚀 Déployer</button>' : ''}
          </div>

          <div class="ai-dev-status" data-dev-status ${this.mode === 'development' && this.canDevelop ? '' : 'hidden'}></div>

          <section class="ai-conversation-section">
            <div class="ai-messages" data-messages></div>
          </section>

          <footer class="ai-input-footer">
            <div class="ai-input-area">
              <textarea class="ai-input" data-ai-input placeholder="${MODES[this.mode].placeholder}" rows="1"></textarea>
              <button type="button" class="btn btn-primary ai-send-btn" data-action="send" aria-label="Envoyer">Envoyer</button>
            </div>
          </footer>
        </div>
      </div>
    `;

    this.element.querySelector('[data-action="new-chat"]')?.addEventListener('click', () => {
      const state = this._state();
      state.conversationId = null;
      state.messages = [];
      this._renderMessages();
      this._renderConversationList();
      setTimeout(() => {
        const input = this.element?.querySelector('[data-ai-input]');
        if (input) input.focus();
      }, 0);
    });

    this.element.querySelector('[data-action="send"]')?.addEventListener('click', () => this._sendMessage());
    this.element.querySelector('[data-action="commit"]')?.addEventListener('click', () => this._handleCommit());
    this.element.querySelector('[data-action="deploy"]')?.addEventListener('click', () => this._handleDeploy());

    this.element.querySelectorAll('.ai-mode-btn').forEach((btn) => {
      btn.addEventListener('click', () => this._setMode(btn.dataset.mode));
    });

    if (this.mode === 'assistant') {
      this._bindSelectorEvents();
      this._bindConfigToggle();
    }

    const input = this.element.querySelector('[data-ai-input]');
    if (input) {
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          this._sendMessage();
        }
      });
      // Auto-resize textarea
      input.addEventListener('input', () => {
        input.style.height = 'auto';
        input.style.height = Math.min(input.scrollHeight, 150) + 'px';
      });
    }

    return this.element;
  }

  _renderAgentLLMSelectors() {
    const agentOptions = this.agents.map(a => `<option value="${escapeHtml(a)}">${escapeHtml(a)}</option>`).join('');
    const llmOptions = this.llmProviders.map(p => `<option value="${escapeHtml(p.provider)}|${escapeHtml(p.model)}">${escapeHtml(p.display_name)}</option>`).join('');

    return `
      <div class="ai-config-details">
        <button type="button" class="ai-config-summary" data-config-toggle aria-expanded="false">Configuration <span aria-hidden="true">⌄</span></button>
        <div class="ai-config-section ai-config-panel" data-config-panel hidden>
          <div class="ai-config-grid">
            <div class="ai-config-field">
              <label class="ai-config-label">Agent</label>
              <select class="ai-config-select" data-selector="agent">
                ${this.agents.map(a => `<option value="${escapeHtml(a)}" ${a === this.selectedAgent ? 'selected' : ''}>${escapeHtml(a)}</option>`).join('')}
              </select>
            </div>
            <div class="ai-config-field">
              <label class="ai-config-label">LLM</label>
              <select class="ai-config-select" data-selector="llm">
                <option value="auto|auto" ${this.selectedLLMProvider === 'Automatique' ? 'selected' : ''}>Automatique</option>
                ${this.llmProviders.map(p => `<option value="${escapeHtml(p.provider)}|${escapeHtml(p.model)}" ${p.provider === this.selectedLLMProvider && p.model === this.selectedLLMModel ? 'selected' : ''}>${escapeHtml(p.display_name)}</option>`).join('')}
              </select>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  _bindSelectorEvents() {
    const agentSelect = this.element.querySelector('[data-selector="agent"]');
    const llmSelect = this.element.querySelector('[data-selector="llm"]');

    if (agentSelect) {
      agentSelect.value = this.selectedAgent;
      agentSelect.addEventListener('change', (e) => {
        this.selectedAgent = e.target.value;
      });
    }

    if (llmSelect) {
      llmSelect.value = 'auto|auto';
      llmSelect.addEventListener('change', (e) => {
        const [provider, model] = e.target.value.split('|');
        this.selectedLLMProvider = provider;
        this.selectedLLMModel = model;
      });
    }
  }

  _bindConfigToggle() {
    const toggle = this.element?.querySelector('[data-config-toggle]');
    const panel = this.element?.querySelector('[data-config-panel]');
    if (!toggle || !panel || toggle.dataset.bound === 'true') return;
    toggle.dataset.bound = 'true';
    toggle.addEventListener('click', () => {
      const expanded = toggle.getAttribute('aria-expanded') === 'true';
      toggle.setAttribute('aria-expanded', String(!expanded));
      panel.hidden = expanded;
      toggle.classList.toggle('is-open', !expanded);
    });
  }

  async _deleteConversation(convId) {
    const ok = await confirmModal({
      title: 'Supprimer la conversation',
      message: 'Supprimer cette conversation ?',
      confirmLabel: 'Supprimer',
      cancelLabel: 'Annuler',
      danger: true,
    });
    if (!ok) return;
    try {
      await deleteAIConversation(convId);
      // Reload conversations
      await this._loadConversations();
      this._renderConversationList();
      // If deleted conversation was active, clear messages
      const state = this._state();
      if (state.conversationId === convId) {
        state.conversationId = null;
        state.messages = [];
        this._renderMessages();
      }
    } catch (e) {
      console.error('Erreur suppression conversation:', e);
      toast.show('Erreur lors de la suppression', 'error');
    }
  }

  destroy() {
    this._stopDevPolling();
    this.confirmDialog?.destroy();
    this.confirmDialog = null;
    if (this.element) this.element.remove();
    this.element = null;
  }
}

export function createAIAssistantPage(router) { return new AIAssistantPage(router); }
