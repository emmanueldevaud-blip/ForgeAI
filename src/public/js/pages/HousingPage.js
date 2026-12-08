import { authStore } from '../stores/auth.js';
import { createHousingPlanningPage } from './HousingPlanningPage.js?v=22';
import { createHousingCleaningPage } from './HousingCleaningPage.js?v=10';
import { createHousingOccupantsPage } from './HousingOccupantsPage.js?v=1';
import { createHousingEmailTemplatesPage } from './HousingEmailTemplatesPage.js?v=11';
import { createHousingListPage } from './HousingListPage.js?v=1';
import { createHousingDashboardPage } from './HousingDashboardPage.js';

export class HousingPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.currentTab = 'dashboard';
    this.tabs = [
      { id: 'dashboard', label: 'Vue d\'ensemble', permission: 'housing.view', component: null, mounted: false },
      { id: 'planning', label: 'Planning', permission: 'housing.view', component: null, mounted: false },
      { id: 'cleaning', label: 'Ménage', permission: 'housing.view', component: null, mounted: false },
      { id: 'occupants', label: 'Occupants', permission: 'housing.view', component: null, mounted: false },
      { id: 'email-templates', label: "Modèles d'e-mails", permission: 'housing.manage_email_templates', component: null, mounted: false },
      { id: 'import', label: 'Import', permission: 'housing.manage_occupancies', component: null, mounted: false },
      { id: 'housings', label: 'Paramètres', permission: 'housing.manage', component: null, mounted: false },
    ];
    this._authUnsubscribe = null;
  }

  _getTabFromPath() {
    const path = this.router.getPath?.() || '/housing';
    // Check hash first (client-side tabs)
    const hash = window.location.hash.slice(1);
    if (hash && this.tabs.some(t => t.id === hash)) return hash;
    // Fallback to path for backward compatibility
    if (path === '/housing' || path === '/housing/') return 'dashboard';
    if (path.startsWith('/housing/')) {
      const tab = path.split('/housing/')[1].split('/')[0];
      if (this.tabs.some(t => t.id === tab)) return tab;
    }
    return 'dashboard';
  }

  _tabById(id) {
    return this.tabs.find(t => t.id === id);
  }

  async initialize() {
    const dashboard = createHousingDashboardPage(this.router);
    if (dashboard.initialize) await dashboard.initialize();
    const dashboardTab = this._tabById('dashboard');
    if (dashboardTab) dashboardTab.component = dashboard;

    const planning = createHousingPlanningPage(this.router);
    await planning.initialize();
    const planningTab = this._tabById('planning');
    if (planningTab) planningTab.component = planning;

    const cleaning = createHousingCleaningPage(this.router);
    await cleaning.initialize();
    const cleaningTab = this._tabById('cleaning');
    if (cleaningTab) cleaningTab.component = cleaning;

    const occupants = createHousingOccupantsPage(this.router);
    await occupants.initialize();
    const occupantsTab = this._tabById('occupants');
    if (occupantsTab) occupantsTab.component = occupants;

    const hasEmailTemplates = authStore.hasPermission('housing.manage_email_templates');
    if (hasEmailTemplates) {
      const emailTemplates = createHousingEmailTemplatesPage();
      await emailTemplates.initialize();
      const emailTab = this._tabById('email-templates');
      if (emailTab) emailTab.component = emailTemplates;
    }

    const hasManage = authStore.hasPermission('housing.manage');
    if (hasManage) {
      const list = createHousingListPage(this.router);
      await list.initialize();
      const listTab = this._tabById('housings');
      if (listTab) listTab.component = list;
    }

    this.currentTab = this._getTabFromPath();

    this._authUnsubscribe = authStore.subscribe(() => {
      if (this.element) this._updateTabVisibility();
    });
  }

  _updateTabVisibility() {
    this.tabs.forEach(tab => {
      const tabEl = this.element?.querySelector(`[data-tab="${tab.id}"]`);
      if (tabEl) {
        const hasPermission = authStore.hasPermission(tab.permission);
        tabEl.style.display = hasPermission ? '' : 'none';
      }
    });

    const activeTab = this.tabs.find(t => t.id === this.currentTab);
    if (activeTab && !authStore.hasPermission(activeTab.permission)) {
      const firstAllowed = this.tabs.find(t => authStore.hasPermission(t.permission));
      if (firstAllowed) this._switchTab(firstAllowed.id);
    }

    // Re-initialize components for newly allowed tabs
    this._initializeMissingComponents();
  }

  _initializeMissingComponents() {
    // Initialize email-templates tab if permission granted
    const emailTab = this.tabs.find(t => t.id === 'email-templates');
    if (emailTab && !emailTab.component && authStore.hasPermission('housing.manage_email_templates')) {
      const page = createHousingEmailTemplatesPage();
      page.initialize().then(() => {
        emailTab.component = page;
        if (emailTab.id === this.currentTab) this._switchTab(emailTab.id);
      });
    }

    // Initialize housings tab if permission granted
    const housingsTab = this.tabs.find(t => t.id === 'housings');
    if (housingsTab && !housingsTab.component && authStore.hasPermission('housing.manage')) {
      const page = createHousingListPage(this.router);
      page.initialize().then(() => {
        housingsTab.component = page;
        if (housingsTab.id === this.currentTab) this._switchTab(housingsTab.id);
      });
    }
  }

  _switchTab(tabId) {
    this.currentTab = tabId;

    const pageTitle = this.element?.querySelector('[data-housing-page-title]');
    if (pageTitle) {
      const titles = {
        dashboard: "Vue d'ensemble hébergement",
        planning: "Planning d'occupation",
        cleaning: 'Planning des ménages',
        occupants: 'Occupants',
        'email-templates': "Modèles d'e-mails",
        import: 'Import des occupations',
        housings: 'Configuration des logements',
      };
      pageTitle.textContent = titles[tabId] || '';
    }

    this.element?.querySelectorAll('[data-tab]').forEach(el => {
      el.classList.toggle('admin-tab--active', el.dataset.tab === tabId);
      el.setAttribute('aria-selected', el.dataset.tab === tabId);
    });

    this.element?.querySelectorAll('[data-tab-panel]').forEach(panel => {
      panel.classList.toggle('admin-tab-panel--active', panel.dataset.tabPanel === tabId);
      panel.hidden = panel.dataset.tabPanel !== tabId;
    });

    const tab = this.tabs.find(t => t.id === tabId);
    if (!tab?.component) {
      return;
    }
    if (!authStore.hasPermission(tab.permission)) {
      return;
    }

    const panel = this.element?.querySelector(`[data-tab-panel="${tabId}"]`);
    if (!panel) {
      return;
    }
    if (!tab.mounted) {
      panel.innerHTML = '';
      try {
        const rendered = tab.component.render();
        panel.appendChild(rendered);
        tab.mounted = true;
      } catch (e) {
        console.error(`Erreur rendu onglet ${tabId}:`, e);
        panel.innerHTML = `<div class="error-message" style="padding: var(--spacing-4); color: var(--color-danger);">Erreur d'affichage: ${e.message}</div>`;
        return;
      }
    }
    try {
      tab.component.loadData?.();
    } catch (e) {
      console.error(`Erreur chargement onglet ${tabId}:`, e);
    }
  }

  _handleTabClick(tabId) {
    const tab = this.tabs.find(t => t.id === tabId);
    if (!tab) return;
    if (!authStore.hasPermission(tab.permission)) return;
    
    // Special handling for import tab - navigate to separate route
    if (tabId === 'import') {
      this.router.navigate('/housing/import-excel');
      return;
    }
    
    this._switchTab(tabId);
    // Update URL hash for bookmarking without triggering route change
    window.history.replaceState(null, '', `/housing#${tabId}`);
  }

  render() {
    this.currentTab = this._getTabFromPath();
    const activeTab = this.tabs.find(t => t.id === this.currentTab);
    if (!activeTab || !authStore.hasPermission(activeTab.permission)) {
      const firstAllowed = this.tabs.find(t => authStore.hasPermission(t.permission));
      if (firstAllowed) {
        this.currentTab = firstAllowed.id;
      }
    }
    this.tabs.forEach(tab => { tab.mounted = false; });

    this.element = document.createElement('div');
    this.element.className = 'page-content housing-page';

    const allowedTabs = this.tabs.filter(t => authStore.hasPermission(t.permission));

    const titles = {
      dashboard: "Vue d'ensemble hébergement",
      planning: "Planning d'occupation",
      cleaning: 'Planning des ménages',
      occupants: 'Occupants',
      'email-templates': "Modèles d'e-mails",
      import: 'Import des occupations',
      housings: 'Configuration des logements',
    };
    this.element.innerHTML = `
      <div class="page-header">
        <div class="page-header-left">
          <h1 data-housing-page-title">${titles[this.currentTab] || 'Hébergement'}</h1>
        </div>
      </div>

      ${allowedTabs.length > 1 ? `
        <div class="admin-tabs" role="tablist" aria-label="Sections d'hébergement">
          ${this.tabs.map(tab => `
            <button
              class="admin-tab ${!authStore.hasPermission(tab.permission) ? 'hidden' : ''}"
              role="tab"
              id="tab-${tab.id}"
              data-tab="${tab.id}"
              aria-selected="${tab.id === this.currentTab}"
              ${!authStore.hasPermission(tab.permission) ? 'disabled' : ''}
            >
              ${tab.label}
            </button>
          `).join('')}
        </div>
      ` : ''}

      <div class="admin-tab-panels">
        ${this.tabs.map(tab => `
          <div
            class="admin-tab-panel ${tab.id === this.currentTab ? 'admin-tab-panel--active' : ''}"
            data-tab-panel="${tab.id}"
            role="tabpanel"
            aria-labelledby="tab-${tab.id}"
            ${tab.id !== this.currentTab ? 'hidden' : ''}
          ></div>
        `).join('')}
      </div>
    `;

    this.element.querySelectorAll('[data-tab]').forEach(btn => {
      btn.addEventListener('click', () => this._handleTabClick(btn.dataset.tab));
    });

    this._switchTab(this.currentTab);

    return this.element;
  }

  mount(container) {
    if (!this.element) this.render();
    container.innerHTML = '';
    container.appendChild(this.element);
    return this;
  }

  destroy() {
    this._authUnsubscribe?.();
    this.tabs.forEach(tab => tab.component?.destroy?.());
    this.element = null;
  }
}

export function createHousingPage(router) {
  return new HousingPage(router);
}
