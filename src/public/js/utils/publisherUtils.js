/**
 * Utilitaires purs Publisher/Community Manager (sans état).
 */

/** Détail API lisible (FastAPI `detail`, message JS ou erreur réseau). */
export function errorDetail(error) {
  const detail = error?.data?.detail ?? error?.detail ?? error?.message
    ?? String(error ?? 'Erreur inconnue');
  if (Array.isArray(detail)) {
    return detail.map(d => `${d?.loc ? `${d.loc.join('.')}: ` : ''}${d?.msg || ''}`.trim()).join(' | ');
  }
  return String(detail);
}

/** Préfixe l'erreur avec son statut HTTP quand il est connu. */
export function errorLabel(error) {
  const status = error?.status ?? error?.serverDraftError?.status;
  return `${errorDetail(error)}${status ? ` (${status})` : ''}`;
}

/** Cause explicite d'un échec de création serveur de brouillon (A01). */
export function serverDraftErrorLabel(serverError, action) {
  const detail = errorDetail(serverError || 'création serveur indisponible');
  const status = serverError?.status ? ` (${serverError.status})` : '';
  const hint = /stratégie/i.test(detail)
    ? ' Configurez une stratégie éditoriale pour activer la sauvegarde serveur.'
    : '';
  return `${action} : ${detail}${status}. Le contenu reste conservé localement.${hint}`;
}

/** Normalise un identifiant d'URL (le segment peut être une chaîne). */
export function positiveId(value) {
  if (value === null || value === undefined || value === '') return null;
  const raw = String(value).trim();
  if (!/^\d+$/.test(raw)) return null;
  const id = Number(raw);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}
