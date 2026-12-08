export function renderLoadingState(message = 'Chargement…') {
  return `
    <div class="data-state data-state-loading" role="status" aria-live="polite">
      <div class="spinner"></div>
      <p class="data-state-message">${escapeHtml(message)}</p>
    </div>
  `;
}

export function renderErrorState(message = 'Une erreur est survenue.', retryLabel = '') {
  return `
    <div class="data-state data-state-error" role="alert">
      <p class="data-state-message">${escapeHtml(message)}</p>
      ${retryLabel ? `<button type="button" class="btn btn-secondary" data-retry data-action="retry">${escapeHtml(retryLabel)}</button>` : ''}
    </div>
  `;
}

export function renderEmptyState(message = 'Aucune donnée disponible.', actionLabel = '', actionAttr = 'data-empty-action') {
  return `
    <div class="data-state data-state-empty">
      <p class="data-state-message">${escapeHtml(message)}</p>
      ${actionLabel ? `<button type="button" class="btn btn-primary" ${actionAttr}>${escapeHtml(actionLabel)}</button>` : ''}
    </div>
  `;
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
