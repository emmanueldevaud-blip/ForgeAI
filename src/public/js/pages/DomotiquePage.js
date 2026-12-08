import { authStore } from '../stores/auth.js';
import {
  advanceDomotiqueCycle,
  createDomotiqueCycle,
  getDomotiqueHistory,
  getDomotiqueStatus,
  listDomotiqueEvents,
  listDomotiqueProfiles,
  pauseDomotiqueCycle,
  sendDomotiqueManual,
  setDomotiqueOutputMode,
  startDomotiqueCycle,
  stopDomotiqueCycle,
} from '../services/domotiqueApi.js?v=2';
import { DomotiqueConfigPage } from './DomotiqueConfigPage.js?v=9';
import { renderErrorState } from '../components/DataState.js';
import { TABS, CYCLE_STATUS_LABELS, OUTPUT_ROLES, EXIT_CONDITION_LABELS, escapeHtml, num, parseUTCToLocale, relativeTime, duration } from './domotique/domotiqueShared.js?v=3';
import { lineChart, outputsChart } from './domotique/domotiqueCharts.js?v=4';
import { statusStrip, outputsStatusTable, phaseTarget, metricCard, metricMeta, chartCard, periodSelector, cycleCard, newCycleForm, profilePreview } from './domotique/domotiqueComponents.js?v=7';

const POLL_INTERVAL_MS = 30000;

