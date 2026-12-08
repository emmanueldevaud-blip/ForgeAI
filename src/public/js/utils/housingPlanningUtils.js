export const DAY_NAMES_SHORT = ['Dim', 'Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam'];
export const MONTH_NAMES = ['Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre', 'Octobre', 'Novembre', 'Décembre'];

export const STATUS_LABELS = { pre_reserved: 'Pré-réservé', confirmed: 'Confirmé' };
export const STATUS_COLORS = {
  pre_reserved: { bg: '#fef3c7', border: '#f59e0b', text: '#92400e' },
  confirmed: { bg: '#dcfce7', border: '#22c55e', text: '#166534' },
};

export const CLEANING_STATUS_LABELS = {
  not_planned: 'Non planifié',
  planned: 'Planifié',
  in_progress: 'Planification en cours',
  completed: 'Terminé',
  verified: 'Vérifié',
};
export const CLEANING_STATUS_COLORS = {
  not_planned: '#ef4444',
  planned: '#22c55e',
  in_progress: '#f59e0b',
  completed: '#10b981',
  verified: '#6b7280',
};

export function formatDateISO(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export function getNextWeekdayAfter(dateValue) {
  const date = new Date(`${dateValue.slice(0, 10)}T00:00:00`);
  date.setDate(date.getDate() + 1);
  while (date.getDay() === 0 || date.getDay() === 6) {
    date.setDate(date.getDate() + 1);
  }
  return formatDateISO(date);
}

export function parseRoomNames(str, count) {
  let names = [];
  try { names = JSON.parse(str || '[]'); } catch { names = []; }
  return Array.from({ length: count }, (_, i) => names[i] || `Chambre ${i + 1}`);
}

export function formatDateShort(d) {
  return d.toLocaleDateString('fr-FR', { day: 'numeric' });
}

export function getOccupantDisplayName(occ) {
  if (!occ) return '';
  return `${occ.last_name || ''} ${occ.first_name || ''}`.trim();
}
