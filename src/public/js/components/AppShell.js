import { Sidebar } from './Sidebar.js?v=3';
import { Header } from './Header.js?v=5';
import { MainContent } from './MainContent.js';
import { MobileSidebar } from './MobileSidebar.js?v=3';
import { authStore } from '../stores/auth.js';
import { modulesStore } from '../stores/modules.js';
import { modulesApi } from '../services/api.js';

export class AppShell {
  constructor(router) {
    this.router = router;
    this.sidebar = null;
    this.header = null;
    this.mainContent = null;
    this.mobileSidebar = null;
    this.sidebarCollapsed = false;
    this.initialized = false;
    this._authUnsubscribe = null;
    this._wasAuthenticated = false;
  }

  async initialize() {
    if (this.initialized) return;

    this._createStructure();
    this._mountComponents();
    this._setupEventListeners();
    await this._loadInitialData();
    this.initialized = true;
  }

  _createStructure() {
    const app = document.getElementById('app');
    if (!app) throw new Error('Element #app not found');

    app.innerHTML = `
      <div class="app-shell">
        <aside class="sidebar" id="sidebar" role="navigation" aria-label="Navigation principale"></aside>
        <header class="header" id="header" role="banner"></header>
        <main class="main-content" id="main-content" role="main"></main>
      </div>
    `;
  }

  _mountComponents() {
    const sidebarEl = document.getElementById('sidebar');
    const headerEl = document.getElementById('header');
    const mainContentEl = document.getElementById('main-content');

    this.sidebar = new Sidebar({
      onNavigate: (route) => this.router.navigate(route),
      onToggleCollapse: (collapsed) => { this.sidebarCollapsed = collapsed; },
    }).mount(sidebarEl);

    this.mobileSidebar = new MobileSidebar({
      onNavigate: (route) => this.router.navigate(route),
      onClose: () => {},
    });

    this.header = new Header({
      onMenuClick: () => {
        this.mobileSidebar?.open();
      },
      onSearch: (query) => this._handleSearch(query),
      onLogout: () => this._handleLogout(),
      onProfileClick: () => this._handleProfileClick(),
      onSettingsClick: () => this._handleSettingsClick(),
      onNavigate: (path) => this.router.navigate(path),
    }).mount(headerEl);

    this.mainContent = new MainContent().mount(mainContentEl);
  }

