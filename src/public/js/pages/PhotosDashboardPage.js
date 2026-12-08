import { listPhotos, listAlbums, listPeople, listDuplicates, getStorageStatus } from '../services/photosApi.js';
import { renderLoadingState, renderErrorState } from '../components/DataState.js';
import { notifyError } from '../utils/uiError.js';

function statCard(label, value, hint = '') {
  return `<div class="card stat-card"><div class="stat-card__label">${label}</div><div class="stat-card__value">${value ?? 0}</div>${hint ? `<div class="stat-card__hint">${hint}</div>` : ''}</div>`;
}

export class PhotosDashboardPage {
  constructor() { this.element = null; this.data = null; this.loading = false; this.error = null; }
  async loadData() {
    this.loading = true; this.error = null; this._render();
    try {
      const [photos, albums, people, duplicates, storage] = await Promise.all([
        listPhotos({ page: 1, page_size: 1 }),
        listAlbums({ page: 1, page_size: 1 }).catch(() => ({ total: 0, items: [] })),
        listPeople().catch(() => []),
        listDuplicates().catch(() => []),
        getStorageStatus().catch(() => null),
      ]);
      this.data = {
        photosTotal: photos?.total ?? (photos?.items?.length ?? 0),
        albumsTotal: albums?.total ?? (albums?.items?.length ?? 0),
        peopleTotal: Array.isArray(people) ? people.length : (people?.total ?? 0),
        duplicatesTotal: Array.isArray(duplicates) ? duplicates.length : (duplicates?.total ?? 0),
        storage,
      };
    } catch (e) {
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
    this.element.innerHTML = `
      <div class="page-header"><div class="page-header-left"><h1>Tableau de bord photos</h1><p class="page-subtitle">Indicateurs réels de la photothèque.</p></div>
      <div class="page-header-right">
        <button class="btn btn-secondary" data-action="refresh">Actualiser</button>
        <a class="btn btn-secondary" href="/photos">Photothèque</a>
        <a class="btn btn-secondary" href="/photos/albums">Albums</a>
        <a class="btn btn-secondary" href="/photos/people">Personnes</a>
      </div></div>
      <div class="stats-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;">
        ${statCard('Photos', d.photosTotal, 'Total photothèque')}
        ${statCard('Albums', d.albumsTotal)}
        ${statCard('Personnes', d.peopleTotal)}
        ${statCard('Doublons détectés', d.duplicatesTotal, 'À vérifier')}
        ${d.storage ? statCard('Stockage (Mo)', Math.round((d.storage.total_bytes || d.storage.used_bytes || 0) / 1024 / 1024), 'Volume total') : ''}
      </div>
      <div class="card" style="padding:16px;margin-top:16px;"><p class="text-muted" style="margin:0;">Raccourcis : utilisez le module Photos pour importer, classer, gérer les albums et traiter les doublons.</p></div>`;
    this.element.querySelector('[data-action="refresh"]')?.addEventListener('click', () => this.loadData());
  }
}
export function createPhotosDashboardPage() { return new PhotosDashboardPage(); }
