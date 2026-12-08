import { toast } from '../components/Toast.js';

/**
 * Normalise un message d'erreur UI à partir d'une erreur API/JS.
 */
export function getErrorMessage(error, fallback = 'Une erreur est survenue.') {
  if (!error) return fallback;
  if (typeof error === 'string') return error;
  return (
    error?.data?.detail ||
    error?.detail ||
    error?.message ||
    fallback
  );
}

/**
 * Affiche une erreur normalisée via le toast partagé.
 */
export function notifyError(error, fallback = 'Une erreur est survenue.', duration = 4000) {
  const message = getErrorMessage(error, fallback);
  toast.show(message, 'error', duration);
  return message;
}
