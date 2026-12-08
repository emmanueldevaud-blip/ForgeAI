export const TABS = [
  { key: 'details', label: 'Suivi', permission: 'domotique.view' },
  { key: 'equipment', label: 'Équipements', permission: 'domotique.view' },
  { key: 'config', label: 'Paramètres', permission: 'domotique.configure' },
];

export const CYCLE_STATUS_LABELS = {
  preparing: 'Préparation',
  running: 'En cours',
  paused: 'Pause',
  completed: 'Terminé',
  stopped: 'Arrêté',
  error: 'Erreur',
};

export const OUTPUT_ROLES = {
  heater: 'Chauffage',
  cooler: 'Refroidissement',
  fan: 'Ventilation',
  humidifier: 'Humidificateur',
  dehumidifier: 'Déshumidificateur',
  other: 'Autre',
};

export const EXIT_CONDITION_LABELS = {
  time: 'Durée',
  manual: 'Manuelle',
};

const EVENT_ICONS = {
  cycle_started: '▶',
  cycle_resumed: '▶',
  cycle_paused: '⏸',
  cycle_stopped: '⏹',
  cycle_completed: '🏁',
  cycle_created: '＋',
  phase_change: '→',
  command: '⚡',
  manual_command: '⚡',
  output_mode: '⚙',
  command_error: '✕',
  alert_temperature: '🌡',
  alert_humidity: '💧',
  sensor_stale: '⚠',
  comm_connect: '🟢',
  comm_disconnect: '🔴',
  out_of_range_temperature: '🌡',
  in_range_temperature: '🌡',
  out_of_range_humidity: '💧',
  in_range_humidity: '💧',
};

export const OUTPUT_ROLE_OPTIONS = [
  { value: 'heater', label: 'Chauffage' },
  { value: 'cooler', label: 'Refroidissement' },
  { value: 'fan', label: 'Ventilation' },
  { value: 'humidifier', label: 'Humidificateur' },
  { value: 'dehumidifier', label: 'Déshumidificateur' },
  { value: 'other', label: 'Autre' },
];

export const EXIT_CONDITIONS = [
  { value: 'time', label: 'Durée' },
  { value: 'manual', label: 'Manuelle' },
];

export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function num(value) {
  if (value == null || Number.isNaN(Number(value))) return '\u2014';
  return Number(value).toLocaleString('fr-FR', { maximumFractionDigits: 1 });
}

export function parseUTCToLocale(value, options) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value ?? '');
  const normalized = typeof value === 'string' && !/[zZ]|[+-]\d{2}:\d{2}$/.test(value)
    ? new Date(`${value}Z`)
    : date;
  return (Number.isNaN(normalized.getTime()) ? date : normalized).toLocaleString('fr-FR', options);
}

export function relativeTime(value) {
  if (!value) return '\u2014';
  let ts;
  if (typeof value === 'number') {
    ts = value;
  } else {
    const parsed = new Date(value);
    if (Number.isNaN(parsed.getTime())) return '\u2014';
    const normalized = typeof value === 'string' && !/[zZ]|[+-]\d{2}:\d{2}$/.test(value)
      ? new Date(`${value}Z`)
      : parsed;
    ts = (Number.isNaN(normalized.getTime()) ? parsed : normalized).getTime();
  }
  const diff = Date.now() - ts;
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return "a l'instant";
  if (minutes < 60) return `il y a ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `il y a ${hours} h`;
  const days = Math.floor(hours / 24);
  return `il y a ${days} j`;
}

export function duration(from) {
  if (!from) return '\u2014';
  const parsed = new Date(from);
  if (Number.isNaN(parsed.getTime())) return '\u2014';
  const start = typeof from === 'string' && !/[zZ]|[+-]\d{2}:\d{2}$/.test(from)
    ? new Date(`${from}Z`)
    : parsed;
  const ms = Date.now() - (Number.isNaN(start.getTime()) ? parsed : start).getTime();
  const hours = Math.floor(ms / 3600000);
  const minutes = Math.floor((ms % 3600000) / 60000);
  if (hours >= 24) {
    const days = Math.floor(hours / 24);
    return `${days} j ${hours % 24} h`;
  }
  return `${hours} h ${String(minutes).padStart(2, '0')} min`;
}
