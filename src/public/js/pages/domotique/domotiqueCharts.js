import { escapeHtml, num } from './domotiqueShared.js';

function parseUTCms(value) {
  if (!value) return NaN;
  const s = String(value);
  const utc = s.endsWith('Z') || s.includes('+') || /T.*-\d{2}:?\d{2}$/.test(s) ? s : s + 'Z';
  const t = new Date(utc).getTime();
  return Number.isNaN(t) ? NaN : t;
}

export function lineChart(points, target, cssClass) {
  if (!points || points.length < 2) {
    return '<p class="text-muted">Pas encore de mesures pour cette période.</p>';
  }
  const width = 720;
  const height = 220;
  const padX = 8;
  const padTop = 12;
  const padBottom = 24;
  const values = points.map((point) => point.v);
  let min = Math.min(...values);
  let max = Math.max(...values);
  if (target != null) {
    min = Math.min(min, target);
    max = Math.max(max, target);
  }
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const span = max - min;
  const times = points.map((point) => parseUTCms(point.t));
  const t0 = Number.isFinite(times[0]) ? times[0] : Date.now();
  const t1 = Number.isFinite(times[times.length - 1]) ? times[times.length - 1] : t0 + 1;
  const tSpan = Math.max(1, t1 - t0);
  const x = (t) => padX + ((t - t0) / tSpan) * (width - padX * 2);
  const y = (v) => padTop + (1 - (v - min) / span) * (height - padTop - padBottom);
  const path = points.map((point, index) => `${index ? 'L' : 'M'}${x(times[index]).toFixed(1)},${y(point.v).toFixed(1)}`).join(' ');
  const targetLine = target != null
    ? `<line x1="${padX}" y1="${y(target).toFixed(1)}" x2="${width - padX}" y2="${y(target).toFixed(1)}" class="domo-line-target" />
       <text x="${width - padX - 4}" y="${(y(target) - 4).toFixed(1)}" class="domo-line-target-label" text-anchor="end">cible ${num(target)}</text>`
    : '';
  const firstLabel = new Date(t0).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  const lastLabel = new Date(t1).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  return `
    <div class="domo-chart-wrap">
      <svg class="domo-chart ${cssClass}" viewBox="0 0 ${width} ${height}" role="img" aria-label="Courbe">
        ${targetLine}
        <path d="${path}" class="domo-line" fill="none" />
      </svg>
      <div class="domo-chart-labels"><span>${firstLabel}</span><span>${num(min)} — ${num(max)}</span><span>${lastLabel}</span></div>
    </div>`;
}

export function outputsChart(seriesList, history) {
  const usable = (seriesList || []).filter((item) => item.points && item.points.length);
  if (!usable.length) {
    return '<p class="text-muted">Aucun historique de sorties pour cette période.</p>';
  }
  const width = 720;
  const labelW = 150;
  const laneH = 34;
  const padTop = 10;
  const padBottom = 20;
  const height = padTop + usable.length * laneH + padBottom;
  const t0 = parseUTCms(history?.start) || (Date.now() - 86400000);
  const t1 = Math.max(parseUTCms(history?.end) || Date.now(), t0 + 1000);
  const x = (t) => labelW + ((t - t0) / Math.max(1, t1 - t0)) * (width - labelW - 8);
  const colors = ['#2e7d32', '#c62828', '#1565c0', '#6a1b9a', '#ef6c00', '#00838f', '#5d4037', '#455a64'];
  const lanes = usable.map((item, laneIndex) => {
    const top = padTop + laneIndex * laneH + 4;
    const bottom = top + laneH - 14;
    let path = '';
    let prevY = null;
    item.points.forEach((point, i) => {
      const px = Math.min(width - 8, Math.max(labelW, x(parseUTCms(point.t))));
      const py = point.v ? top : bottom;
      if (i === 0) path += `M${px.toFixed(1)},${py.toFixed(1)}`;
      else path += ` L${px.toFixed(1)},${prevY.toFixed(1)} L${px.toFixed(1)},${py.toFixed(1)}`;
      prevY = py;
    });
    path += ` L${(width - 8).toFixed(1)},${prevY.toFixed(1)}`;
    const color = colors[item.index % colors.length];
    const middle = (top + bottom) / 2 + 4;
    return `
      <text x="0" y="${middle.toFixed(1)}" class="domo-lane-label">${escapeHtml(item.name)}</text>
      <line x1="${labelW}" y1="${bottom.toFixed(1)}" x2="${width - 8}" y2="${bottom.toFixed(1)}" class="domo-lane-base" />
      <path d="${path}" fill="none" stroke="${color}" stroke-width="2" />`;
  });
  const firstLabel = new Date(t0).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  const lastLabel = new Date(t1).toLocaleString('fr-FR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  return `
    <div class="domo-chart-wrap">
      <svg class="domo-chart domo-chart--outputs" viewBox="0 0 ${width} ${height}" role="img" aria-label="État des sorties">${lanes.join('')}</svg>
      <div class="domo-chart-labels"><span>${firstLabel}</span><span>haut = ON · bas = OFF</span><span>${lastLabel}</span></div>
    </div>`;
}
