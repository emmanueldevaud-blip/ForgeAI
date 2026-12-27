export function openModal({ title, content, footer = '', size = 'md', onClose } = {}) {
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal modal-${size}" role="dialog" aria-modal="true" aria-label="${escapeHtml(title || 'Dialogue')}">
      <div class="modal-content">
        <div class="modal-header">
          <h2 class="modal-title">${escapeHtml(title || '')}</h2>
          <button type="button" class="modal-close" data-modal-close aria-label="Fermer">×</button>
        </div>
        <div class="modal-body">${content || ''}</div>
        ${footer ? `<div class="modal-footer">${footer}</div>` : ''}
      </div>
    </div>
  `;

  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    document.removeEventListener('keydown', onKeydown);
    overlay.remove();
    onClose?.();
  };
  const onKeydown = (e) => {
    if (e.key === 'Escape') close();
  };

  overlay.addEventListener('click', (e) => {
    if (e.target === overlay || e.target.closest('[data-modal-close]')) close();
  });
  document.addEventListener('keydown', onKeydown);
  document.body.appendChild(overlay);
  // Structure canonique de l'app (cf. UserModal) : la boîte .modal passe en
  // display:flex via .open, .modal-content assure la carte centrée.
  requestAnimationFrame(() => {
    if (closed) return;
    overlay.classList.add('open');
    overlay.querySelector('.modal')?.classList.add('open');
  });
  overlay.querySelector('[data-modal-close]')?.focus?.();
  return { close, element: overlay, isClosed: () => closed };
}

export function confirmModal({ title = 'Confirmation', message = '', confirmLabel = 'Confirmer', cancelLabel = 'Annuler', danger = false } = {}) {
  return new Promise((resolve) => {
    let settled = false;
    const settle = (value) => { if (settled) return; settled = true; resolve(value); };
    const footer = `
      <button type="button" class="btn btn-secondary" data-confirm-cancel>${escapeHtml(cancelLabel)}</button>
      <button type="button" class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-confirm-ok>${escapeHtml(confirmLabel)}</button>
    `;
    const { close, element } = openModal({
      title,
      content: `<p style="margin:0">${escapeHtml(message)}</p>`,
      footer,
      size: 'sm',
      onClose: () => settle(false),
    });
    element.querySelector('[data-confirm-cancel]')?.addEventListener('click', () => { settle(false); close(); });
    element.querySelector('[data-confirm-ok]')?.addEventListener('click', () => { settle(true); close(); });
  });
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
