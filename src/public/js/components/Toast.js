export function createToastManager() {
  let container = null;

  function ensureContainer() {
    if (container && document.body.contains(container)) return container;
    const existing = document.getElementById('toast-container');
    if (existing) {
      container = existing;
      return container;
    }
    container = document.createElement('div');
    container.id = 'toast-container';
    container.className = 'toast-container';
    container.setAttribute('aria-live', 'polite');
    container.setAttribute('aria-atomic', 'true');
    document.body.appendChild(container);
    return container;
  }

  function show(message, type = 'info', duration = 3500) {
    const host = ensureContainer();
    const el = document.createElement('div');
    // Compat: support existing CSS conventions (toast--success / toast-success / show / toast--visible)
    el.className = `toast toast-${type} toast--${type}`;
    el.setAttribute('role', type === 'error' ? 'alert' : 'status');
    el.textContent = message;
    host.appendChild(el);
    requestAnimationFrame(() => {
      el.classList.add('show');
      el.classList.add('toast--visible');
    });
    setTimeout(() => {
      el.classList.remove('show');
      el.classList.remove('toast--visible');
      setTimeout(() => el.remove(), 250);
    }, duration);
  }

  return {
    show,
    success: (msg, d) => show(msg, 'success', d),
    error: (msg, d) => show(msg, 'error', d),
    info: (msg, d) => show(msg, 'info', d),
    warning: (msg, d) => show(msg, 'warning', d),
  };
}

export const toast = createToastManager();
