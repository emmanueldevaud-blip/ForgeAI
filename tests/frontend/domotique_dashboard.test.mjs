import assert from 'node:assert/strict';
import {
  temperatureTrend,
  temperatureSparkline,
  dryingTimeline,
} from '../../src/public/js/pages/DomotiqueDashboardPage.js';

assert.equal(temperatureTrend([]), null);
assert.equal(temperatureTrend([{ v: 12 }]), null);
assert.match(temperatureTrend([{ v: 10 }, { v: 11 }, { v: 12 }]).label, /En hausse/);
assert.match(temperatureTrend([{ v: 12 }, { v: 11 }, { v: 10 }]).label, /En baisse/);
assert.match(temperatureSparkline([]), /Aucune mesure disponible/);
assert.match(temperatureSparkline([{ v: 14.2 }]), /Une mesure de température/);
assert.match(temperatureSparkline([{ v: 14 }, { v: 15 }]), /<polyline/);

const timeline = dryingTimeline({
  active: true,
  current_phase_order: 2,
  phases: [
    { order: 3, name: 'Séchage final' },
    { order: 1, name: 'Étuvage', min_duration_hours: 24, max_duration_hours: 48 },
    { order: 2, name: 'Ressuyage' },
  ],
});
assert.match(timeline, /Étuvage/);
assert.match(timeline, /Terminée/);
assert.match(timeline, /En cours/);
assert.match(timeline, /À venir/);
assert.match(timeline, /24 h – 48 h max/);
assert.match(dryingTimeline({ active: false, phases: [] }), /Aucune étape de séchage disponible/);
assert.match(dryingTimeline({ active: true, phases: [] }), /Aucune étape de séchage disponible/);

console.log('Domotique dashboard helpers: OK');
