import { listPhotos, listAlbums, listPeople, listDuplicates, getStorageStatus } from '../services/photosApi.js';
import { renderLoadingState, renderErrorState, renderEmptyState } from '../components/DataState.js';
import { notifyError } from '../utils/uiError.js';

function statCard(label, value, hint = '') {
  const display = value === null || value === undefined ? '—' : value;
  return `<div class="card stat-card"><div class="stat-card__label">${label}</div><div class="stat-card__value">${display}</div>${hint ? `<div class="stat-card__hint">${hint}</div>` : ''}</div>`;
}

export class PhotosDashboardPage {
  constructor() { this.element = null; this.data = null; this.loading = false; this.error = null; }
  async loadData() {
    this.loading = true; this.error = null; this._render();
    try {
      const results = await Promise.allSettled([
        listPhotos({ page: 1, page_size: 1 }),
        listAlbums({ page: 1, page_size: 1 }),
        listPeople(),
        listDuplicates(),
        getStorageStatus(),
      ]);

      // Traiter chaque source indépendamment pour ne pas perdre les données partielles.
      const photosResult = results[0];
      const albumsResult = results[1];
      const peopleResult = results[2];
      const duplicatesResult = results[3];
      const storageResult = results[4];

      // Photos : protéger l'accès aux propriétés
      if (photosResult.status === 'fulfilled') {
        const photos = photosResult.value;
        this.data = {
          photosTotal: photos?.total ?? (photos?.items?.length ?? 0),
        };
      } else {
        dbg('Dashboard: source photos échouée');
        if (!this.error) this.error = 'Erreur partielle du dashboard';
        this.data = { photosTotal: this.data?.photosTotal ?? 0 };
      }

      // Albums
      if (albumsResult.status === 'fulfilled') {
        const albums = albumsResult.value;
        // Album total peut venir de total ou items.length
        this.data.albumsTotal = albums?.total ?? (albums?.items?.length ?? 0);
      } else {
        dbg('Dashboard: source albums échouée');
        if (!this.error) this.error = 'Erreur partielle du dashboard';
        this.data.albumsTotal = this.data.albumsTotal ?? 0;
      }

      // Personnes
      if (peopleResult.status === 'fulfilled') {
        const people = peopleResult.value;
        this.data.peopleTotal = Array.isArray(people) ? people.length : (people?.total ?? 0);
      } else {
        dbg('Dashboard: source personnes échouée');
        if (!this.error) this.error = 'Erreur partielle du dashboard';
        this.data.peopleTotal = this.data.peopleTotal ?? 0;
      }

      // Doublons
      if (duplicatesResult.status === 'fulfilled') {
        const duplicates = duplicatesResult.value;
        this.data.duplicatesTotal = Array.isArray(duplicates) ? duplicates.length : (duplicates?.total ?? 0);
      } else {
        dbg('Dashboard: source doublons échouée');
        if (!this.error) this.error = 'Erreur partielle du dashboard';
        this.data.duplicatesTotal = this.data.duplicatesTotal ?? 0;
      }

      // Stockage
      if (storageResult.status === 'fulfilled') {
        this.data.storage = storageResult.value;
      } else {
        dbg('Dashboard: source stockage échouée');
        this.data.storage = this.data.storage ?? null;
      }
    } catch (e) {
      // Erreur inattendue
      this.error = e?.message || 'Erreur lors du chargement du dashboard photos';
      notifyError(e, 'Erreur dashboard photos');
    } finally { this.loading = false; this._render(); }
  }
  render() { this.element = document.createElement('div'); this.element.className = 'page-content photos-dashboard'; this._render(); return this.element; }
  _render() {
    if (!this.element) return;
    if (this.loading) { this.element.innerHTML = renderLoadingState('Chargement du tableau de bord photos...'); return; }
    if (this.error) { this.element.innerHTML = renderErrorState(this.error, 'Réessayer'); this.element.querySelector('[data-retry], [data-action="retry"]')?.addEventListener('click', () => this.loadData()); return; }
    const d = this.data || {};
    const hasData = [d.photosTotal, d.albumsTotal, d.peopleTotal, d.duplicatesTotal].some((v) => Number(v) > 0) || !!d.storage;
    const isEmpty = !hasData;
    this.element.innerHTML = `
      <div class="page-header"><div class="page-header-left"><h1>Tableau de bord photos</h1><p class="page-subtitle">Indicateurs réels de la photothèque.</p></div>
      <div class="page-header-right">
        <button class="btn btn-secondary" data-action="refresh">Actualiser</button>
        <a class="btn btn-secondary" href="/photos">Photothèque</a>
        <a class="btn btn-secondary" href="/photos/albums">Albums</a>
        <a class="btn btn-secondary" href="/photos/people">Personnes</a>
      </div></div>
      ${isEmpty ? renderEmptyState('Aucune photo pour le moment. Importez des photos pour alimenter le tableau de bord.') : ''}
      <div class="stats-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;">
        ${statCard('Photos', d.photosTotal, 'Total photothèque')}
        ${statCard('Albums', d.albumsTotal)}
        ${statCard('Personnes', d.peopleTotal)}
        ${statCard('Doublons détectés', d.duplicatesTotal, 'À vérifier')}
        ${d.storage ? statCard('Stockage (Mo)', (d.storage.total_bytes == null && d.storage.used_bytes == null) ? null : Math.round((d.storage.total_bytes || d.storage.used_bytes || 0) / 1024 / 1024), 'Volume total') : ''}
      </div>
      <div class="card" style="padding:16px;margin-top:16px;"><p class="text-muted" style="margin:0;">Raccourcis : utilisez le module Photos pour importer, classer, gérer les albums et traiter les doublons.</p></div>`;
    this.element.querySelector('[data-action="refresh"]')?.addEventListener('click', () => this.loadData());
  }
}
export function createPhotosDashboardPage() { return new PhotosDashboardPage(); }
