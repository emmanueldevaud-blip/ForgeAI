// Maintenance frontend/backend mapping (source of truth: app/schemas + app/services/maintenance.py)

export const REQUEST_STATUSES = [
  { value: 'nouvelle', label: 'Nouvelle' },
  { value: 'a_qualifier', label: 'À qualifier' },
  { value: 'planifiee', label: 'Planifiée' },
  { value: 'en_cours', label: 'En cours' },
  { value: 'en_attente', label: 'En attente' },
  { value: 'terminee', label: 'Terminée' },
  { value: 'cloturee', label: 'Clôturée' },
  { value: 'annulee', label: 'Annulée' },
];

export const WORK_ORDER_STATUSES = [
  { value: 'nouveau', label: 'Nouveau' },
  { value: 'planifie', label: 'Planifié' },
  { value: 'en_cours', label: 'En cours' },
  { value: 'en_attente', label: 'En attente' },
  { value: 'termine', label: 'Terminé' },
  { value: 'cloture', label: 'Clôturé' },
  { value: 'annule', label: 'Annulé' },
];

export const PRIORITIES = [
  { value: 'basse', label: 'Basse' },
  { value: 'normale', label: 'Normale' },
  { value: 'haute', label: 'Haute' },
  { value: 'urgente', label: 'Urgente' },
  { value: 'critique', label: 'Critique' },
];

export const MAINTENANCE_TYPES = [
  { value: 'corrective', label: 'Corrective' },
  { value: 'preventive', label: 'Préventive' },
  { value: 'conditionnelle', label: 'Conditionnelle' },
  { value: 'predictive', label: 'Prédictive' },
  { value: 'ameliorative', label: 'Améliorative' },
];

export const PLAN_FREQUENCIES = [
  { value: 'quotidienne', label: 'Quotidienne' },
  { value: 'hebdomadaire', label: 'Hebdomadaire' },
  { value: 'mensuelle', label: 'Mensuelle' },
  { value: 'trimestrielle', label: 'Trimestrielle' },
  { value: 'semestrielle', label: 'Semestrielle' },
  { value: 'annuelle', label: 'Annuelle' },
];

const LEGACY = {
  requestStatus: {
    open: 'nouvelle', in_progress: 'en_cours', on_hold: 'en_attente', completed: 'terminee', cancelled: 'annulee',
    planned: 'planifiee', draft: 'nouvelle',
  },
  workOrderStatus: {
    open: 'nouveau', in_progress: 'en_cours', on_hold: 'en_attente', completed: 'termine', cancelled: 'annule',
    planned: 'planifie', draft: 'nouveau',
  },
  priority: { low: 'basse', medium: 'normale', normal: 'normale', high: 'haute', urgent: 'urgente', critical: 'critique' },
  type: { preventive: 'preventive', predictive: 'predictive', improvement: 'ameliorative' },
  frequency: { daily: 'quotidienne', weekly: 'hebdomadaire', monthly: 'mensuelle', quarterly: 'trimestrielle', semiannual: 'semestrielle', yearly: 'annuelle' },
};

export function normalizeRequestStatus(v) { return LEGACY.requestStatus[v] || v || 'nouvelle'; }
export function normalizeWorkOrderStatus(v) { return LEGACY.workOrderStatus[v] || v || 'nouveau'; }
export function normalizePriority(v) { return LEGACY.priority[v] || v || 'normale'; }
export function normalizeMaintenanceType(v) { return LEGACY.type[v] || v || 'corrective'; }
export function normalizeFrequency(v) { return LEGACY.frequency[v] || v || 'mensuelle'; }

export function labelFor(options, value, normalize = (v) => v) {
  if (value === null || value === undefined || value === '') return '-';
  const v = normalize(value);
  return (options.find(o => o.value === v) || {}).label || value || '-';
}

export function requestStatusLabel(v) { return labelFor(REQUEST_STATUSES, v, normalizeRequestStatus); }
export function workOrderStatusLabel(v) { return labelFor(WORK_ORDER_STATUSES, v, normalizeWorkOrderStatus); }
export function priorityLabel(v) { return labelFor(PRIORITIES, v, normalizePriority); }
export function maintenanceTypeLabel(v) { return labelFor(MAINTENANCE_TYPES, v, normalizeMaintenanceType); }
export function frequencyLabel(v) { return labelFor(PLAN_FREQUENCIES, v, normalizeFrequency); }

export function isRequestClosed(status) {
  const s = normalizeRequestStatus(status);
  return ['terminee', 'cloturee', 'annulee'].includes(s);
}
export function isWorkOrderClosed(status) {
  const s = normalizeWorkOrderStatus(status);
  return ['termine', 'cloture', 'annule'].includes(s);
}

export function entityNumber(item) { return item?.number || item?.reference || ''; }
export function equipmentLabel(item) {
  return item?.equipment_summary?.name || item?.equipment?.name || item?.equipment_name || '-';
}
export function requesterLabel(item) {
  return item?.requested_by_summary?.display_name || item?.requested_by_user?.full_name || item?.requested_by_name || '-';
}
export function responsibleLabel(item) {
  return item?.responsible_summary?.display_name || item?.responsible?.full_name || item?.responsible_name || '-';
}
export function providerLabel(item) {
  return item?.provider_summary?.name || item?.provider?.name || item?.provider_name || '-';
}