  _setupEventListeners() {
    this._authUnsubscribe = authStore.subscribe((state) => {
      const becameAuthenticated = state.authenticated && !this._wasAuthenticated;
      this._wasAuthenticated = state.authenticated;
      this.header.setUser(state.currentUser);
      if (state.authenticated && !this.sidebar.navigation.length) {
        this.sidebar.loadNavigation().then(() => {
          this.mobileSidebar.setNavigation(this.sidebar.navigation);
        });
      } else if (!state.authenticated) {
        this.sidebar.clearNavigation();
        this.mobileSidebar.setNavigation([]);
      }
      if (becameAuthenticated) this._syncNotificationBadge();
    });

    /* Resynchronise la navigation apres un changement d'etat de module
       (activation/desactivation depuis l'administration). */
    this._onModulesChanged = () => {
      modulesStore.invalidate();
      if (authStore.authenticated) {
        this.sidebar.loadNavigation().then(() => {
          this.mobileSidebar.setNavigation(this.sidebar.navigation);
        });
      }
    };
    window.addEventListener('modules:changed', this._onModulesChanged);

    /* Retour au premier plan : la pastille des notifications est resynchronisee
       avec le serveur (les notifications non lues restent visibles). */
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible' && authStore.authenticated) {
        this._syncNotificationBadge();
      }
    });

    this.router.afterEach((route) => {
      this.sidebar.setCurrentRoute(route.path);
      this.mobileSidebar.setCurrentRoute(route.path);
      this._updatePageTitle(route);
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.mobileSidebar?.isOpen) {
        this.mobileSidebar.close();
      }
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        this.header.element?.querySelector('.header-search-input')?.focus();
      }
    });

    window.addEventListener('resize', this._handleResize.bind(this));
    this._handleResize();
  }

  async _loadInitialData() {
    await authStore.loadCurrentUser();
    if (authStore.authenticated) {
      await this.sidebar.loadNavigation();
      this.mobileSidebar.setNavigation(this.sidebar.navigation);
    }
  }

  /* Resynchronise la pastille de notifications avec le serveur. Les
     notifications restent non lues jusqu'a ce que l'utilisateur les ouvre
     (panneau de la cloche du header). Best-effort. */
  async _syncNotificationBadge() {
    await this.header?.notifications?.refresh();
  }

  _updatePageTitle(route) {
    const moduleName = this._getModuleNameFromRoute(route.path);
    const breadcrumbs = this._buildBreadcrumbs(route.path);
    this.header.setPageTitle(moduleName, breadcrumbs);
  }

  _getModuleNameFromRoute(path) {
    const modules = {
      dashboard: 'Tableau de bord',
      buildings: 'BÃ¢timents',
      equipment: 'Ã‰quipements',
      housing: 'HÃ©bergements',
      agenda: 'Agenda',
      sport: 'Sport',
      domotique: 'Domotique',
      maintenance: 'Maintenance',
      cleaning: 'Nettoyage',
      people: 'Personnes',
      studies: 'Ã‰tudes',
      surveys: 'MÃ©trÃ©s',
      quoting: 'Chiffrage',
      chiffrage: 'Chiffrage',
      inventory: 'Stocks',
      purchasing: 'Achats',
      suppliers: 'Fournisseurs',
      documents: 'Documents',
      reports: 'Rapports',
      administration: 'Administration',
      administratif: 'Administratif',
    };
    const code = path.split('/').filter(Boolean)[0] || 'dashboard';
    return modules[code] || 'ForgeAI';
  }

  _buildBreadcrumbs(path) {
    const parts = path.split('/').filter(Boolean);
    if (parts.length <= 1) return [];

    const breadcrumbs = [{ label: 'Accueil', href: '/dashboard' }];
    let currentPath = '';
    parts.forEach((part, i) => {
      currentPath += '/' + part;
      if (i === parts.length - 1) return;
      const modules = {
        buildings: 'BÃ¢timents',
        equipment: 'Ã‰quipements',
        housing: 'HÃ©bergements',
        agenda: 'Agenda',
        sport: 'Sport',
        domotique: 'Domotique',
        maintenance: 'Maintenance',
        cleaning: 'Nettoyage',
        people: 'Personnes',
        studies: 'Ã‰tudes',
        surveys: 'MÃ©trÃ©s',
        quoting: 'Chiffrage',
      chiffrage: 'Chiffrage',
        inventory: 'Stocks',
        purchasing: 'Achats',
        suppliers: 'Fournisseurs',
        documents: 'Documents',
        reports: 'Rapports',
        administration: 'Administration',
        administratif: 'Administratif',
      };
      breadcrumbs.push({ label: modules[part] || part, href: currentPath });
    });
    return breadcrumbs;
  }

  _handleSearch(query) {
    const q = String(query || '').trim().toLowerCase();
    if (!q) return;

    const flatten = (items, out = []) => {
      for (const item of items || []) {
        out.push(item);
        if (Array.isArray(item.children)) flatten(item.children, out);
      }
      return out;
    };

    const items = flatten(this.sidebar?.navigation || []);
    const match = items.find((item) => {
      const hay = `${item.name || ''} ${item.code || ''} ${item.route_path || ''}`.toLowerCase();
      return hay.includes(q);
    });

    if (match?.route_path) {
      this.router.navigate(match.route_path);
      return;
    }

    // Fallback: quelques routes communes
    const fallbacks = [
      { k: ['photo', 'photos', 'mÃ©dia', 'media'], path: '/photos' },
      { k: ['publier', 'publisher', 'publication', 'story', 'reel'], path: '/publisher' },
      { k: ['calendrier', 'community', 'cm'], path: '/community-manager/calendar' },
      { k: ['sport', 'garmin', 'activitÃ©'], path: '/sport' },
      { k: ['utilisateur', 'users'], path: '/administration/users' },
      { k: ['paramÃ¨tre', 'settings', 'rÃ©glage'], path: '/settings' },
    ];
    const fb = fallbacks.find((f) => f.k.some((k) => q.includes(k) || k.includes(q)));
    if (fb) this.router.navigate(fb.path);
  }

  async _handleLogout() {
    await authStore.logout();
    this.router.navigate('/login', { replace: true });
  }

  _handleProfileClick() {
    this.router.navigate('/profile', { replace: true });
  }

  _handleSettingsClick() {
    this.router.navigate('/settings', { replace: true });
  }

  _handleResize() {
    const isMobile = window.innerWidth <= 1199;
    const sidebar = document.getElementById('sidebar');
    if (sidebar) {
      sidebar.classList.toggle('sidebar--mobile-hidden', isMobile);
    }
    if (!isMobile) {
      this.mobileSidebar?.close();
    }
  }

  showLoading() {
    this.mainContent.setLoading(true);
  }

  showError(error) {
    this.mainContent.setError(error);
  }

  showContent(content) {
    this.mainContent.setContent(content);
  }

  showEmptyState(message, action = null) {
    this.mainContent.setEmptyState(message, action);
  }

  getMainContentElement() {
    return this.mainContent.element;
  }

  destroy() {
    this._authUnsubscribe?.();
    if (this._onModulesChanged) {
      window.removeEventListener('modules:changed', this._onModulesChanged);
    }
    this.sidebar?.destroy();
    this.header?.destroy();
    this.mainContent?.destroy();
    this.mobileSidebar?.close();
    window.removeEventListener('resize', this._handleResize.bind(this));
  }
}

