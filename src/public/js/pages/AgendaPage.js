import { authStore } from '../stores/auth.js';
import { notifyError } from '../utils/uiError.js';
import { toast as sharedToast } from '../components/Toast.js';
import { renderErrorState, renderLoadingState } from '../components/DataState.js';
import {
  autoAssignMyPresences,
  createExternalPresence,
  deletePresence,
  getAgendaPlanning,
  updatePresence,
  upsertMyPresence,
} from '../services/agendaApi.js';

const VIEW_LABELS = {
  week: 'Semaine',
  month: 'Mois',
};

const DAY_LABELS_SHORT = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
const DAY_LABELS_LONG = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
const MONTH_LABELS = [
  'Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin',
  'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre',
];

const SOURCE_BADGES = {
  user: 'inscription',
  external: 'externe',
  cleaning: 'volontaire',
  occupant: 'occupation',
};

const PERIOD_LABELS = {
  full: 'Journée',
  morning: 'Matin',
  afternoon: 'Après-midi',
  week: 'Toute la semaine',
};

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;',
  }[char]));
}

function toISODate(date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function parseISODate(value) {
  const raw = value instanceof Date ? value : String(value ?? '').slice(0, 10);
  if (raw instanceof Date) return new Date(raw.getFullYear(), raw.getMonth(), raw.getDate());
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(raw);
  if (!match) return new Date(NaN);
  return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
}

function addDays(date, days) {
  const next = new Date(date);
  next.setDate(next.getDate() + days);
  return next;
}

function startOfWeek(date) {
  const next = new Date(date);
  const weekday = next.getDay() === 0 ? 6 : next.getDay() - 1;
  next.setDate(next.getDate() - weekday);
  return next;
}

function startOfMonth(date) {
  return new Date(date.getFullYear(), date.getMonth(), 1);
}

function formatDayLabel(iso) {
  const date = parseISODate(iso);
  if (Number.isNaN(date.getTime()) || MONTH_LABELS[date.getMonth()] === undefined) {
    return 'Date inconnue';
  }
  return `${DAY_LABELS_LONG[date.getDay()]} ${date.getDate()} ${MONTH_LABELS[date.getMonth()].toLowerCase()} ${date.getFullYear()}`;
}

function weekdaysOfAnchor(anchor) {
  const monday = startOfWeek(anchor);
  const days = [];
  for (let i = 0; i < 5; i += 1) days.push(toISODate(addDays(monday, i)));
  return days;
}

export class AgendaPage {
  constructor(router) {
    this.router = router;
    this.element = null;
    this.view = (typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(max-width: 767px)').matches) ? 'week' : 'week';
    this.anchor = new Date();
    this.data = null;
    this.error = null;
    this.loading = true;
    this.openDay = null;
    this.openRoom = null;
    this.editCell = null;
    this.addPersonOpen = false;
    this.searchQuery = '';
    this.activeTab = 'mine'; // 'mine' or 'inscriptions'
    this.personWeekModal = null; // { personKey, person }
    this._authUnsubscribe = null;
  }

  async initialize() {
    // Déterminer l'onglet actif selon la route
    this.activeTab = this._getTabFromPath();
    await this.loadPlanning();
    if (!this._authUnsubscribe) {
      this._authUnsubscribe = authStore.subscribe(() => this.renderState());
    }
  }

  _getTabFromPath() {
    // Utilise l'URL complète (avec query params) pour détecter l'onglet
    const url = new URL(window.location.href);
    const tab = url.searchParams.get('tab');
    if (tab === 'inscriptions' || tab === 'settings') return tab;
    return url.pathname.includes('/inscriptions') ? 'inscriptions' : 'mine';
  }

  async loadPlanning() {
    this.error = null;
    this.loading = true;
    this.renderState();
    try {
      this.data = await getAgendaPlanning(this.view, toISODate(this.anchor));
      await this._maybeAutoAssign();
    } catch (error) {
      this.error = error;
    } finally {
      this.loading = false;
    }
    this.renderState();
  }

  async _maybeAutoAssign() {
    if (!this.data?.start_date || !this.data?.end_date) return;
    const key = `agenda:auto-assign:2:${this.view}:${toISODate(this.anchor)}`;
    if (sessionStorage.getItem(key)) return;
    try {
      const result = await autoAssignMyPresences(this.data.start_date, this.data.end_date);
      if (result && (result.created > 0 || result.skipped > 0)) {
        sessionStorage.setItem(key, '1');
      }
      if (result?.created > 0) {
        this.data = await getAgendaPlanning(this.view, toISODate(this.anchor));
      }
    } catch {
      // auto-assign best effort: sera retenté au prochain chargement
    }
  }

  render() {
    this.element = document.createElement('div');
    this.element.className = 'page-content agenda-page';
    this.renderState();
    return this.element;
  }

  destroy() {
    this._authUnsubscribe?.();
    this._authUnsubscribe = null;
    if (this.element) this.element.remove();
    this.element = null;
  }

  renderState() {
    if (!this.element) return;
    // Mettre à jour l'onglet actif selon l'URL courante (navigation onglets)
    this.activeTab = this._getTabFromPath();

    if (this.loading) {
      const isInscriptionsTab = this.activeTab === 'inscriptions';
      this.element.innerHTML = `
        <div class="page-header">
          <div class="page-header-left"><h1>${isInscriptionsTab ? 'Inscriptions' : 'Ma présence'}</h1><p class="page-subtitle">Présences dans les locaux Bureau.</p></div>
        </div>
        <div class="card">
          <div class="card-body">
            ${renderLoadingState('Chargement de l’agenda…')}
          </div>
        </div>`;
      return;
    }

    if (this.error) {
      this.element.innerHTML = `
        <div class="page-header">
          <div class="page-header-left"><h1>Ma présence</h1><p class="page-subtitle">Présences dans les locaux Bureau.</p></div>
        </div>
        <div class="card">
          <div class="card-body">
            ${renderErrorState(this.error?.message || 'Impossible de charger l’agenda', 'Réessayer')}
          </div>
        </div>`;
      this._bindCommon();
      return;
    }

    const data = this.data || {};
    const rooms = data.rooms || [];
    const days = data.days || [];
    const canManage = authStore.hasPermission('agenda.manage');
    const canSettings = authStore.hasAnyPermission(['agenda.settings', 'agenda.manage']);
    const freeDate = this._defaultFreeDate(days);

    const isMineTab = this.activeTab === 'mine';
    const isInscriptionsTab = this.activeTab === 'inscriptions';
    const isSettingsTab = this.activeTab === 'settings';

    this.element.innerHTML = `
      <div class="page-header agenda-header">
        <div class="page-header-left">
          <h1>${isInscriptionsTab ? 'Inscriptions' : 'Ma présence'}</h1>
          ${isInscriptionsTab || isMineTab ? '' : '<p class="page-subtitle">Planning par bureau et inscriptions libres.</p>'}
        </div>
<div class="page-header-right agenda-toolbar">
          <div class="agenda-nav" role="group" aria-label="Navigation">
            <button class="btn btn-secondary btn-sm" data-nav="prev" aria-label="Période précédente">‹</button>
            <button class="btn btn-secondary btn-sm" data-nav="today">Aujourd'hui</button>
            <button class="btn btn-secondary btn-sm" data-nav="next" aria-label="Période suivante">›</button>
          </div>
          <span class="agenda-period-label" aria-live="polite">${escapeHtml(this._periodLabel())}</span>
          <div class="agenda-views" role="group" aria-label="Vue">
            ${Object.entries(VIEW_LABELS).map(([value, label]) => `
              <button class="btn btn-sm ${this.view === value ? 'btn-primary' : 'btn-secondary'}" data-view="${value}" aria-pressed="${this.view === value}">${label}</button>
            `).join('')}
          </div>
          ${isInscriptionsTab ? `
          <div class="agenda-search-wrap">
            <label for="agenda-search" class="visually-hidden">Filtrer par nom</label>
            <input type="search" id="agenda-search" class="agenda-search" placeholder="Filtrer par nom..." value="${escapeHtml(this.searchQuery)}" aria-label="Filtrer par nom">
          </div>` : ''}
        </div>
      </div>

      ${rooms.length === 0 ? this._noRoomsHtml() : `
        <div role="tabpanel" id="panel-mine" aria-labelledby="tab-mine" ${isMineTab ? '' : 'hidden'}>
          <div class="agenda-mine-grid-wrapper">
            ${this._mineGridHtml(rooms)}
          </div>
        </div>

        <div role="tabpanel" id="panel-inscriptions" aria-labelledby="tab-inscriptions" ${isInscriptionsTab ? '' : 'hidden'}>
          <section class="card agenda-card" id="agenda-planning-section" aria-label="Planning des présences">
            ${this._planningBody(days)}
          </section>
          <section class="agenda-legend" aria-label="Légende">
            <span class="agenda-legend-item"><span class="agenda-dot agenda-dot--user"></span> inscription</span>
            <span class="agenda-legend-item"><span class="agenda-dot agenda-dot--external"></span> externe</span>
            <span class="agenda-legend-item"><span class="agenda-dot agenda-dot--cleaning"></span> volontaire</span>
            <span class="agenda-legend-item"><span class="agenda-dot agenda-dot--occupant"></span> occupation</span>
          </section>

          ${canManage ? `
          <section class="card agenda-section agenda-section--free" aria-labelledby="agenda-free-title">
            <header class="agenda-section-header">
              <div>
                <h2 id="agenda-free-title">Inscriptions</h2>
              </div>
            </header>
            <div class="card-body agenda-section-body">
              ${this._freeFormHtml(rooms, freeDate)}
            </div>
          </section>` : ''}
        </div>

        ${canSettings ? `
        <div role="tabpanel" id="panel-settings" aria-labelledby="tab-settings" ${isSettingsTab ? '' : 'hidden'}>
          <section class="card agenda-section" aria-labelledby="agenda-settings-title">
            <header class="agenda-section-header">
              <div>
                <h2 id="agenda-settings-title">Paramètres</h2>
                <p class="agenda-section-desc">Configuration du planning par bureau.</p>
              </div>
            </header>
            <div class="card-body">
              <div id="agenda-settings-content"></div>
            </div>
          </section>
        </div>` : ''}
      `}

      ${this.openDay ? this._dayPanelHtml(rooms) : ''}
      ${this.editCell ? this._cellEditorHtml(rooms) : ''}
      ${this.addPersonOpen ? this._addPersonModalHtml() : ''}
      ${this.personWeekModal ? this._personWeekModalHtml(rooms) : ''}
    `;

    this._bindCommon();
    if (rooms.length) {
      this._bindMineForm();
      this._bindPlanning();
      if (canManage) this._bindFreeForm();
    }
    if (this.openDay) this._bindDayPanel();
    if (this.editCell) this._bindCellEditor();
    if (this.addPersonOpen) this._bindAddPersonModal();
    if (this.personWeekModal) this._bindPersonWeekModal();
    if (isSettingsTab && canSettings) this._initSettingsTab();
  }

// Lignes communes à la matrice « Ma présence » et au modal planning semaine.
  _weekRowDefs() {
    return [
      { field: 'morning', label: 'Matin', bulk: true },
      { field: 'afternoon', label: 'Après-midi', bulk: true },
      { field: 'meal', label: 'Repas', bulk: false, sectionBreak: true },
      { field: 'desk', label: 'Poste', bulk: false },
    ];
  }

  // Ordre personnalisé des locaux + déduplication par nom court.
  _sortedUniqueRooms(rooms) {
    const roomOrder = ['CEBAZAT', 'RIOM', 'PUTEAUX'];
    const sortedRooms = [...rooms].sort((a, b) => {
      const aIdx = roomOrder.findIndex(o => a.name?.toUpperCase().includes(o) || a.building_name?.toUpperCase().includes(o));
      const bIdx = roomOrder.findIndex(o => b.name?.toUpperCase().includes(o) || b.building_name?.toUpperCase().includes(o));
      if (aIdx !== -1 && bIdx !== -1) return aIdx - bIdx;
      if (aIdx !== -1) return -1;
      if (bIdx !== -1) return 1;
      return (a.name || '').localeCompare(b.name || '');
    });

    // Dédupliquer par nom court (ex: CEBAZAT, RIOM, PUTEAUX)
    const seen = new Set();
    const uniqueRooms = [];
    for (const room of sortedRooms) {
      const shortName = this._getShortRoomName(room.building_name || room.name);
      if (!seen.has(shortName)) {
        seen.add(shortName);
        uniqueRooms.push(room);
      }
    }
    return uniqueRooms;
  }

  // Présence existante d'une personne pour un jour/local donné. Lit le tableau
  // fusionné person.presences — la même source que la grille d'inscription —
  // pour que modal et grille affichent exactement les mêmes présences.
  _findPersonPresence(person, date, roomId) {
    if (!person) return null;
    for (const entry of person.presences || []) {
      if (entry.date !== date) continue;
      if (String(entry.roomId) !== String(roomId)) continue;
      if (entry.presence?.is_remote) continue;
      // Une ligne utilisateur n'expose que ses propres présences (même filtre
      // que _presenceCovering) : les occupations fusionnées par nom ignorées.
      if (person.type === 'user' && entry.presence?.person_type !== 'user') continue;
      return entry.presence || null;
    }
    return null;
  }

  // Brouillon local du modal : état souhaité par jour/local, sans appel API.
  // La clé `${iso}|remote` porte la ligne « Télétravail » (sans local).
  _buildPersonWeekDraft(person) {
    const draft = {};
    const rooms = this.data?.rooms || [];
    const personEntries = person?.presences || [];
    for (const iso of this._mineGridDates()) {
      // Télétravail : seules les entrées utilisateur sans local (jour.remote).
      const remote = personEntries.find(entry =>
        entry.date === iso && entry.roomId == null && entry.presence?.person_type === 'user');
      const remotePeriod = remote ? (remote.period || 'full') : null;
      draft[`${iso}|remote`] = {
        morning: remotePeriod === 'morning' || remotePeriod === 'full',
        afternoon: remotePeriod === 'afternoon' || remotePeriod === 'full',
      };
      for (const room of rooms) {
        const presence = this._findPersonPresence(person, iso, room.id);
        const period = presence ? (presence.period || 'full') : null;
        draft[`${iso}|${room.id}`] = {
          morning: period === 'morning' || period === 'full',
          afternoon: period === 'afternoon' || period === 'full',
          meal: !!presence?.needs_meal,
          desk: !!presence?.needs_workstation,
        };
      }
    }
    return draft;
  }

  _presencePersonKey(presence) {
    return presence.person_type === 'user' && presence.person_id != null
      ? `user:${presence.person_id}`
      : `name:${this._normalizePersonName(presence.person_name)}`;
  }

  // État d'une case du modal : coché / cliquable / infobulle.
  _weekCellState({ iso, roomId, field, flags, half }) {
    const labels = { morning: 'Matin', afternoon: 'Après-midi', meal: 'Repas', desk: 'Poste', remote: 'Télétravail' };
    const inMonth = (this.data?.days || []).some(d => d.date === iso);
    const presence = this._findPersonPresence(this.personWeekModal?.person, iso, roomId);
    const willHavePresence = !!flags.morning || !!flags.afternoon;

    if (!inMonth) return { on: false, enabled: false, title: 'Hors mois affiché' };
    const locked = this._isLockedWeek(iso);
    // En semaine figée, la case reste cliquable pour afficher le message de blocage.
    if (presence && presence.id == null && !locked) return { on: false, enabled: false, title: 'Occupation en cours — non modifiable' };

    let state;

    if (field === 'morning' || field === 'afternoon') {
      state = { on: !!flags[field], enabled: true, title: labels[field] };
    } else if (field === 'remote') {
      // Télétravail : présence sans local, inscription possible comme sur site
      // (le serveur retire automatiquement la présence locale qui chevauche).
      const person = this.personWeekModal?.person;
      if (!person || person.type !== 'user' || person.personId == null) {
        state = { on: false, enabled: false, title: 'Télétravail réservé aux utilisateurs' };
      } else {
        const halfLabel = half === 'afternoon' ? 'après-midi' : 'matin';
        state = { on: !!flags.remote, enabled: true, title: `Télétravail ${halfLabel}` };
      }
    } else {
      // Repas / poste : cliquables dès que la personne sera présente ce jour-là
      // (la présence locale suffit ; en télétravail il n'y a pas de présence locale).
      // Le repas est unique par jour : le serveur le migre sur la case cochée.
      const title = field === 'desk' ? 'Poste de travail' : 'Repas';
      state = {
        on: willHavePresence && !!flags[field],
        enabled: willHavePresence,
        title: willHavePresence ? title : 'Sélectionnez d’abord une présence ce jour-là',
      };
    }

    // Semaine verrouillée : l'inscription existante reste affichée (coches
    // conservées), la case n'est plus modifiable mais reste cliquable :
    // le handler affiche alors le message de blocage.
    if (locked) return { ...state, enabled: false, locked: true, title: this._lockedPlanningMessage() };
    return state;
  }

  _noRoomsHtml() {
    return `
      <div class="card">
        <div class="card-body agenda-empty">
          <h2>Aucun local Bureau</h2>
          <p>Définissez un local avec un type d’utilisation « Bureau » (ou « Bureaux ») dans le module Bâtiments pour l’afficher ici.</p>
        </div>
      </div>`;
  }

  _periodLabel() {
    const days = this.data?.days || [];
    if (!days.length) return '';
    const start = parseISODate(days[0].date);
    const end = parseISODate(days[days.length - 1].date);
    if (this.view === 'week') {
      return `Semaine du ${start.getDate()} ${MONTH_LABELS[start.getMonth()].toLowerCase()} au ${end.getDate()} ${MONTH_LABELS[end.getMonth()].toLowerCase()} ${end.getFullYear()}`;
    }
    return `${MONTH_LABELS[start.getMonth()]} ${start.getFullYear()}`;
  }

  _mineGridDates() {
    const days = (this.data?.days || [])
      .map(day => typeof day === 'string' ? day : day?.date)
      .map(value => String(value ?? '').slice(0, 10))
      .filter(value => !Number.isNaN(parseISODate(value).getTime()));
    if (days.length) {
      // En mode mois, ne garder que du Lundi au Vendredi
      if (this.view === 'month') return days.filter(iso => {
        const date = parseISODate(iso);
        return date.getDay() !== 0 && date.getDay() !== 6; // exclure Dimanche et Samedi
      });
    }
    return weekdaysOfAnchor(this.view === 'week' ? this.anchor : new Date());
  }

  _isAfterWeekend(iso, dates) {
    const index = dates.indexOf(iso);
    if (index <= 0) return false;
    const previous = parseISODate(dates[index - 1]);
    const current = parseISODate(iso);
    const previousDay = Date.UTC(previous.getFullYear(), previous.getMonth(), previous.getDate());
    const currentDay = Date.UTC(current.getFullYear(), current.getMonth(), current.getDate());
    return (currentDay - previousDay) > 24 * 60 * 60 * 1000;
  }

  _minePresenceForDate(iso, roomId = null) {
    const day = (this.data?.days || []).find(d => d.date === iso);
    if (!day) return null;
    if (roomId != null) {
      for (const room of day.rooms || []) {
        if (String(room.room_id) !== String(roomId)) continue;
        return (room.presences || []).find(p => p.is_mine && p.person_type === 'user') || null;
      }
      return null;
    }
    return this._myPresence(day);
  }

  _mineRemoteForDate(iso) {
    const day = (this.data?.days || []).find(d => d.date === iso);
    if (!day) return null;
    return (day.remote || []).find(p => p.is_mine && p.person_type === 'user') || null;
  }

  // Un seul repas par jour : vrai si un autre local a déjà le repas ce jour-là.
  _otherMealOnDay(iso, roomId) {
    const day = (this.data?.days || []).find(d => d.date === iso);
    if (!day) return false;
    return (day.rooms || []).some(room =>
      String(room.room_id) !== String(roomId) &&
      (room.presences || []).some(p => p.is_mine && p.person_type === 'user' && p.needs_meal));
  }

  _mineGridHtml(rooms) {
    // Ordre personnalisé : CEBAZAT, RIOM, PUTEAUX
    const roomOrder = ['CEBAZAT', 'RIOM', 'PUTEAUX'];
    const sortedRooms = [...rooms].sort((a, b) => {
      const aIdx = roomOrder.findIndex(o => a.name?.toUpperCase().includes(o) || a.building_name?.toUpperCase().includes(o));
      const bIdx = roomOrder.findIndex(o => b.name?.toUpperCase().includes(o) || b.building_name?.toUpperCase().includes(o));
      if (aIdx !== -1 && bIdx !== -1) return aIdx - bIdx;
      if (aIdx !== -1) return -1;
      if (bIdx !== -1) return 1;
      return (a.name || '').localeCompare(b.name || '');
    });

    // Dédupliquer par nom court (ex: CEBAZAT, RIOM, PUTEAUX)
    const seen = new Set();
    const uniqueRooms = [];
    for (const room of sortedRooms) {
      const shortName = this._getShortRoomName(room.building_name || room.name);
      if (!seen.has(shortName)) {
        seen.add(shortName);
        uniqueRooms.push(room);
      }
    }

    const dates = this._mineGridDates();
    const today = toISODate(new Date());
    const hasMine = dates.some(iso => this._minePresenceForDate(iso));
    const rowDefs = [
      { field: 'morning', label: 'Matin', bulk: true },
      { field: 'afternoon', label: 'Après-midi', bulk: true },
      { field: 'meal', label: 'Repas', bulk: false, sectionBreak: true },
      { field: 'desk', label: 'Poste', bulk: true },
    ];

    const isMonth = this.view === 'month';
    return `
      <div class="agenda-mine-scroll">
        <div class="agenda-mine-matrix ${isMonth ? 'agenda-mine-matrix--month' : ''}" style="--mine-days: ${dates.length}; --mine-room-rows: ${rowDefs.length}">
          <div class="agenda-mine-matrix-head">
            <span class="agenda-mine-matrix-corner"></span>
            <span class="agenda-mine-matrix-option"></span>
            ${dates.map(iso => {
              const date = parseISODate(iso);
              return `
                <span class="agenda-mine-matrix-day ${iso === today ? 'is-today' : ''} ${this._isLockedWeek(iso) ? 'is-locked' : ''} ${this._isAfterWeekend(iso, dates) ? 'is-after-weekend' : ''}">
                  <span class="agenda-mine-day-name">${DAY_LABELS_SHORT[date.getDay() === 0 ? 6 : date.getDay() - 1]}</span>
                  <span class="agenda-mine-day-num">${date.getDate()}</span>
                </span>`;
            }).join('')}
            <span class="agenda-mine-matrix-actions-head"></span>
          </div>
          ${uniqueRooms.map((room, roomIndex) => rowDefs.map((row, rowIndex) => `
            <div class="agenda-mine-matrix-row ${rowIndex === 0 ? 'is-room-start' : ''} ${rowIndex === rowDefs.length - 1 ? 'is-room-end' : ''} ${row.sectionBreak ? 'is-section-break' : ''} ${roomIndex > 0 && rowIndex === 0 ? 'is-room-separator' : ''}">
              ${rowIndex === 0
                ? `<span class="agenda-mine-matrix-room${roomIndex > 0 ? ' is-not-first' : ''}">${escapeHtml(this._getShortRoomName(room.name))}</span>`
                : ''}
              <span class="agenda-mine-matrix-label">${row.label}</span>
              ${dates.map(iso => {
                const inMonth = (this.data?.days || []).some(d => d.date === iso);
                const mine = this._minePresenceForDate(iso, room.id);
                const inRoom = !!mine;
                const period = inRoom ? (mine.period || 'full') : null;
                let on = false;
                let enabled = inMonth;
                let lockedCell = false;
                let title = row.label;
                if (!inMonth) {
                  title = 'Hors mois affiché';
                } else if (row.field === 'morning') on = period === 'morning' || period === 'full';
                else if (row.field === 'afternoon') on = period === 'afternoon' || period === 'full';
                else if (row.field === 'desk') {
                  on = inRoom && !!mine.needs_workstation;
                  enabled = inRoom;
                  title = enabled ? 'Poste de travail' : 'Sélectionnez d’abord une présence ce jour-là';
                } else {
                  on = inRoom && !!mine.needs_meal;
                  enabled = inRoom;
                  title = enabled ? 'Repas' : 'Sélectionnez d’abord une présence ce jour-là';
                }
                // Semaine verrouillée : la présence reste visible, la case n'est
                // plus modifiable mais reste cliquable pour afficher le message.
                if (inMonth && this._isLockedWeek(iso)) {
                  enabled = false;
                  lockedCell = true;
                  title = this._lockedPlanningMessage();
                }
                return `
                    <button type="button" class="agenda-mine-cell ${on ? 'is-on' : ''} ${this._isLockedWeek(iso) ? 'is-locked' : ''} ${this._isAfterWeekend(iso, dates) ? 'is-after-weekend' : ''} ${row.field === 'desk' ? 'agenda-mine-cell--desk' : ''} ${row.field === 'meal' ? 'agenda-mine-cell--meal' : ''}"
                    data-mine-toggle="${row.field}" data-room-id="${room.id}" data-date="${iso}"
                    aria-pressed="${on}" ${enabled || lockedCell ? '' : 'disabled'}
                    aria-label="${row.label} — ${escapeHtml(formatDayLabel(iso))} — ${escapeHtml(room.name)}"
                    title="${escapeHtml(title)}"></button>`;
              }).join('')}
              ${row.bulk
                ? `<button type="button" class="btn btn-secondary btn-sm agenda-mine-bulk" data-mine-bulk="${row.field}" data-room-id="${room.id}">Tout</button>`
                : '<span class="agenda-mine-matrix-spacer"></span>'}
            </div>
          `).join('')).join('')}
          <div class="agenda-mine-matrix-row is-room-start is-room-end is-room-separator">
            <span class="agenda-mine-matrix-room agenda-mine-matrix-room--remote is-not-first">TÉLÉTRAVAIL</span>
            <span class="agenda-mine-matrix-label"></span>
            ${dates.map(iso => {
              const inMonth = (this.data?.days || []).some(d => d.date === iso);
              const mine = this._mineRemoteForDate(iso);
              const period = mine ? (mine.period || 'full') : null;
              const halves = ['morning', 'afternoon'].map(half => {
                const on = inMonth && (period === 'full' || period === half);
                let enabled = inMonth;
                let lockedCell = false;
                let title = half === 'morning' ? 'Télétravail le matin' : 'Télétravail l\u2019après-midi';
                if (!inMonth) title = 'Hors mois affiché';
                // Semaine verrouillée : la présence reste visible, la case n'est
                // plus modifiable mais reste cliquable pour afficher le message.
                else if (this._isLockedWeek(iso)) {
                  enabled = false;
                  lockedCell = true;
                  title = this._lockedPlanningMessage();
                }
                const halfLabel = half === 'morning' ? 'matin' : 'après-midi';
                return `
                  <button type="button" class="agenda-mine-cell agenda-mine-cell--remote ${on ? 'is-on' : ''} ${this._isLockedWeek(iso) ? 'is-locked' : ''} ${this._isAfterWeekend(iso, dates) ? 'is-after-weekend' : ''} agenda-mine-cell--half"
                    data-mine-toggle="remote" data-half="${half}" data-date="${iso}"
                    aria-pressed="${on}" ${enabled || lockedCell ? '' : 'disabled'}
                    aria-label="Télétravail ${halfLabel} — ${escapeHtml(formatDayLabel(iso))}"
                    title="${escapeHtml(title)}"></button>`;
              }).join('');
              const tags = ['morning', 'afternoon'].map(half => `
                <span class="agenda-mine-cell-tag">${isMonth ? (half === 'morning' ? 'M' : 'A') : (half === 'morning' ? 'Matin' : 'Après-midi')}</span>`).join('');
              return `<span class="agenda-mine-cell-group" role="group" aria-label="Télétravail — ${escapeHtml(formatDayLabel(iso))}">
                <span class="agenda-mine-cell-tags" aria-hidden="true">${tags}</span>
                <span class="agenda-mine-cell-halves">${halves}</span>
              </span>`;
            }).join('')}
            <span class="agenda-mine-matrix-spacer"></span>
          </div>
        </div>
      </div>
      <div class="agenda-mine-footer">
        ${hasMine ? '<button class="btn btn-secondary" type="button" data-action="clear-mine">Annuler ma présence</button>' : ''}
      </div>`;
  }

  _freeFormHtml(rooms, freeDate) {
    return `
      <form class="agenda-free-form" data-agenda-free>
        <div class="agenda-free-grid">
          <label class="form-control-wrap">
            <span>Prénom</span>
            <input class="form-control" name="external_firstname" placeholder="Prénom" maxlength="100">
            <span>Nom</span>
            <input class="form-control" name="external_name" placeholder="Nom" maxlength="200">
          </label>
          <label class="form-control-wrap">
            <span>Local</span>
            <select class="form-control" name="room_id" required>
              <option value="">Choisir un local…</option>
              ${rooms.map(room => `<option value="${room.id}">${escapeHtml(room.name)}${room.building_name ? ` — ${escapeHtml(room.building_name)}` : ''}</option>`).join('')}
            </select>
          </label>
          <label class="form-control-wrap">
            <span>Date</span>
            <input class="form-control" type="date" name="presence_date" value="${freeDate}" required>
          </label>
          <label class="form-control-wrap">
            <span>Période</span>
            <select class="form-control" name="period">
              <option value="full">Journée</option>
              <option value="morning">Matin</option>
              <option value="afternoon">Après-midi</option>
            </select>
          </label>
          <label class="agenda-check agenda-free-desk">
            <input type="checkbox" name="needs_workstation">
            <span>Poste de travail</span>
          </label>
          <div class="agenda-free-actions">
            <button class="btn btn-primary" type="submit">Ajouter l’inscription</button>
          </div>
        </div>
      </form>`;
  }

  _defaultFreeDate(days) {
    const today = toISODate(new Date());
    if (days.some(d => d.date === today)) return today;
    if (days.length) {
      const todayDow = new Date().getDay();
      if (todayDow === 0 || todayDow === 6) return days[0].date;
      return days[0].date;
    }
    return today;
  }

  _planningBody(days) {
    const dates = this._mineGridDates();
    let people = this._peopleList();
    // Filtre par nom
    if (this.searchQuery) {
      const q = this.searchQuery.toLowerCase();
      people = people.filter(p => p.name.toLowerCase().includes(q));
    }
    const dayByIso = new Map(days.map(day => [day.date, day]));
    const today = toISODate(new Date());
    const isMonth = this.view === 'month';
    const canManage = authStore.hasPermission('agenda.manage');

    if (!people.length) {
      return '<div class="card-body agenda-empty"><p class="agenda-none">Aucune inscription sur cette période.</p></div>';
    }

    const head = `
      <thead>
        <tr>
          <th class="agenda-team-head" rowspan="2" scope="col"><span class="visually-hidden">Equipe</span></th>
          <th class="agenda-room-head agenda-corner" rowspan="2" scope="col">Personne</th>
          ${dates.map((iso, di) => {
            const dayDate = parseISODate(iso);
            const known = dayByIso.has(iso);
            return `<th class="agenda-day-head ${iso === today ? 'is-today' : ''} ${this._isAfterWeekend(iso, dates) ? 'is-after-weekend' : ''} ${di === 0 ? 'agenda-day-first' : ''} ${di === dates.length - 1 ? 'agenda-day-last' : ''}" colspan="2" scope="col" ${known ? `data-day="${iso}"` : ''} title="${escapeHtml(formatDayLabel(iso))}">
              <span class="agenda-day-name">${DAY_LABELS_SHORT[(dayDate.getDay() + 6) % 7]}</span>
              <span class="agenda-day-num">${dayDate.getDate()}</span>
            </th>`;
          }).join('')}
        </tr>
        <tr>
          ${dates.map((iso, di) => `<th class="agenda-half-subhead ${this._isAfterWeekend(iso, dates) ? 'is-after-weekend' : ''} ${di === 0 ? 'agenda-half-first' : ''}" scope="col">${isMonth ? 'M' : 'Matin'}</th><th class="agenda-half-subhead agenda-half-last" scope="col">${isMonth ? 'AM' : 'Après-midi'}</th>`).join('')}
        </tr>
      </thead>`;

    const sections = this._planningSections(people);

    const personRows = sections.flatMap((section, idx) => section.people.map((person, pi) => {
      const personCells = dates.map((iso, dayIndex) => ['morning', 'afternoon']
        .map(half => this._personCellHtml(person, iso, half, canManage, isMonth, dayIndex))
        .join('')).join('');
      const teamCell = pi === 0
        ? `<th class="agenda-team-cell agenda-team-${idx % 6}" rowspan="${section.people.length}" scope="rowgroup"><span class="agenda-team-name">${escapeHtml(section.label)}</span></th>`
        : '';
      return `
      <tr class="agenda-section-${idx % 2 === 0 ? 'even' : 'odd'} agenda-person-row agenda-team-${idx % 6}" data-person-key="${escapeHtml(person.key)}" style="cursor: pointer;">
        ${teamCell}
        <th class="agenda-room-head agenda-person-head" scope="row" title="${escapeHtml(person.meta)}">
          <span class="agenda-room-name">${escapeHtml(person.name)}${person.isMine ? ' (moi)' : ''}</span>
          <span class="agenda-room-meta">${escapeHtml(person.meta)}</span>
        </th>
        ${personCells}
      </tr>`;
    })).join('');

    return `
      <div class="agenda-scroll">
        <table class="agenda-table agenda-table--people ${isMonth ? 'agenda-table--people-month' : ''}" role="grid" aria-label="Planning des inscrits">
          ${head}
          <tbody>${personRows}</tbody>
        </table>
      </div>`;
  }

  // Catégories du planning : groupes dans l'ordre reçu (arbre puis
  // alphabétique), libellé = description du groupe, puis "Autres".
  _planningSections(people) {
    const groups = this.data?.planning_groups || [];
    const byGroup = new Map();
    for (const person of people) {
      if (person.groupId == null) continue;
      const groupId = Number(person.groupId);
      if (!Number.isFinite(groupId)) continue;
      if (!byGroup.has(groupId)) byGroup.set(groupId, []);
      byGroup.get(groupId).push(person);
    }

    const sections = [];
    const handled = new Set();
    for (const group of groups) {
      const groupId = Number(group.id);
      if (handled.has(groupId)) continue;
      handled.add(groupId);
      const members = byGroup.get(groupId);
      if (!members || !members.length) continue;
      byGroup.delete(groupId);
      sections.push({
        groupId,
        label: group.description || group.name,
        depth: group.depth || 0,
        people: members,
      });
    }

    // Personnes sans groupe ou dont le groupe n'est plus cochée.
    const others = people.filter(person => {
      if (person.groupId == null) return true;
      return byGroup.has(Number(person.groupId));
    });
    if (others.length) {
      sections.push({ groupId: 'others', label: 'Autres', depth: 0, people: others });
    }
    return sections;
  }

  _personCellHtml(person, iso, half, canManage, isMonth, dayIndex) {
    const inPeriod = (this.data?.days || []).some(day => day.date === iso);
    const editable = inPeriod && this._canEditPerson(person, canManage);
    const entry = this._presenceCovering(person, iso, half);
    const remote = (this.data?.days || [])
      .find(day => day.date === iso)?.remote
      ?.find(presence => person.type === 'user' &&
        this._presencePersonKey(presence) === person.key &&
        (presence.period === 'full' || presence.period === half));
    const isRemote = !!remote && (!entry || entry.presence?.person_type !== 'user');
    const halfLabel = half === 'morning' ? 'Matin' : 'Après-midi';
    const details = [];
    let label = '';
    if (entry) {
      const room = this._roomById(entry.roomId);
      label = room ? room.name : (SOURCE_BADGES[person.type] || '');
      details.push(`${person.name} — ${formatDayLabel(iso)} · ${halfLabel}`);
      details.push(`Local : ${label}`);
      if (entry.presence.needs_workstation) details.push('Poste');
      if (entry.presence.needs_meal) details.push('Repas');
    } else if (editable) {
      details.push(`Inscrire ${person.name} — ${formatDayLabel(iso)} · ${halfLabel}`);
    }
    const title = details.join(' · ') || `${person.name} — ${formatDayLabel(iso)} · ${halfLabel}`;
    if (isMonth) {
      const laptopSvg = '<svg class="agenda-mini-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><rect x="3" y="4" width="18" height="12" rx="1"/><path d="M2 20h20"/></svg>';
      const plateSvg = '<svg class="agenda-mini-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/></svg>';
      return `
      <td class="agenda-cell agenda-cell--${half} ${half === 'morning' && this._isAfterWeekend(iso, this._mineGridDates()) ? 'is-after-weekend ' : ''}${dayIndex === 0 ? 'agenda-cell--day-first ' : ''}${entry ? 'has-presence' : ''}${isRemote ? ' is-remote' : ''}">
        <span class="agenda-cell-btn agenda-people-cell ${entry ? 'has-presence' : 'is-empty'} is-compact"
          title="${escapeHtml(title)}"
          aria-label="${escapeHtml(title)}">
          ${isRemote
            ? '<span class="agenda-remote-marker" aria-label="Télétravail">T</span>'
            : entry
            ? `<span class="agenda-people-cell-icons">${entry.presence.needs_meal ? plateSvg : ''}${entry.presence.needs_workstation ? laptopSvg : ''}</span>`
            : ''}
        </span>
      </td>`;
    }
    return `
      <td class="agenda-cell agenda-cell--${half} ${half === 'morning' && this._isAfterWeekend(iso, this._mineGridDates()) ? 'is-after-weekend ' : ''}${dayIndex === 0 ? 'agenda-cell--day-first ' : ''}${entry ? 'has-presence' : ''}${isRemote ? ' is-remote' : ''}">
        <span class="agenda-cell-btn agenda-people-cell ${entry ? 'has-presence' : 'is-empty'}"
          title="${escapeHtml(title)}"
          aria-label="${escapeHtml(title)}">
          ${isRemote
            ? '<span class="agenda-remote-marker" aria-label="Télétravail">T</span>'
            : entry
            ? `<span class="agenda-people-cell-room">${escapeHtml(label)}</span>${entry.presence.needs_meal ? '<span class="agenda-people-cell-flag">repas</span>' : ''}${entry.presence.needs_workstation ? '<span class="agenda-people-cell-flag">poste</span>' : ''}`
            : ''}
        </span>
      </td>`;
  }

  _peopleList() {
    const byKey = new Map();
    const usersByCanon = new Map();
    // Clé de nom fusionnable : sans accents ni casse, mots triés, pour que
    // "Prénom Nom" (présences utilisateur) et "NOM Prénom" (occupation,
    // volontariat, groupes) désignent la même personne.
    const canonName = name => String(name ?? '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .split(/[^\p{L}\p{N}]+/u)
      .filter(Boolean)
      .sort()
      .join(' ');
    const nameKey = name => canonName(name) || this._normalizePersonName(name);
    // Une seule ligne par personne : les utilisateurs sont rapprochés par
    // identifiant, les autres types (occupation, volontariat, externe) par
    // nom fusionnable.
    const personKey = (type, personId, name) =>
      type === 'user' && personId != null
        ? `user:${personId}`
        : `name:${nameKey(name)}`;
    const rememberUser = (row, name) => {
      const canon = canonName(name);
      if (canon && !usersByCanon.has(canon)) usersByCanon.set(canon, row);
    };
    const ensure = (type, personId, name, isMine, date, roomId, period, presence) => {
      const key = personKey(type, personId, name);
      const existing = byKey.get(key);
      if (existing) {
        existing.presences.push({ date, roomId, period, presence });
        if (isMine) existing.isMine = true;
        existing.sourceTypes.add(type);
        return;
      }
      // Parse "Prénom Nom" -> lastName, firstName
      const parts = name.trim().split(/\s+/);
      const firstName = parts.length > 1 ? parts.slice(0, -1).join(' ') : '';
      const lastName = parts.length > 0 ? parts[parts.length - 1] : name;
      const row = {
        normName: canonName(name),
        displayName: name,
        type: type === 'user' ? 'user' : type,
        personId: personId ?? null,
        isMine: isMine || false,
        lastName,
        firstName,
        sourceTypes: new Set([type]),
        presences: [{ date, roomId, period, presence }],
      };
      byKey.set(key, row);
      if (row.type === 'user' && row.personId != null) rememberUser(row, name);
    };
    for (const day of this.data?.days || []) {
      for (const counter of day.rooms || []) {
        for (const presence of counter.presences || []) {
          ensure(presence.person_type, presence.person_id, presence.person_name, presence.is_mine,
            day.date, counter.room_id ?? presence.room_id ?? null, presence.period || 'full', presence);
        }
      }
      for (const presence of day.remote || []) {
        ensure(presence.person_type, presence.person_id, presence.person_name, presence.is_mine,
          day.date, null, presence.period || 'full', presence);
      }
      for (const presence of day.integrated || []) {
        ensure(presence.person_type, presence.person_id, presence.person_name, false,
          day.date, presence.room_id ?? null, presence.period || 'full', presence);
      }
    }
    // Membres des groupes cochés dans les paramètres du module : lignes
    // affichées même sans présence renseignée, rattachées à leur catégorie.
    const currentUserId = authStore.currentUser?.id;
    for (const member of this.data?.planning_people || []) {
      const groupId = member.group_id ?? null;
      const key = personKey('user', member.person_id, member.name);
      const existing = byKey.get(key);
      if (existing) {
        // Une seule ligne par personne : rattachée au premier groupe.
        if (existing.groupId == null && groupId != null) existing.groupId = Number(groupId);
        // Mettre à jour lastName/firstName avec les valeurs fiables du backend
        if (member.last_name != null) existing.lastName = member.last_name;
        if (member.first_name != null) existing.firstName = member.first_name;
        if (member.name) existing.displayName = member.name;
        if (member.person_id === currentUserId) existing.isMine = true;
        continue;
      }
      const row = {
        normName: canonName(member.name),
        displayName: member.name,
        type: 'user',
        personId: member.person_id ?? null,
        isMine: member.person_id === currentUserId,
        groupId: groupId != null ? Number(groupId) : null,
        lastName: member.last_name ?? '',
        firstName: member.first_name ?? '',
        sourceTypes: new Set(['group']),
        presences: [],
      };
      byKey.set(key, row);
      rememberUser(row, member.name);
    }
    // Doublons de nom/prénom : les lignes d'occupation, de volontariat ou
    // externes portant le même nom qu'un utilisateur sont fusionnées dans sa
    // ligne (les présences suivent la personne, pas la catégorie d'origine).
    for (const [key, row] of [...byKey.entries()]) {
      if (key.startsWith('user:')) continue;
      const target = usersByCanon.get(row.normName);
      if (!target || target === row) continue;
      target.presences.push(...row.presences);
      if (row.isMine) target.isMine = true;
      for (const source of row.sourceTypes) target.sourceTypes.add(source);
      if (target.groupId == null && row.groupId != null) target.groupId = row.groupId;
      byKey.delete(key);
    }
    const planningGroupByUserId = new Map(
      (this.data?.planning_people || [])
        .filter(member => member.person_id != null && member.group_id != null)
        .map(member => [String(member.person_id), Number(member.group_id)])
    );
    const people = [...byKey.values()]
      .sort((a, b) => {
        const lnA = (a.lastName || '').localeCompare(b.lastName || '', 'fr');
        if (lnA !== 0) return lnA;
        return (a.firstName || '').localeCompare(b.firstName || '', 'fr');
      })
      .map(p => ({
        key: `${p.type}:${p.personId ?? p.displayName}`,
        name: p.displayName,
        type: p.type,
        personId: p.personId,
        isMine: p.isMine,
        groupId: p.personId != null && planningGroupByUserId.has(String(p.personId))
          ? planningGroupByUserId.get(String(p.personId))
          : (p.groupId != null ? Number(p.groupId) : null),
        meta: p.presences.length ? (SOURCE_BADGES[p.type] || p.type) : 'groupe',
        sourceTypes: p.sourceTypes,
        presences: p.presences,
      }));
    return people;
  }

  _normalizePersonName(name) {
    return String(name ?? '').toLowerCase().trim().replace(/\s+/g, ' ');
  }

  _getShortRoomName(name) {
    if (!name) return '';
    // Prendre seulement la première partie avant " - " ou le premier mot
    const parts = name.split(' - ');
    return parts[0].trim().split(/\s+/)[0];
  }

  _presenceCovering(person, iso, half) {
    const candidates = person.presences.filter(entry => entry.date === iso &&
      !entry.presence?.is_remote && (entry.period === 'full' || entry.period === half) &&
      (person.type !== 'user' || entry.presence?.person_type === 'user'));
    // Une inscription Agenda utilisateur est prioritaire sur une occupation
    // injectée par le module Hébergement pour la même personne et le même créneau.
    return candidates.sort((a, b) => {
      const priority = entry => entry.presence?.person_type === 'user' ? 0 : 1;
      return priority(a) - priority(b);
    })[0] || null;
  }

  _canEditPerson(person, canManage = authStore.hasPermission('agenda.manage')) {
    if (person.type === 'external') return canManage;
    if (person.type !== 'user') return false;
    return canManage || person.isMine;
  }

  _roomById(roomId) {
    if (roomId == null) return null;
    return (this.data?.rooms || []).find(room => String(room.id) === String(roomId)) || null;
  }

  _cellEditorHtml(rooms) {
    const person = this._peopleList().find(item => item.key === this.editCell.key);
    if (!person) return '';
    const { date, half } = this.editCell;
    const halfLabel = half === 'morning' ? 'Matin' : 'Après-midi';
    const entry = this._presenceCovering(person, date, half);
    const editable = this._canEditPerson(person);
    const selectedRoomId = entry?.roomId ?? rooms[0]?.id ?? null;
    const entryRoom = entry ? this._roomById(entry.roomId) : null;
    const entryLabel = entry ? (entryRoom ? entryRoom.name : (SOURCE_BADGES[person.type] || '')) : '';

    return `
      <div class="modal-overlay open agenda-cell-overlay" data-action="close-cell">
        <div class="modal open agenda-day-modal" role="dialog" aria-modal="true" aria-label="Inscription">
          <div class="modal-content agenda-day-modal-content">
            <div class="modal-header agenda-day-header">
              <div class="agenda-day-header-text">
                <span class="agenda-eyebrow">INSCRIPTION</span>
                <h2>${escapeHtml(person.name)} · ${halfLabel}</h2>
                <p class="agenda-day-totals">${escapeHtml(formatDayLabel(date))}${entry ? ` — ${escapeHtml(entryLabel)}` : ' — aucune inscription'}</p>
              </div>
              <button type="button" class="modal-close" data-action="close-cell" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body agenda-day-body">
              ${editable ? `
                <form data-agenda-cell-form>
                  <div class="agenda-cell-form-grid">
                    <label class="form-control-wrap">
                      <span>Local</span>
                      <select class="form-control" name="room_id" required>
                        ${rooms.map(room => `
                          <option value="${room.id}" ${String(selectedRoomId) === String(room.id) ? 'selected' : ''}>
                            ${escapeHtml(room.name)}${room.building_name ? ` — ${escapeHtml(room.building_name)}` : ''}
                          </option>`).join('')}
                      </select>
                    </label>
                    <label class="agenda-check">
                      <input type="checkbox" name="needs_workstation" ${entry?.presence.needs_workstation ? 'checked' : ''}>
                      <span>Poste de travail</span>
                    </label>
                    <label class="agenda-check">
                      <input type="checkbox" name="needs_meal" ${entry?.presence.needs_meal ? 'checked' : ''}>
                      <span>Repas</span>
                    </label>
                  </div>
                  ${entry?.presence.period === 'full'
                    ? '<p class="agenda-field-help">Cette personne est inscrite toute la journée : le changement de local s’applique à la journée entière, sinon seule la période affichée est retirée.</p>'
                    : ''}
                </form>`
              : `
                <p class="agenda-none">${entry ? `Inscription : ${escapeHtml(entryLabel)}` : 'Aucune inscription sur ce créneau.'}</p>
                <p class="agenda-field-help">Lecture seule : seuls les gestionnaires de l’agenda peuvent modifier cette ligne.</p>
              `}
            </div>
            <div class="modal-footer agenda-day-footer">
              ${editable && entry ? '<button class="btn btn-danger" type="button" data-action="remove-cell">Retirer</button>' : ''}
              <button class="btn btn-secondary" type="button" data-action="close-cell">Annuler</button>
              ${editable ? '<button class="btn btn-primary" type="button" data-action="save-cell">Enregistrer</button>' : ''}
            </div>
          </div>
        </div>
      </div>`;
  }

  _addPersonModalHtml() {
    const canManage = authStore.hasPermission('agenda.manage');
    if (!canManage) return '';
    const today = toISODate(new Date());
    const futureDays = (this.data?.days || [])
      .filter(d => d.date >= today)
      .map(d => d.date);
    if (!futureDays.length) return '';
    const userOptions = (authStore.currentUser?.permissions || [])
      .includes('agenda.access')
      ? '' : '';
    return `
      <div class="modal-overlay open agenda-add-person-overlay" data-action="close-add-person">
        <div class="modal open agenda-day-modal" role="dialog" aria-modal="true" aria-label="Ajouter une personne">
          <div class="modal-content agenda-day-modal-content">
            <div class="modal-header agenda-day-header">
              <div class="agenda-day-header-text">
                <span class="agenda-eyebrow">AJOUTER UNE PERSONNE</span>
                <h2>Inscrire au planning</h2>
              </div>
              <button type="button" class="modal-close" data-action="close-add-person" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body agenda-day-body">
              <form data-agenda-add-person-form>
                <div class="agenda-add-person-grid">
                  <label class="form-control-wrap">
                    <span>Personne</span>
                    <select class="form-control" name="user_id" required>
                      <option value="">Choisir un utilisateur…</option>
                    </select>
                  </label>
                  <label class="form-control-wrap">
                    <span>Date</span>
                    <input class="form-control" type="date" name="presence_date" value="${futureDays[0]}" min="${today}" required>
                  </label>
                  <label class="form-control-wrap">
                    <span>Période</span>
                    <select class="form-control" name="period" required>
                      <option value="morning">Matin</option>
                      <option value="afternoon">Après-midi</option>
                      <option value="full">Journée</option>
                    </select>
                  </label>
                  <label class="form-control-wrap">
                    <span>Local</span>
                    <select class="form-control" name="room_id" required>
                      <option value="">Choisir un local…</option>
                      ${(this.data?.rooms || []).map(room => `
                        <option value="${room.id}">${escapeHtml(room.name)}${room.building_name ? ` — ${escapeHtml(room.building_name)}` : ''}</option>`).join('')}
                    </select>
                  </label>
                  <label class="agenda-check">
                    <input type="checkbox" name="needs_workstation">
                    <span>Poste de travail</span>
                  </label>
                  <label class="agenda-check">
                    <input type="checkbox" name="needs_meal">
                    <span>Repas</span>
                  </label>
                </div>
              </form>
            </div>
            <div class="modal-footer agenda-day-footer">
              <button class="btn btn-secondary" type="button" data-action="close-add-person">Annuler</button>
              <button class="btn btn-primary" type="button" data-action="save-add-person">Ajouter l'inscription</button>
            </div>
          </div>
        </div>
      </div>`;
  }

  _bindCellEditor() {
    const overlay = this.element.querySelector('.agenda-cell-overlay');
    overlay?.addEventListener('click', event => {
      if (event.target === overlay) {
        this.editCell = null;
        this.renderState();
      }
    });
    this.element.querySelectorAll('[data-action="close-cell"]').forEach(el => {
      el.addEventListener('click', () => {
        this.editCell = null;
        this.renderState();
      });
    });
    this.element.querySelector('[data-action="save-cell"]')?.addEventListener('click', () => this._saveCellEditor());
    this.element.querySelector('[data-action="remove-cell"]')?.addEventListener('click', () => this._removeCellEditor());
  }

  _bindAddPersonModal() {
    const overlay = this.element.querySelector('.agenda-add-person-overlay');
    overlay?.addEventListener('click', event => {
      if (event.target === overlay) {
        this.addPersonOpen = false;
        this.renderState();
      }
    });
    this.element.querySelectorAll('[data-action="close-add-person"]').forEach(el => {
      el.addEventListener('click', () => {
        this.addPersonOpen = false;
        this.renderState();
      });
    });
    this.element.querySelector('[data-action="save-add-person"]')?.addEventListener('click', () => this._saveAddPersonModal());
    this._populateAddPersonUsers();
  }

  async _populateAddPersonUsers() {
    const select = this.element.querySelector('[data-agenda-add-person-form] select[name="user_id"]');
    if (!select) return;
    try {
      const token = document.cookie.match(/access_token=([^;]+)/)?.[1] || '';
      const response = await fetch('/agenda/users', {
        headers: { 'Authorization': `Bearer ${token}` },
      });
      if (!response.ok) throw new Error('Impossible de charger les utilisateurs');
      const data = await response.json();
      const users = (data.users || []).filter(u => u.is_active);
      select.innerHTML = '<option value="">Choisir un utilisateur…</option>' +
        users.map(u => `<option value="${u.id}">${escapeHtml(u.full_name || u.username)}${u.email ? ` <${u.email}>` : ''}</option>`).join('');
    } catch (error) {
      select.innerHTML = '<option value="">Erreur de chargement</option>';
      notifyError(error, 'Erreur agenda');
    }
  }

  async _saveAddPersonModal() {
    const form = this.element.querySelector('[data-agenda-add-person-form]');
    if (!form) return;
    const userId = Number(form.elements.user_id.value);
    const date = form.elements.presence_date.value;
    const roomId = Number(form.elements.room_id.value);
    const period = form.elements.period.value;
    const needsWorkstation = form.elements.needs_workstation.checked;
    const needsMeal = form.elements.needs_meal.checked;
    if (!userId || !date || !roomId) {
      this._toast('Champs obligatoires manquants', 'error');
      return;
    }
    if (this._isLockedWeek(date)) {
      this._toast(this._lockedPlanningMessage(), 'info');
      return;
    }
    try {
      await upsertMyPresence({
        presence_date: date,
        room_id: roomId,
        is_present: true,
        needs_workstation: needsWorkstation,
        needs_meal: needsMeal,
        period: period,
        user_id: userId,
      });
      await this.loadPlanning();
      this.addPersonOpen = false;
      this.renderState();
      this._toast('Inscription ajoutée', 'success');
    } catch (error) {
      this._toast(error.message || 'Erreur', 'error');
    }
  }

  _cellEditorContext() {
    const person = this._peopleList().find(item => item.key === this.editCell?.key);
    if (!person || !this.editCell) return null;
    const { date, half } = this.editCell;
    return { person, date, half, entry: this._presenceCovering(person, date, half) };
  }

  _personWeekModalHtml(rooms) {
    const { person } = this.personWeekModal;
    const dates = this._mineGridDates();
    const today = toISODate(new Date());
    const canManage = authStore.hasPermission('agenda.manage');
    const editable = this._canEditPerson(person, canManage);
    const uniqueRooms = this._sortedUniqueRooms(rooms);
    const isMonth = this.view === 'month';
    const canRemote = person.type === 'user' && person.personId != null;
    // Brouillon : état souhaité par jour/local (dont la ligne « Télétravail »).
    // Construit une fois à l'ouverture, édité par les clics, envoyé au serveur
    // uniquement via « Enregistrer ».
    if (!this.personWeekModal.draft) {
      this.personWeekModal.draft = this._buildPersonWeekDraft(person);
      this.personWeekModal.initialDraft = JSON.stringify(this.personWeekModal.draft);
    }
    const draft = this.personWeekModal.draft;
    const dirty = JSON.stringify(draft) !== this.personWeekModal.initialDraft;
    // Même structure que Ma présence, avec un « Tout » aussi sur la ligne Poste.
    const rowDefs = this._weekRowDefs().map(row => ({ ...row, bulk: row.field !== 'meal' }));

    const grid = editable ? `
      <div class="agenda-mine-scroll">
        <div class="agenda-mine-matrix ${isMonth ? 'agenda-mine-matrix--month' : ''}" style="--mine-days: ${dates.length}; --mine-room-rows: ${rowDefs.length}">
          <div class="agenda-mine-matrix-head">
            <span class="agenda-mine-matrix-corner"></span>
            <span class="agenda-mine-matrix-option"></span>
            ${dates.map(iso => {
              const date = parseISODate(iso);
              return `
                <span class="agenda-mine-matrix-day ${iso === today ? 'is-today' : ''} ${this._isLockedWeek(iso) ? 'is-locked' : ''}">
                  <span class="agenda-mine-day-name">${DAY_LABELS_SHORT[date.getDay() === 0 ? 6 : date.getDay() - 1]}</span>
                  <span class="agenda-mine-day-num">${date.getDate()}</span>
                </span>`;
            }).join('')}
            <span class="agenda-mine-matrix-actions-head"></span>
          </div>
          ${uniqueRooms.map((room, roomIndex) => rowDefs.map((row, rowIndex) => `
            <div class="agenda-mine-matrix-row ${rowIndex === 0 ? 'is-room-start' : ''} ${rowIndex === rowDefs.length - 1 ? 'is-room-end' : ''} ${row.sectionBreak ? 'is-section-break' : ''} ${roomIndex > 0 && rowIndex === 0 ? 'is-room-separator' : ''}">
              ${rowIndex === 0
                ? `<span class="agenda-mine-matrix-room${roomIndex > 0 ? ' is-not-first' : ''}">${escapeHtml(this._getShortRoomName(room.name))}</span>`
                : ''}
              <span class="agenda-mine-matrix-label">${row.label}</span>
              ${dates.map(iso => {
                const state = this._weekCellState({
                  iso,
                  roomId: room.id,
                  field: row.field,
                  flags: draft[`${iso}|${room.id}`] || {},
                });
                return `
                  <button type="button" class="agenda-mine-cell ${state.on ? 'is-on' : ''} ${this._isLockedWeek(iso) ? 'is-locked' : ''} ${this._isAfterWeekend(iso, dates) ? 'is-after-weekend' : ''} ${row.field === 'desk' ? 'agenda-mine-cell--desk' : ''} ${row.field === 'meal' ? 'agenda-mine-cell--meal' : ''}"
                    data-week-person="${escapeHtml(person.key)}" data-week-date="${iso}" data-week-room="${room.id}" data-week-field="${row.field}"
                    aria-pressed="${state.on}" ${state.enabled || state.locked ? '' : 'disabled'}
                    aria-label="${row.label} — ${escapeHtml(formatDayLabel(iso))} — ${escapeHtml(room.name)}"
                    title="${escapeHtml(state.title)}"></button>`;
              }).join('')}
              ${row.bulk
                ? `<button type="button" class="btn btn-secondary btn-sm agenda-mine-bulk" data-week-bulk="${row.field}" data-week-room="${room.id}">Tout</button>`
                : '<span class="agenda-mine-matrix-spacer"></span>'}
            </div>
          `).join('')).join('')}
          <div class="agenda-mine-matrix-row is-room-start is-room-end is-room-separator">
            <span class="agenda-mine-matrix-room agenda-mine-matrix-room--remote is-not-first">TÉLÉTRAVAIL</span>
            <span class="agenda-mine-matrix-label"></span>
            ${dates.map(iso => {
              const remoteFlags = draft[`${iso}|remote`] || { morning: false, afternoon: false };
              const halves = ['morning', 'afternoon'].map(half => {
                const state = this._weekCellState({
                  iso,
                  roomId: 'remote',
                  field: 'remote',
                  flags: { remote: !!remoteFlags[half] },
                  half,
                });
                const enabled = state.enabled && canRemote;
                const halfLabel = half === 'morning' ? 'matin' : 'après-midi';
                return `
                  <button type="button" class="agenda-mine-cell agenda-mine-cell--remote ${state.on ? 'is-on' : ''} ${this._isLockedWeek(iso) ? 'is-locked' : ''} ${this._isAfterWeekend(iso, dates) ? 'is-after-weekend' : ''} agenda-mine-cell--half"
                    data-week-person="${escapeHtml(person.key)}" data-week-date="${iso}" data-week-room="remote" data-week-field="remote" data-week-half="${half}"
                    aria-pressed="${state.on}" ${state.locked || enabled ? '' : 'disabled'}
                    aria-label="Télétravail ${halfLabel} — ${escapeHtml(formatDayLabel(iso))}"
                    title="${escapeHtml(state.title)}"></button>`;
              }).join('');
              const tags = ['morning', 'afternoon'].map(half => `
                <span class="agenda-mine-cell-tag">${isMonth ? (half === 'morning' ? 'M' : 'A') : (half === 'morning' ? 'Matin' : 'Après-midi')}</span>`).join('');
              return `<span class="agenda-mine-cell-group" role="group" aria-label="Télétravail — ${escapeHtml(formatDayLabel(iso))}">
                <span class="agenda-mine-cell-tags" aria-hidden="true">${tags}</span>
                <span class="agenda-mine-cell-halves">${halves}</span>
              </span>`;
            }).join('')}
            <span class="agenda-mine-matrix-spacer"></span>
          </div>
        </div>
      </div>` : `
      <p class="agenda-none">Lecture seule : vous n'avez pas la permission de modifier cette personne.</p>`;

    return `
      <div class="modal-overlay open agenda-person-week-overlay" data-action="close-person-week">
        <div class="modal open agenda-person-week-modal" role="dialog" aria-modal="true" aria-label="Planning de ${escapeHtml(person.name)}">
          <div class="modal-content agenda-person-week-content">
            <div class="modal-header agenda-person-week-header">
              <div class="agenda-person-week-header-text">
                <span class="agenda-eyebrow">PLANNING SEMAINE</span>
                <h2>${escapeHtml(person.name)}</h2>
                <p class="agenda-person-week-meta">${escapeHtml(person.meta)}</p>
              </div>
              <button type="button" class="modal-close" data-action="close-person-week" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body agenda-person-week-body">
              ${grid}
            </div>
            <div class="modal-footer agenda-person-week-footer">
              ${editable ? `
                <span class="page-subtitle agenda-person-week-dirty">${dirty ? 'Modifications non enregistrées' : ''}</span>
                <button class="btn btn-secondary" type="button" data-action="close-person-week">Fermer</button>
                <button class="btn btn-primary" type="button" data-action="save-person-week" ${dirty ? '' : 'disabled'}>Enregistrer</button>
              ` : `
                <button class="btn btn-secondary" type="button" data-action="close-person-week">Fermer</button>
              `}
            </div>
          </div>
        </div>
      </div>`;
  }

  // Met à jour les cases du modal depuis le brouillon, sans reconstruire de
  // HTML : aucun rechargement visible à chaque clic.
  _syncPersonWeekModal() {
    if (!this.personWeekModal) return;
    const draft = this.personWeekModal.draft || {};
    const person = this.personWeekModal.person;
    const canRemote = person.type === 'user' && person.personId != null;
    this.element.querySelectorAll('.agenda-person-week-overlay [data-week-person]').forEach(btn => {
      const field = btn.dataset.weekField;
      const half = btn.dataset.weekHalf || null;
      const roomId = btn.dataset.weekRoom === 'remote' ? 'remote' : Number(btn.dataset.weekRoom);
      const flags = draft[`${btn.dataset.weekDate}|${roomId}`] || {};
      const state = this._weekCellState({
        iso: btn.dataset.weekDate,
        roomId,
        field,
        flags: field === 'remote' ? { remote: !!flags[half] } : flags,
        half,
      });
      btn.classList.toggle('is-on', state.on);
      // Semaine figée : la case reste cliquable pour afficher le message.
      btn.disabled = !(state.locked || (state.enabled && (field === 'remote' ? canRemote : true)));
      btn.setAttribute('aria-pressed', String(state.on));
      btn.title = state.title;
    });
    const saveBtn = this.element.querySelector('[data-action="save-person-week"]');
    if (saveBtn) {
      const dirty = JSON.stringify(draft) !== this.personWeekModal.initialDraft;
      saveBtn.disabled = !dirty;
      const label = this.element.querySelector('.agenda-person-week-dirty');
      if (label) label.textContent = dirty ? 'Modifications non enregistrées' : '';
    }
  }

  // Préférence « poste de travail » de l'utilisateur connecté (Paramètres).
  _myWorkstationPreference() {
    return !!authStore.currentUser?.default_needs_workstation;
  }

  // Un seul repas par jour : le brouillon migre la coche vers `roomId`.
  _draftMigrateMeal(draft, date, roomId) {
    for (const room of this.data?.rooms || []) {
      const flags = draft[`${date}|${room.id}`];
      if (flags) flags.meal = String(room.id) === String(roomId);
    }
  }

  // Exclusivité d'une demi-journée dans le brouillon : un seul local (ou le
  // télétravail) par demi-journée, comme le fait le serveur à l'enregistrement.
  _draftSetHalf(draft, person, date, roomId, field, on) {
    const key = `${date}|${roomId}`;
    const flags = draft[key] || { morning: false, afternoon: false, meal: false, desk: false };
    if (!on) {
      flags[field] = false;
      if (!flags.morning && !flags.afternoon) {
        flags.meal = false;
        flags.desk = false;
      }
      draft[key] = flags;
      return;
    }
    // Annule la même demi-journée dans les autres locaux.
    for (const room of this.data?.rooms || []) {
      if (String(room.id) === String(roomId)) continue;
      const other = draft[`${date}|${room.id}`];
      if (!other?.[field]) continue;
      other[field] = false;
      if (!other.morning && !other.afternoon) {
        other.meal = false;
        other.desk = false;
      }
    }
    // Annule la même demi-journée en télétravail.
    const remoteFlags = draft[`${date}|remote`];
    if (remoteFlags?.[field]) remoteFlags[field] = false;
    const wasFull = flags.morning && flags.afternoon;
    const wasPresent = flags.morning || flags.afternoon;
    flags[field] = true;
    if (!wasPresent) {
      // Jour sans présence : le poste suit la préférence de l'utilisateur.
      flags.desk = person.isMine ? this._myWorkstationPreference() : false;
      flags.meal = false;
    }
    if (flags.morning && flags.afternoon && !wasFull) {
      this._draftMigrateMeal(draft, date, roomId);
      flags.meal = true;
    }
    draft[key] = flags;
  }

  _bindPersonWeekModal() {
    const overlay = this.element.querySelector('.agenda-person-week-overlay');
    overlay?.addEventListener('click', event => {
      if (event.target === overlay) {
        this.personWeekModal = null;
        this.renderState();
      }
    });
    // L'overlay a déjà son propre écouteur (clic sur le fond uniquement).
    this.element.querySelectorAll('button[data-action="close-person-week"]').forEach(el => {
      el.addEventListener('click', () => {
        this.personWeekModal = null;
        this.renderState();
      });
    });
    // Cellules : édition du brouillon local, aucun appel API avant « Enregistrer ».
    this.element.querySelectorAll('[data-week-person]').forEach(btn => {
      btn.addEventListener('click', () => {
        if (btn.disabled) return;
        if (this._isLockedWeek(btn.dataset.weekDate)) {
          this._toast(this._lockedPlanningMessage(), 'info');
          return;
        }
        this._togglePersonWeekCell({
          date: btn.dataset.weekDate,
          roomId: btn.dataset.weekRoom === 'remote' ? 'remote' : Number(btn.dataset.weekRoom),
          field: btn.dataset.weekField,
          half: btn.dataset.weekHalf,
        });
        this._syncPersonWeekModal();
      });
    });

    // Boutons « Tout » (matin / après-midi / poste) du modal planning semaine.
    this.element.querySelectorAll('[data-week-bulk]').forEach(btn => {
      btn.addEventListener('click', () => {
        if (btn.disabled) return;
        if (this._mineGridDates().some(iso => this._isLockedWeek(iso))) {
          this._toast(this._lockedPlanningMessage(), 'info');
          return;
        }
        this._bulkPersonWeekHalf({
          person: this.personWeekModal?.person,
          roomId: Number(btn.dataset.weekRoom),
          field: btn.dataset.weekBulk,
        });
        this._syncPersonWeekModal();
      });
    });

    this.element.querySelector('[data-action="save-person-week"]')?.addEventListener('click', async (event) => {
      const btn = event.currentTarget;
      if (btn.disabled) return;
      btn.disabled = true;
      try {
        await this._savePersonWeek();
      } finally {
        btn.disabled = false;
      }
    });
  }

  // « Tout » dans le modal planning semaine : coche une ligne dans le brouillon.
  _bulkPersonWeekHalf({ person, roomId, field }) {
    const draft = this.personWeekModal?.draft;
    if (!person || !roomId || !draft) return;
    const dates = this._mineGridDates().filter(iso => {
      const weekday = parseISODate(iso).getDay();
      return weekday >= 1 && weekday <= 5;
    });
    for (const date of dates) {
      if (this._isLockedWeek(date)) continue;
      const existing = this._findPersonPresence(person, date, roomId);
      if (existing && existing.id == null) continue; // ligne d'occupation : non modifiable
      const flags = draft[`${date}|${roomId}`] || { morning: false, afternoon: false, meal: false, desk: false };
      if (field === 'desk') {
        // Poste : jours présents, dans le brouillon comme au serveur.
        if (flags.morning || flags.afternoon || (existing && existing.id != null)) flags.desk = true;
        continue;
      }
      if (flags[field]) continue; // déjà coché
      this._draftSetHalf(draft, person, date, roomId, field, true);
    }
  }

  // Clic dans le modal : met à jour le brouillon local, sans appel API.
  _togglePersonWeekCell({ date, roomId, field, half }) {
    const draft = this.personWeekModal?.draft;
    const person = this.personWeekModal?.person;
    if (!draft || !person) return;
    if (this._isLockedWeek(date)) return;
    if (field === 'remote') {
      if (!half) return;
      const flags = draft[`${date}|remote`] || { morning: false, afternoon: false };
      const on = !flags[half];
      if (on) {
        // Une seule présence par demi-journée : le local est annulé (règle serveur).
        for (const room of this.data?.rooms || []) {
          const local = draft[`${date}|${room.id}`];
          if (!local?.[half]) continue;
          local[half] = false;
          if (!local.morning && !local.afternoon) {
            local.meal = false;
            local.desk = false;
          }
        }
      }
      flags[half] = on;
      draft[`${date}|remote`] = flags;
      return;
    }
    const key = `${date}|${roomId}`;
    const flags = draft[key] || { morning: false, afternoon: false, meal: false, desk: false };
    if (field === 'meal') {
      if (!flags.morning && !flags.afternoon) return; // pas de présence ce jour-là
      if (flags.meal) flags.meal = false;
      else this._draftMigrateMeal(draft, date, roomId); // un seul repas par jour
      return;
    }
    if (field === 'desk') {
      if (!flags.morning && !flags.afternoon) return; // pas de présence ce jour-là
      flags.desk = !flags.desk;
      return;
    }
    this._draftSetHalf(draft, person, date, roomId, field, !flags[field]);
  }

  async _createPersonPresence(person, { date, roomId, half, needsWorkstation, needsMeal }) {
    if (person.type === 'external') {
      await createExternalPresence({
        presence_date: date,
        room_id: roomId,
        external_name: person.name,
        needs_workstation: needsWorkstation,
        needs_meal: needsMeal,
        period: half,
      });
      return;
    }
    await upsertMyPresence({
      presence_date: date,
      room_id: roomId,
      is_present: true,
      needs_workstation: needsWorkstation,
      needs_meal: needsMeal,
      period: half,
      user_id: person.personId,
    });
  }

  // Enregistre le brouillon du modal : retraits d'abord, puis créations et
  // mises à jour, pour que les règles serveur (migration du repas,
  // cohabitation des locaux) s'appliquent sur l'état final.
  async _savePersonWeek() {
    const { person, draft } = this.personWeekModal || {};
    if (!person || !draft) return;
    const periodOf = flags => (flags.morning && flags.afternoon
      ? 'full'
      : (flags.morning ? 'morning' : (flags.afternoon ? 'afternoon' : null)));
    const removals = [];
    const changes = [];

    for (const iso of this._mineGridDates()) {
      const weekday = parseISODate(iso).getDay();
      if (weekday === 0 || weekday === 6) continue;
      if (this._isLockedWeek(iso)) continue;
      for (const room of this.data?.rooms || []) {
        const flags = draft[`${iso}|${room.id}`] || {};
        const existing = this._findPersonPresence(person, iso, room.id);
        if (existing && existing.id == null) continue; // ligne d'occupation : non modifiable
        const desired = periodOf(flags);
        if (!desired) {
          if (existing) removals.push(() => this._removePersonPresence(person, existing, iso, room.id));
          continue;
        }
        if (!existing) {
          changes.push(() => this._createPersonPresence(person, {
            date: iso,
            roomId: room.id,
            half: desired,
            needsWorkstation: !!flags.desk,
            needsMeal: !!flags.meal,
          }));
          continue;
        }
        const updates = {};
        const period = existing.period || 'full';
        if (period !== desired) updates.period = desired;
        if (!!existing.needs_meal !== !!flags.meal) updates.needs_meal = !!flags.meal;
        if (!!existing.needs_workstation !== !!flags.desk) updates.needs_workstation = !!flags.desk;
        if (Object.keys(updates).length) {
          const id = existing.id;
          changes.push(() => updatePresence(id, updates));
        }
      }
      // Télétravail : réservé aux utilisateurs.
      if (person.type === 'user' && person.personId != null) {
        const flags = draft[`${iso}|remote`] || {};
        const desired = periodOf(flags);
        const day = (this.data?.days || []).find(d => d.date === iso);
        const existing = (day?.remote || []).find(p => this._presencePersonKey(p) === person.key) || null;
        if (existing && existing.id == null) continue;
        if (desired) {
          if (existing) {
            const period = existing.period || 'full';
            if (period !== desired) {
              const id = existing.id;
              changes.push(() => updatePresence(id, { period: desired }));
            }
          } else {
            changes.push(() => upsertMyPresence({
              presence_date: iso,
              is_remote: true,
              is_present: true,
              period: desired,
              user_id: person.personId,
            }));
          }
        } else if (existing) {
          changes.push(() => upsertMyPresence({
            presence_date: iso,
            room_id: null,
            is_remote: true,
            is_present: false,
            period: existing.period || 'full',
            user_id: person.personId,
          }));
        }
      }
    }

    if (!removals.length && !changes.length) {
      this._toast('Aucune modification à enregistrer', 'info');
      return;
    }
    try {
      for (const action of removals) await action();
      for (const action of changes) await action();
      await this.loadPlanning();
      this.personWeekModal = null; // enregistré : le modal se ferme
      this.renderState();
      this._toast('Planning mis à jour', 'success');
    } catch (error) {
      notifyError(error, "Erreur lors de l'enregistrement des présences");
      this._toast(error.message || 'Erreur', 'error');
    }
  }

  async _removePersonPresence(person, presence, date, roomId) {
    if (person.type === 'user' && person.isMine) {
      await upsertMyPresence({ presence_date: date, room_id: roomId, is_present: false });
      return;
    }
    await deletePresence(presence.id);
  }

  async _saveCellEditor() {
    const form = this.element.querySelector('[data-agenda-cell-form]');
    const context = this._cellEditorContext();
    if (!form || !context) return;
    const { person, date, half, entry } = context;
    if (this._isLockedWeek(date)) {
      this._toast(this._lockedPlanningMessage(), 'info');
      return;
    }
    const roomId = Number(form.elements.room_id.value);
    const needsWorkstation = form.elements.needs_workstation.checked;
    const needsMeal = form.elements.needs_meal.checked;
    const otherHalf = half === 'morning' ? 'afternoon' : 'morning';
    try {
      if (!entry) {
        await this._createPersonPresence(person, { date, roomId, half, needsWorkstation, needsMeal });
      } else if (entry.roomId === roomId) {
        await updatePresence(entry.presence.id, {
          needs_workstation: needsWorkstation,
          needs_meal: needsMeal,
        });
      } else if (entry.period === half) {
        await updatePresence(entry.presence.id, {
          room_id: roomId,
          needs_workstation: needsWorkstation,
          needs_meal: needsMeal,
        });
      } else {
        await updatePresence(entry.presence.id, { period: otherHalf });
        await this._createPersonPresence(person, { date, roomId, half, needsWorkstation, needsMeal });
      }
      await this.loadPlanning();
      this.editCell = null;
      this.renderState();
      this._toast('Inscription enregistrée', 'success');
    } catch (error) {
      this._toast(error.message || 'Erreur', 'error');
    }
  }

  async _removeCellEditor() {
    const context = this._cellEditorContext();
    if (!context || !context.entry) return;
    const { person, date, half, entry } = context;
    if (this._isLockedWeek(date)) {
      this._toast(this._lockedPlanningMessage(), 'info');
      return;
    }
    try {
      if (entry.period === 'full') {
        const otherHalf = half === 'morning' ? 'afternoon' : 'morning';
        await updatePresence(entry.presence.id, { period: otherHalf });
      } else if (person.type === 'user' && person.isMine) {
        await upsertMyPresence({
          presence_date: date,
          room_id: entry.roomId,
          is_present: false,
        });
      } else {
        await deletePresence(entry.presence.id);
      }
      await this.loadPlanning();
      this.editCell = null;
      this.renderState();
      this._toast('Inscription retirée', 'success');
    } catch (error) {
      this._toast(error.message || 'Erreur', 'error');
    }
  }

  _dayPanelHtml(rooms) {
    const day = (this.data.days || []).find(d => d.date === this.openDay);
    if (!day) return '';
    const hasPeople = day.rooms.some(r => r.presences.length) || (day.integrated || []).length;

    return `
      <div class="modal-overlay open agenda-day-overlay" data-action="close-day">
        <div class="modal open agenda-day-modal" role="dialog" aria-modal="true" aria-label="Détail du jour">
          <div class="modal-content agenda-day-modal-content">
            <div class="modal-header agenda-day-header">
              <div class="agenda-day-header-text">
                <span class="agenda-eyebrow">DÉTAIL DU JOUR</span>
                <h2>${escapeHtml(formatDayLabel(day.date))}</h2>
                <p class="agenda-day-totals">${day.total_present} présent(s) · ${day.total_workstations} poste(s)</p>
              </div>
              <button type="button" class="modal-close" data-action="close-day" aria-label="Fermer">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
              </button>
            </div>
            <div class="modal-body agenda-day-body">
              ${!hasPeople ? '<p class="agenda-none">Aucune présence ce jour-là.</p>' : `
                <div class="agenda-day-rooms">
                  ${(() => {
                    const counters = day.rooms.filter(counter => counter.presences.length || counter.present_count);
                    if (this.openRoom != null) {
                      counters.sort((a, b) =>
                        (String(b.room_id) === String(this.openRoom) ? 1 : 0) -
                        (String(a.room_id) === String(this.openRoom) ? 1 : 0));
                    }
                    return counters.map(counter => {
                    const room = rooms.find(r => r.id === counter.room_id);
                    return `
                      <section class="agenda-room-block${this.openRoom != null && String(counter.room_id) === String(this.openRoom) ? ' is-selected' : ''}">
                        <header>
                          <h3>${escapeHtml(room?.name || `Local #${counter.room_id}`)}${room?.building_name ? `<small class="agenda-room-building">${escapeHtml(room.building_name)}</small>` : ''}</h3>
                          <span class="agenda-room-stats">
                            ${counter.present_count} présent(s)
                            ${counter.capacity ? ` · ${counter.workstation_count}/${counter.capacity} postes` : (counter.workstation_count ? ` · ${counter.workstation_count} poste(s)` : '')}
                          </span>
                        </header>
                        ${counter.presences.length ? `
                          <ul class="agenda-people">
                            ${counter.presences.map(person => this._personLi(person)).join('')}
                          </ul>` : '<p class="agenda-none">Aucune présence</p>'}
                      </section>`;
                    }).join('');
                  })()}
                </div>

                ${(day.integrated || []).length ? `
                  <section class="agenda-room-block agenda-integrated-block">
                    <header>
                      <h3>Intégrées (ménage / occupants)</h3>
                      <span class="agenda-room-stats">${day.integrated.length}</span>
                    </header>
                    <ul class="agenda-people">
                      ${day.integrated.map(person => this._personLi(person)).join('')}
                    </ul>
                  </section>` : ''}
              `}
            </div>
            <div class="modal-footer agenda-day-footer">
              <button class="btn btn-secondary" type="button" data-action="close-day">Fermer</button>
            </div>
          </div>
        </div>
      </div>`;
  }

  _personLi(person) {
    const badge = SOURCE_BADGES[person.person_type];
    const periodBadge = person.period && person.period !== 'full'
      ? `<span class="agenda-badge agenda-badge--period">${escapeHtml(PERIOD_LABELS[person.period] || person.period)}</span>`
      : '';
    const canDelete = person.id && (
      person.is_mine || authStore.hasPermission('agenda.manage')
    );
    return `
      <li class="agenda-person ${person.is_mine ? 'is-mine' : ''}">
        <span class="agenda-person-name">${escapeHtml(person.person_name)}${person.is_mine ? ' (moi)' : ''}</span>
        ${person.needs_workstation ? '<span class="agenda-badge agenda-badge--desk">poste</span>' : ''}
        ${person.needs_meal ? '<span class="agenda-badge agenda-badge--meal">repas</span>' : ''}
        ${periodBadge}
        ${badge ? `<span class="agenda-dot agenda-dot--${person.person_type}" title="${escapeHtml(badge)}" aria-label="${escapeHtml(badge)}"></span>` : ''}
        ${canDelete ? `<button class="agenda-person-remove" data-remove-presence="${person.id}"${person.is_mine ? ' data-mine="1"' : ''} aria-label="Retirer ${escapeHtml(person.person_name)}">×</button>` : ''}
      </li>`;
  }

  _myPresence(day) {
    for (const room of day.rooms || []) {
      const mine = (room.presences || []).find(p => p.is_mine && p.person_type === 'user');
      if (mine) return mine;
    }
    return null;
  }

  _collectMyPresences() {
    const list = [];
    (this.data?.days || []).forEach(day => {
      for (const room of day.rooms || []) {
        const mine = (room.presences || []).find(p => p.is_mine && p.person_type === 'user');
        if (mine?.id) list.push({ presence_date: day.date, room_id: room.room_id });
      }
    });
    return list;
  }

  _findMyPresenceLocation(presenceId) {
    for (const day of this.data?.days || []) {
      for (const room of day.rooms || []) {
        const mine = (room.presences || []).find(
          p => p.id === presenceId && p.is_mine && p.person_type === 'user'
        );
        if (mine) return { presence_date: day.date, room_id: room.room_id };
      }
    }
    return null;
  }

  async _clearMyPresence() {
    const mine = this._collectMyPresences();
    if (!mine.length) {
      this._toast('Aucune présence à annuler', 'info');
      return false;
    }
    try {
      for (const presence of mine) {
        await upsertMyPresence({ ...presence, is_present: false });
      }
      return true;
    } catch (error) {
      this._toast(error.message || 'Erreur', 'error');
      return false;
    }
  }

  // Télétravail : présence sans local, gérée demi-journée par demi-journée.
  async _toggleMineRemote({ date, half }) {
    if (!half) return false;
    const remote = this._mineRemoteForDate(date);
    const period = remote ? (remote.period || 'full') : null;
    const on = period === 'full' || period === half;
    const otherHalf = half === 'morning' ? 'afternoon' : 'morning';
    try {
      if (!remote) {
        await upsertMyPresence({
          presence_date: date,
          is_remote: true,
          is_present: true,
          period: half,
        });
      } else if (on) {
        if (period === 'full') {
          // Journée complète : on la réduit à l'autre moitié
          await updatePresence(remote.id, { period: otherHalf });
        } else {
          // Dernière demi-journée retirée
          await upsertMyPresence({
            presence_date: date,
            is_remote: true,
            is_present: false,
            period: half,
          });
        }
      } else {
        // L'autre moitié est déjà en télétravail : compléter la journée
        await updatePresence(remote.id, { period: 'full' });
      }
      await this.loadPlanning();
      this.renderState();
      return true;
    } catch (error) {
      this._toast(error.message || 'Erreur', 'error');
      return false;
    }
  }

  _isInCurrentWeek(iso) {
    const today = new Date();
    const todayMonday = startOfWeek(today);
    const todayISO = toISODate(todayMonday);
    const dateMonday = startOfWeek(parseISODate(iso));
    return toISODate(dateMonday) === todayISO;
  }

  // Semaines verrouillées : passées, en cours, et la semaine suivante à
  // partir du jeudi (le planning est figé jusqu'au lundi suivant).
  // Comparaisons sur les dates ISO : startOfWeek conserve l'heure du jour,
  // ce qui rend les comparaisons de Date fragiles.
  _isLockedWeek(iso) {
    // Les gestionnaires (agenda.manage) peuvent modifier les dates passées
    // et la semaine en cours.
    if (authStore.hasPermission('agenda.manage')) return false;
    const today = new Date();
    const todayMonday = toISODate(startOfWeek(today));
    const weekMonday = toISODate(startOfWeek(parseISODate(iso)));
    if (weekMonday <= todayMonday) return true;
    if (weekMonday !== toISODate(addDays(parseISODate(todayMonday), 7))) return false;
    // Jeudi (4), vendredi (5), samedi (6) et dimanche (0) de la semaine en cours.
    const day = today.getDay();
    return day >= 4 || day === 0;
  }

  _lockedPlanningMessage() {
    return "Le planning est maintenant figé. Merci de prévenir directement le responsable de l'intendance";
  }

  async _toggleMineCell({ roomId, date, field, half }) {
    if (field === 'remote') return this._toggleMineRemote({ date, half });
    const mine = this._minePresenceForDate(date, roomId);

    let morning = false;
    let afternoon = false;
    let desk = false;
    let meal = false;

    if (mine) {
      const period = mine.period || 'full';
      morning = period === 'morning' || period === 'full';
      afternoon = period === 'afternoon' || period === 'full';
      desk = !!mine.needs_workstation;
      meal = !!mine.needs_meal;
    }

    const wasFull = morning && afternoon;

    if (field === 'desk' || field === 'meal') {
      // Cellule inutilisable tant qu'aucune présence n'existe ce jour-là.
      if (!mine) return false;
      if (field === 'desk') desk = !desk;
      else meal = !meal;
    } else {
      if (field === 'morning') morning = !morning;
      if (field === 'afternoon') afternoon = !afternoon;
    }

    if ((field === 'morning' || field === 'afternoon') && morning && afternoon && !wasFull) {
      // Le poste suit la préférence utilisateur : il n'est plus imposé par la
      // journée complète.
      meal = true;
    }

    const nextPeriod = morning && afternoon ? 'full' : (morning ? 'morning' : 'afternoon');

    try {
      if (!morning && !afternoon) {
        if (mine?.id) {
          await upsertMyPresence({
            presence_date: date,
            room_id: Number(roomId),
            is_present: false,
          });
        }
      } else {
        await upsertMyPresence({
          presence_date: date,
          room_id: Number(roomId),
          is_present: true,
          needs_workstation: desk,
          needs_meal: meal,
          period: nextPeriod,
        });
      }
      await this.loadPlanning();
      this.renderState();
      return true;
    } catch (error) {
      this._toast(error.message || 'Erreur', 'error');
      return false;
    }
  }

  async _bulkMineHalf({ roomId, field }) {
    const dates = this._mineGridDates().filter((iso) => {
      const weekday = parseISODate(iso).getDay();
      return weekday >= 1 && weekday <= 5;
    });
    try {
      if (field === 'desk') {
        // Poste : coché sur les jours où une présence existe déjà dans ce
        // local (les jours sans présence ne sont pas touchés).
        for (const date of dates) {
          const mine = this._minePresenceForDate(date, roomId);
          if (!mine || mine.id == null || mine.needs_workstation) continue;
          await updatePresence(mine.id, { needs_workstation: true });
        }
        await this.loadPlanning();
        this.renderState();
        this._toast('Poste de travail sélectionné', 'success');
        return true;
      }
      for (const date of dates) {
        const mine = this._minePresenceForDate(date, roomId);
        let morning = false;
        let afternoon = false;
        let desk = false;
        let meal = false;
        if (mine) {
          const period = mine.period || 'full';
          morning = period === 'morning' || period === 'full';
          afternoon = period === 'afternoon' || period === 'full';
          desk = !!mine.needs_workstation;
          meal = !!mine.needs_meal;
        }
        const wasFull = morning && afternoon;
        if (field === 'morning') morning = true;
        if (field === 'afternoon') afternoon = true;
        if (morning && afternoon && !wasFull) {
          // Le poste suit la préférence utilisateur (pas d'imposition).
          meal = true;
        }
        const period = morning && afternoon ? 'full' : (morning ? 'morning' : 'afternoon');
        await upsertMyPresence({
          presence_date: date,
          room_id: Number(roomId),
          is_present: true,
          needs_workstation: desk,
          needs_meal: meal,
          period,
        });
      }
      await this.loadPlanning();
      this.renderState();
      this._toast(field === 'morning' ? 'Matin sélectionné' : 'Après-midi sélectionné', 'success');
      return true;
    } catch (error) {
      this._toast(error.message || 'Erreur', 'error');
      return false;
    }
  }

  async _initSettingsTab() {
    const container = this.element.querySelector('#agenda-settings-content');
    if (!container) return;
    try {
      const { createAgendaSettingsPage } = await import('../pages/AgendaSettingsPage.js?v=4');
      const settingsPage = createAgendaSettingsPage(this.router);
      await settingsPage.initialize();
      container.innerHTML = '';
      container.appendChild(settingsPage.render());
    } catch (error) {
      console.error('[agenda] Erreur initialisation paramètres:', error);
      container.innerHTML = '<p class="agenda-none">Erreur de chargement des paramètres</p>';
    }
  }

  _bindCommon() {
    this.element.querySelector('[data-action="retry"]')?.addEventListener('click', async () => {
      await this.loadPlanning();
      this.renderState();
    });

    this.element.querySelectorAll('[data-view]').forEach(btn => {
      btn.addEventListener('click', async () => {
        this.view = btn.dataset.view;
        if (this.view === 'week') this.anchor = startOfWeek(new Date());
        else this.anchor = startOfMonth(new Date());
        await this.loadPlanning();
        this.renderState();
      });
    });

    this.element.querySelectorAll('[data-nav]').forEach(btn => {
      btn.addEventListener('click', async () => {
        const step = btn.dataset.nav;
        if (step === 'today') {
          this.anchor = new Date();
        } else {
          const direction = step === 'next' ? 1 : -1;
          if (this.view === 'week') this.anchor = addDays(this.anchor, 7 * direction);
          else this.anchor = new Date(this.anchor.getFullYear(), this.anchor.getMonth() + direction, 1);
        }
        await this.loadPlanning();
        this.renderState();
      });
    });
  }

  _bindMineForm() {
    const lockedMsg = this._lockedPlanningMessage();

    this.element.querySelectorAll('[data-mine-toggle]').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (btn.disabled) return;
        if (this._isLockedWeek(btn.dataset.date)) {
          this._toast(lockedMsg, 'info');
          return;
        }
        btn.disabled = true;
        try {
          await this._toggleMineCell({
            roomId: Number(btn.dataset.roomId),
            date: btn.dataset.date,
            field: btn.dataset.mineToggle,
            half: btn.dataset.half,
          });
        } finally {
          btn.disabled = false;
        }
      });
    });

    this.element.querySelectorAll('[data-mine-bulk]').forEach(btn => {
      btn.addEventListener('click', async () => {
        if (btn.disabled) return;
        const dates = this._mineGridDates().filter(iso => {
          const weekday = parseISODate(iso).getDay();
          return weekday >= 1 && weekday <= 5;
        });
        if (dates.some(iso => this._isLockedWeek(iso))) {
          this._toast(lockedMsg, 'info');
          return;
        }
        btn.disabled = true;
        try {
          await this._bulkMineHalf({
            roomId: Number(btn.dataset.roomId),
            field: btn.dataset.mineBulk,
          });
        } finally {
          btn.disabled = false;
        }
      });
    });

    this.element.querySelector('[data-action="clear-mine"]')?.addEventListener('click', async () => {
      const dates = this._mineGridDates().filter(iso => {
        const weekday = parseISODate(iso).getDay();
        return weekday >= 1 && weekday <= 5;
      });
      if (dates.some(iso => this._isLockedWeek(iso))) {
        this._toast(lockedMsg, 'info');
        return;
      }
      const ok = await this._clearMyPresence();
      if (!ok) return;
      await this.loadPlanning();
      this.renderState();
      this._toast('Présence annulée', 'success');
    });
  }

  _bindFreeForm() {
    const form = this.element.querySelector('[data-agenda-free]');
    if (!form) return;
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (this._isLockedWeek(form.elements.presence_date.value)) {
        this._toast(this._lockedPlanningMessage(), 'info');
        return;
      }
      try {
        await createExternalPresence({
          presence_date: form.elements.presence_date.value,
          room_id: Number(form.elements.room_id.value),
          external_name: form.elements.external_name.value.trim(),
          needs_workstation: form.elements.needs_workstation.checked,
          period: form.elements.period?.value || 'full',
        });
      } catch (error) {
        this._toast(error.message || 'Erreur', 'error');
        return;
      }
      form.elements.external_name.value = '';
      form.elements.needs_workstation.checked = false;
      await this.loadPlanning();
      this.renderState();
      this._toast('Inscription libre ajoutée', 'success');
    });
  }

  // Écouteurs du tableau de planning (recréables après un rafraîchissement
  // ciblé, par exemple le filtre par nom).
  _bindPlanningTable() {
    this.element.querySelectorAll('th[data-day]').forEach(head => {
      head.addEventListener('click', () => {
        this.openDay = head.dataset.day;
        this.openRoom = null;
        this.renderState();
      });
    });
    this.element.querySelectorAll('[data-cell-person]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (btn.disabled) return;
        if (this._isLockedWeek(btn.dataset.cellDate)) {
          this._toast(this._lockedPlanningMessage(), 'info');
          return;
        }
        this.editCell = {
          key: btn.dataset.cellPerson,
          date: btn.dataset.cellDate,
          half: btn.dataset.cellHalf,
        };
        this.renderState();
      });
    });
    // Clic sur une ligne de personne -> ouvrir modal semaine
    this.element.querySelectorAll('.agenda-person-row').forEach(row => {
      row.addEventListener('click', (e) => {
        // Ne pas déclencher si on clique sur un bouton dans la ligne
        if (e.target.closest('button')) return;
        const personKey = row.dataset.personKey;
        if (personKey) {
          const person = this._peopleList().find(p => p.key === personKey);
          if (person) {
            this.personWeekModal = { personKey, person };
            this.renderState();
          }
        }
      });
    });
  }

  _bindPlanning() {
    this._bindPlanningTable();
    this.element.querySelector('[data-action="add-person-to-planning"]')?.addEventListener('click', () => {
      this.addPersonOpen = true;
      this.renderState();
    });
    // Recherche : rafraîchit uniquement le tableau, sinon l'input perd le
    // focus à chaque frappe (renderState reconstruit toute la page).
    const searchInput = this.element.querySelector('.agenda-search');
    searchInput?.addEventListener('input', (e) => {
      this.searchQuery = e.target.value;
      const section = this.element.querySelector('#agenda-planning-section');
      if (section) {
        section.innerHTML = this._planningBody(this.data?.days || []);
        this._bindPlanningTable();
      } else {
        this.renderState();
      }
    });
    searchInput?.addEventListener('keydown', (e) => {
      // Empêcher la soumission du formulaire si dans un form
      if (e.key === 'Enter') e.preventDefault();
    });
  }

  _bindDayPanel() {
    const overlay = this.element.querySelector('.agenda-day-overlay');
    overlay?.querySelectorAll('[data-action="close-day"]').forEach(el => {
      el.addEventListener('click', event => {
        if (event.target === el || el.classList.contains('modal-close') || el.matches('button[data-action="close-day"]')) {
          this.openDay = null;
          this.openRoom = null;
          this.renderState();
        }
      });
    });

    this.element.querySelectorAll('[data-remove-presence]').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          const presenceId = Number(btn.dataset.removePresence);
          if (btn.dataset.mine === '1') {
            const location = this._findMyPresenceLocation(presenceId);
            if (location) {
              await upsertMyPresence({ ...location, is_present: false });
            } else {
              await deletePresence(presenceId);
            }
          } else {
            await deletePresence(presenceId);
          }
        } catch (error) {
          this._toast(error.message || 'Erreur', 'error');
          return;
        }
        await this.loadPlanning();
        this.renderState();
      });
    });
  }

  _toast(message, type = 'info') {
    const map = { error: 'error', success: 'success', warning: 'warning', info: 'info' };
    sharedToast.show(message, map[type] || 'info');
  }
}

export function createAgendaPage(router) {
  return new AgendaPage(router);
}
