import { authStore } from '../stores/auth.js';
import { createUsersPage } from './UsersPage.js?v=1';
import { createGroupsPage } from './GroupsPage.js';
import { createRolesPage } from './RolesPage.js';
import { createPermissionsPage } from './PermissionsPage.js';
import { createAuditPage } from './AuditPage.js';

export class AdministrationPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.currentTab = 'users';
    this.tabs = [
      { id: 'users', label: 'Utilisateurs', permission: 'admin.access', component: null },
      { id: 'groups', label: 'Groupes', permission: 'group_view', component: null },
      { id: 'roles', label: 'Rôles', permission: 'role_view', component: null },
      { id: 'permissions', label: 'Permissions', permission: 'permission_view', component: null },
      { id: 'audit', label: 'Audit', permission: 'audit_log_view', component: null },
      { id: 'modules', label: 'Modules', permission: 'module_view', component: null },
      { id: 'active-directory', label: 'Active Directory', permission: 'ad_config', component: null },
      { id: 'smtp', label: 'E-mail / SMTP', permission: 'settings_view', component: null },
      { id: 'ai', label: 'Assistant IA', permission: 'settings_view', component: null },
      { id: 'inbox', label: 'Inbox imports', permission: 'settings_view', component: null },
    ];
    this.usersPage = null;
    this.groupsPage = null;
    this.rolesPage = null;
    this.permissionsPage = null;
    this.auditPage = null;
    this.modulesPage = null;
    this.adPage = null;
    this.smtpPage = null;
    this.aiPage = null;
    this.inboxPage = null;
    this._authUnsubscribe = null;
  }

  _getTabFromPath() {
    const path = this.router.getPath?.() || '/administration';
    if (path === '/administration' || path === '/administration/') return 'users';
    if (path.startsWith('/administration/')) {
      const tab = path.split('/administration/')[1].split('/')[0];
      const validTabs = this.tabs.map(t => t.id);
      if (validTabs.includes(tab)) return tab;
    }
    return 'users';
  }

  async initialize() {
    this.usersPage = createUsersPage(this.router);
    await this.usersPage.initialize();
    this.tabs[0].component = this.usersPage;

    this.groupsPage = createGroupsPage(this.router);
    await this.groupsPage.initialize();
    this.tabs[1].component = this.groupsPage;

    this.rolesPage = createRolesPage(this.router);
    await this.rolesPage.initialize();
    this.tabs[2].component = this.rolesPage;

    this.permissionsPage = createPermissionsPage(this.router);
    await this.permissionsPage.initialize();
    this.tabs[3].component = this.permissionsPage;

    this.auditPage = createAuditPage(this.router);
    await this.auditPage.initialize();
    this.tabs[4].component = this.auditPage;

    const { createModulesPage } = await import('./ModulesPage.js?v=3');
    this.modulesPage = createModulesPage(this.router);
    await this.modulesPage.initialize();
    this.tabs[5].component = this.modulesPage;

    const { createActiveDirectoryPage } = await import('./ActiveDirectoryPage.js?v=1');
    this.adPage = createActiveDirectoryPage(this.router);
    await this.adPage.initialize();
    this.tabs[6].component = this.adPage;

    const { createSmtpSettingsPage } = await import('./SmtpSettingsPage.js');
    this.smtpPage = createSmtpSettingsPage();
    if (authStore.hasPermission('settings_view')) await this.smtpPage.initialize();
    this.tabs[7].component = this.smtpPage;

    const { createAiSettingsPage } = await import('./AiSettingsPage.js?v=6');
    this.aiPage = createAiSettingsPage();
    if (authStore.hasPermission('settings_view')) await this.aiPage.initialize();
    this.tabs[8].component = this.aiPage;

    const { createAdminInboxPage } = await import('./AdminInboxPage.js?v=3');
    this.inboxPage = createAdminInboxPage();
    if (authStore.hasPermission('settings_view')) await this.inboxPage.initialize();
    this.tabs[9].component = this.inboxPage;

    this.currentTab = this._getTabFromPath();

    this._authUnsubscribe = authStore.subscribe(() => {
      if (this.element) this._updateTabVisibility();
    });

    this.router.afterEach?.((route) => {
      const newTab = this._getTabFromPath();
      if (newTab !== this.currentTab) {
        this.currentTab = newTab;
        if (this.element) {
          this._switchTab(newTab);
        }
      }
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
  }

  _switchTab(tabId) {
    this.currentTab = tabId;

    this.element?.querySelectorAll('[data-tab]').forEach(el => {
      el.classList.toggle('admin-tab--active', el.dataset.tab === tabId);
      el.setAttribute('aria-selected', el.dataset.tab === tabId);
    });

    this.element?.querySelectorAll('[data-tab-panel]').forEach(panel => {
      panel.classList.toggle('admin-tab-panel--active', panel.dataset.tabPanel === tabId);
      panel.hidden = panel.dataset.tabPanel !== tabId;
    });

    const tab = this.tabs.find(t => t.id === tabId);
    if (tab?.component?.onTabActivate) {
      tab.component.onTabActivate();
    }
  }

  _handleTabClick(tabId) {
    const tab = this.tabs.find(t => t.id === tabId);
    if (!tab) return;
    if (!authStore.hasPermission(tab.permission)) return;
    this.router.navigate(`/administration/${tabId}`);
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'administration-page';

    const allowedTabs = this.tabs.filter(t => authStore.hasPermission(t.permission));
    const hasMultipleTabs = allowedTabs.length > 1;

    this.element.innerHTML = `
      <div class="administration-header">
        <div class="administration-title-area">
          <h1 class="administration-title">Administration</h1>
          <p class="administration-description">Gestion du système et configuration</p>
        </div>
      </div>

      ${hasMultipleTabs ? `
        <div class="admin-tabs" role="tablist" aria-label="Sections d'administration">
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
          >
            ${tab.component ? '' : '<div class="admin-placeholder">Bientôt disponible</div>'}
          </div>
        `).join('')}
      </div>
    `;

    if (hasMultipleTabs) {
      this.element.querySelectorAll('[data-tab]').forEach(btn => {
        btn.addEventListener('click', () => this._handleTabClick(btn.dataset.tab));
      });
    }

    const usersPanel = this.element.querySelector('[data-tab-panel="users"]');
    if (usersPanel && this.usersPage) {
      usersPanel.innerHTML = '';
      usersPanel.appendChild(this.usersPage.render());
    }

    const groupsPanel = this.element.querySelector('[data-tab-panel="groups"]');
    if (groupsPanel && this.groupsPage) {
      groupsPanel.innerHTML = '';
      groupsPanel.appendChild(this.groupsPage.render());
    }

    const rolesPanel = this.element.querySelector('[data-tab-panel="roles"]');
    if (rolesPanel && this.rolesPage) {
      rolesPanel.innerHTML = '';
      rolesPanel.appendChild(this.rolesPage.render());
    }

    const permissionsPanel = this.element.querySelector('[data-tab-panel="permissions"]');
    if (permissionsPanel && this.permissionsPage) {
      permissionsPanel.innerHTML = '';
      permissionsPanel.appendChild(this.permissionsPage.render());
    }

    const auditPanel = this.element.querySelector('[data-tab-panel="audit"]');
    if (auditPanel && this.auditPage) {
      auditPanel.innerHTML = '';
      auditPanel.appendChild(this.auditPage.render());
    }

    const modulesPanel = this.element.querySelector('[data-tab-panel="modules"]');
    if (modulesPanel && this.modulesPage) {
      modulesPanel.innerHTML = '';
      modulesPanel.appendChild(this.modulesPage.render());
    }

    const adPanel = this.element.querySelector('[data-tab-panel="active-directory"]');
    if (adPanel && this.adPage) {
      adPanel.innerHTML = '';
      adPanel.appendChild(this.adPage.render());
    }

    const smtpPanel = this.element.querySelector('[data-tab-panel="smtp"]');
    if (smtpPanel && this.smtpPage) {
      smtpPanel.innerHTML = '';
      smtpPanel.appendChild(this.smtpPage.render());
    }

    const aiPanel = this.element.querySelector('[data-tab-panel="ai"]');
    if (aiPanel && this.aiPage) {
      aiPanel.innerHTML = '';
      aiPanel.appendChild(this.aiPage.render());
    }

    const inboxPanel = this.element.querySelector('[data-tab-panel="inbox"]');
    if (inboxPanel && this.inboxPage) {
      inboxPanel.innerHTML = '';
      inboxPanel.appendChild(this.inboxPage.render());
    }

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
    this.usersPage?.destroy?.();
    this.groupsPage?.destroy?.();
    this.rolesPage?.destroy?.();
    this.permissionsPage?.destroy?.();
    this.auditPage?.destroy?.();
    this.modulesPage?.destroy?.();
    this.adPage?.destroy?.();
    this.smtpPage?.destroy?.();
    this.aiPage?.destroy?.();
    this.inboxPage?.destroy?.();
  }
}

export function createAdministrationPage(router) {
  return new AdministrationPage(router);
}