export class DomotiquePage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.view = 'details';
    this.period = '1h';
    this.status = null;
    this.history = null;
    this.events = [];
    this.profiles = [];
    this.error = null;
    this.actionMessage = '';
    this.timer = null;
    this.configPage = null;
    this.configInitialized = false;
  }

  get canControl() {
    return authStore.hasPermission('domotique.control');
  }

  get canConfigure() {
    return authStore.hasPermission('domotique.configure');
  }

  async initialize() {
    await this._loadAll();
    this._startPolling();
  }

  async setView(view) {
    if (view === 'config' && this.canConfigure) {
      if (!this.configPage) this.configPage = new DomotiqueConfigPage(this.router);
      if (!this.configInitialized) {
        await this.configPage.initialize();
        this.configInitialized = true;
      }
    }
    const allowed = ['1h', '3h', '10h', '24h', '3d', '7d', 'cycle'];
    if (view === 'details' && !allowed.includes(this.period)) this.period = '1h';
    if (view === 'details') await this._loadHistory();
    this.view = view;
    this.actionMessage = '';
  }

  async _loadAll() {
    this.error = null;
    try {
      this.status = await getDomotiqueStatus();
    } catch (error) {
      this.error = error;
      return;
    }
    try {
      this.events = (await listDomotiqueEvents(50)).events || [];
    } catch (error) {
      this.events = [];
    }
    try {
      this.profiles = (await listDomotiqueProfiles()).profiles || [];
    } catch (error) {
      this.profiles = [];
    }
    await this._loadHistory();
  }

  async _loadHistory() {
    try {
      this.history = await getDomotiqueHistory(this.period);
    } catch (error) {
      this.history = null;
    }
  }

  _startPolling() {
    this._stopPolling();
    this.timer = setInterval(async () => {
      if (document.visibilityState !== 'visible' || this._formFocused()) return;
      const previousPhase = this.status?.cycle?.current_phase_id;
      const previousStatus = this.status?.cycle?.status;
      try {
        this.status = await getDomotiqueStatus();
      } catch (error) {
        return;
      }
      if (this.view === 'config') return;
      const phaseChanged =
        previousPhase !== this.status?.cycle?.current_phase_id ||
        previousStatus !== this.status?.cycle?.status;
      if (this.view === 'details') {
        if (phaseChanged) {
          this.events = (await listDomotiqueEvents(50)).events || [];
        }
        await this._loadHistory().catch(() => {});
        this.render();
        return;
      }
      if (phaseChanged) {
        this.events = (await listDomotiqueEvents(50)).events || [];
      }
      this.render();
    }, POLL_INTERVAL_MS);
  }

  _stopPolling() {
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }

  _formFocused() {
    const active = document.activeElement;
    if (!active) return false;
    const tag = active.tagName;
    return tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA';
  }

  render() {
    this._stopPolling();
    const previous = this.element;
    const element = document.createElement('div');
    element.className = 'page-content domo-page';
    this.element = element;
    try {
      this._renderContent();
      this._bindEvents();
    } catch (error) {
      // Un échec de rendu ne doit pas détacher la page : on remet l'ancien nœud
      // en place, sinon les clics suivants n'auraient plus aucun effet.
      this.element = previous;
      this._startPolling();
      throw error;
    }
    if (previous && previous.isConnected) previous.replaceWith(element);
    this._startPolling();
    return element;
  }

  _renderContent() {
    if (this.error) {
      this.element.innerHTML = `
        <div class="page-header"><div class="page-header-left"><span class="domo-kicker">DOMOTIQUE</span><h1>La Cave</h1></div></div>
        <div class="card"><div class="card-body">${renderErrorState(`Impossible de charger l'état de la cave : ${this.error.message || 'erreur inconnue'}`, 'Réessayer')}</div></div>`;
      return;
    }
    const status = this.status || {};
    const allowedTabs = TABS.filter(t => authStore.hasPermission(t.permission));
    const isConfigView = this.view === 'config';
    this.element.innerHTML = `
      <div class="page-header domo-header">
        <div class="page-header-left">
          <span class="domo-kicker">DOMOTIQUE</span>
          <h1>La Cave</h1>
        </div>
      </div>

      <div class="buildings-tabs" role="tablist" aria-label="Navigation domotique">
        ${allowedTabs.map((tab) => `
          <button role="tab" class="tab-button ${this.view === tab.key ? 'tab-button--active' : ''}" data-tab="${tab.key}" aria-selected="${this.view === tab.key}" aria-controls="panel-${tab.key}">${tab.label}</button>
        `).join('')}
      </div>

      <div class="domo-status-strip" role="status">
        ${statusStrip(status)}
      </div>
      ${this.actionMessage ? `<div class="domo-flash">${escapeHtml(this.actionMessage)}</div>` : ''}
      <div data-domo-view>${this._viewContent(status)}</div>`;
    if (this.view === 'config' && this.configPage) {
      const host = this.element.querySelector('[data-domo-config]');
      if (host) host.appendChild(this.configPage.render({ embedded: true }));
    }
  }

  _viewContent(status) {
    switch (this.view) {
      case 'equipment':
        return this._equipmentView(status);
      case 'config':
        return '<div class="domo-config-host" data-domo-config></div>';
      default:
        return this._detailsView(status);
    }
  }

  // ------------------------------------------------------------------ #
  // Indicateurs d'entete
  // ------------------------------------------------------------------ #


  _detailsView(status) {
    const temp = (status.sensors || []).find((sensor) => sensor.key === 'temperature');
    const hum = (status.sensors || []).find((sensor) => sensor.key === 'humidity');
    const cycle = status.cycle;
    const cards = [
      metricCard('Temp\u00e9rature', 'domo-temp', temp, '\u00b0C',
        cycle && cycle.current_phase_name ? phaseTarget(status, 'temperature', this.history) : null, this.history),
      metricCard('Humidit\u00e9', 'domo-hum', hum, '% HR',
        cycle && cycle.current_phase_name ? phaseTarget(status, 'humidity', this.history) : null, this.history),
    ];

    return `
      <div class="domo-details-top">
        <div class="domo-cards">
          ${cards.join('')}
        </div>
        <section class="card domo-card domo-outputs-card">
          <div class="card-header">
            <div><span class="domo-eyebrow">ÉTAT</span><h2>Sorties</h2></div>
          </div>
          <div class="card-body">
            ${outputsStatusTable(status)}
          </div>
        </section>
      </div>

      <section class="card domo-card">
        <div class="card-header domo-card-header--wrap">
          <div><span class="domo-eyebrow">SUIVI</span><h2>Historique du s\u00e9choir</h2></div>
          ${periodSelector('details', this.period)}
        </div>
        <div class="card-body">
          <div class="domo-charts">
            ${chartCard('Temp\u00e9rature', lineChart(this.history?.series?.temperature, this.history?.target_temperature, 'domo-line--temp'))}
            ${chartCard('Humidit\u00e9', lineChart(this.history?.series?.humidity, this.history?.target_humidity, 'domo-line--hum'))}
            ${chartCard('Sorties', outputsChart(this.history?.outputs, this.history))}
          </div>
        </div>
      </section>

      <section class="card domo-card">
        <div class="card-header"><div><span class="domo-eyebrow">JOURNAL</span><h2>\u00c9v\u00e9nements</h2></div></div>
        <div class="card-body">${this._eventsTimeline()}</div>
      </section>`;
  }

  _equipmentView(status) {
    const cycle = status.cycle;
    const active = cycle && (cycle.status === 'running' || cycle.status === 'paused');
    const outputs = status.outputs || [];
    const rows = outputs.map((output) => {
      const manual = output.mode === 'manual';
      return `
        <div class="domo-output ${output.state ? 'is-on' : ''}">
          <div class="domo-output-main">
            <strong>${escapeHtml(output.name)}</strong>
            <span class="text-muted">${escapeHtml(OUTPUT_ROLES[output.role] || output.role)} · GPIO ${output.index}</span>
          </div>
          <span class="domo-badge ${output.state ? 'domo-badge--on' : 'domo-badge--off'}">${output.state ? 'ON' : 'OFF'}</span>
          <span class="domo-badge ${manual ? 'domo-badge--manual' : 'domo-badge--auto'}">${manual ? 'Manuel' : 'Auto'}</span>
          ${this.canControl ? `
            <div class="domo-output-actions">
              <button class="btn btn-sm ${output.state ? 'btn-secondary' : 'btn-primary'}" type="button" data-output="${output.index}" data-output-state="off" ${output.state ? '' : 'disabled'}>OFF</button>
              <button class="btn btn-sm ${output.state ? 'btn-primary' : 'btn-secondary'}" type="button" data-output="${output.index}" data-output-state="on" ${output.state ? 'disabled' : ''}>ON</button>
              <button class="btn btn-sm btn-secondary" type="button" data-output-mode="${output.index}" data-output-mode-value="${manual ? 'auto' : 'manual'}">${manual ? 'Passer auto' : 'Passer manuel'}</button>
            </div>` : ''}
        </div>`;
    }).join('');

    const cycleHtml = cycle
      ? cycleCard(cycle, active, { canControl: this.canControl })
      : newCycleForm(status, this.profiles, { canControl: this.canControl });

    return `
      ${cycleHtml}
      <section class="card domo-card">
        <div class="card-header"><div><span class="domo-eyebrow">SORTIES RASPBERRY</span><h2>Équipements</h2></div></div>
        <div class="card-body">
          <p class="text-muted">Les sorties en mode automatique sont pilotées par le cycle actif. Les commandes manuelles sont possibles après bascule en mode manuel.</p>
          <div class="domo-outputs">${rows || '<p class="text-muted">Aucune sortie configurée.</p>'}</div>
        </div>
      </section>`;
  }

  // ------------------------------------------------------------------ #
  // Mises a jour ciblees (polling sans re-render complet)
  // ------------------------------------------------------------------ //

  _eventsTimeline() {
    const events = this.events || [];
    if (!events.length) return '<p class="text-muted">Aucun événement pour le moment.</p>';
    const icons = { sensor_error: '⚠', comm_error: '⚠', offline: '⚠', cycle_started: '▶', cycle_stopped: '■', phase_changed: '→', alert_temperature: '🌡', alert_humidity: '💧' };
    const rows = events.map((event) => `
          <li class="domo-event">
            <span class="domo-event-icon">${icons[event.type] || '•'}</span>
            <span class="domo-event-time">${this._eventDate(event.created_at)}</span>
            <span class="domo-event-message">${escapeHtml(event.message)}</span>
          </li>`).join('');
    return `<ul class="domo-events">${rows}</ul>`;
  }

  _bindEvents() {
    if (!this.element) return;

    this.element.querySelectorAll('[data-tab]').forEach((button) => {
      button.addEventListener('click', async () => {
        const tab = button.dataset.tab;
        if (tab === 'config' && this.canConfigure) {
          if (!this.configPage) this.configPage = new DomotiqueConfigPage(this.router);
          if (!this.configInitialized) {
            await this.configPage.initialize();
            this.configInitialized = true;
          }
        }
        this.view = tab;
        this.actionMessage = '';
        const allowed = ['1h', '3h', '10h', '24h', '3d', '7d', 'cycle'];
        if (this.view === 'details' && !allowed.includes(this.period)) this.period = '1h';
        if (this.view === 'details') await this._loadHistory();
        this.render();
      });
    });

    this.element.querySelectorAll('[data-period]').forEach((button) => {
      button.addEventListener('click', async () => {
        this.period = button.dataset.period;
        await this._loadHistory();
        this.render();
      });
    });

    const retry = this.element.querySelector('[data-action="retry"]');
    if (retry) {
      retry.addEventListener('click', async () => {
        await this._loadAll();
        this.render();
      });
    }

    this.element.querySelectorAll('[data-cycle-action]').forEach((button) => {
      button.addEventListener('click', async () => {
        const action = button.dataset.cycleAction;
        button.disabled = true;
        try {
          if (action === 'start') await startDomotiqueCycle({});
          else if (action === 'pause') await pauseDomotiqueCycle({});
          else if (action === 'stop') await stopDomotiqueCycle({});
          else if (action === 'advance') await advanceDomotiqueCycle({});
          this.actionMessage = 'Commande envoyée.';
        } catch (error) {
          this.actionMessage = error.message || 'Échec de la commande.';
        }
        await this._loadAll();
        this.render();
      });
    });

    const newCycleForm = this.element.querySelector('[data-new-cycle-form]');
    if (newCycleForm) {
      const profileSelect = newCycleForm.querySelector('select[name="profile_id"]');
      const profilePreviewEl = newCycleForm.querySelector('[data-profile-preview]');
      if (profileSelect && profilePreviewEl) {
        profileSelect.addEventListener('change', () => {
          const profile = (this.profiles || []).find((item) => item.id === Number(profileSelect.value));
          profilePreviewEl.innerHTML = profilePreview(profile);
        });
      }
      newCycleForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        const data = new FormData(newCycleForm);
        const profileId = Number(data.get('profile_id'));
        const startedAt = data.get('started_at');
        const submit = newCycleForm.querySelector('button[type="submit"]');
        submit.disabled = true;
        try {
          await createDomotiqueCycle({
            profile_id: profileId,
            product: data.get('product') || null,
            casing_size: data.get('casing_size') || null,
            started_at: startedAt ? new Date(startedAt).toISOString() : null,
            start_now: true,
            name: null,
            device_code: 'sechoir-saucisson',
          });
          this.actionMessage = 'Cycle créé et démarré.';
          this.view = 'details';
        } catch (error) {
          this.actionMessage = error.message || 'Impossible de créer le cycle.';
        }
        await this._loadAll();
        this.render();
      });
    }

    this.element.querySelectorAll('[data-output][data-output-state]').forEach((button) => {
      button.addEventListener('click', async () => {
        const index = Number(button.dataset.output);
        const state = button.dataset.outputState === 'on';
        button.disabled = true;
        try {
          await sendDomotiqueManual({ output_index: index, state });
          this.actionMessage = `Sortie ${index + 1} → ${state ? 'ON' : 'OFF'}`;
        } catch (error) {
          this.actionMessage = error.message || 'Commande refusée.';
        }
        await this._loadAll();
        this.render();
      });
    });

    this.element.querySelectorAll('[data-output-mode]').forEach((button) => {
      button.addEventListener('click', async () => {
        const index = Number(button.dataset.outputMode);
        const mode = button.dataset.outputModeValue;
        try {
          await setDomotiqueOutputMode(index, mode);
          this.actionMessage = `Sortie ${index + 1} → mode ${mode}`;
        } catch (error) {
          this.actionMessage = error.message || 'Changement de mode refusé.';
        }
        await this._loadAll();
        this.render();
      });
    });
  }

  // ------------------------------------------------------------------ #
  // Helpers
  // ------------------------------------------------------------------ //


  _parseUTC(iso) {
    if (!iso) return NaN;
    // Ensure UTC parsing: append 'Z' if no timezone info
    const utcTs = iso.endsWith('Z') || iso.includes('+') || iso.includes('-', 10) ? iso : iso + 'Z';
    return new Date(utcTs).getTime();
  }

  _parseUTCToLocale(iso, options = { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) {
    if (!iso) return '—';
    const utcTs = iso.endsWith('Z') || iso.includes('+') || iso.includes('-', 10) ? iso : iso + 'Z';
    return new Date(utcTs).toLocaleString('fr-FR', options);
  }

  _relativeTime(timestamp) {
    const delta = Math.max(0, Math.floor((Date.now() - timestamp) / 1000));
    if (delta < 60) return 'à l’instant';
    if (delta < 3600) return `il y a ${Math.floor(delta / 60)} min`;
    if (delta < 86400) return `il y a ${Math.floor(delta / 3600)} h`;
    return `il y a ${Math.floor(delta / 86400)} j`;
  }

  _eventDate(iso) {
    const timestamp = this._parseUTC(iso);
    if (Number.isNaN(timestamp)) return '—';
    const date = new Date(timestamp);
    return date.toLocaleString('fr-FR', {
      day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit',
    });
  }
}

export function createDomotiquePage(router) {
  return new DomotiquePage(router);
}
