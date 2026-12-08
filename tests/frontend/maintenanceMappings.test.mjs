// Tests des mappings Maintenance frontend/backend.
// Exécution : node tests/frontend/maintenanceMappings.test.mjs
import assert from 'node:assert/strict';
import {
  REQUEST_STATUSES, WORK_ORDER_STATUSES, PRIORITIES, MAINTENANCE_TYPES, PLAN_FREQUENCIES,
  normalizeRequestStatus, normalizeWorkOrderStatus, normalizePriority, normalizeMaintenanceType, normalizeFrequency,
  requestStatusLabel, workOrderStatusLabel, priorityLabel, maintenanceTypeLabel, frequencyLabel,
  isRequestClosed, isWorkOrderClosed, entityNumber, equipmentLabel, requesterLabel, responsibleLabel, providerLabel,
} from '../../src/public/js/utils/maintenanceMappings.js';

const failures = [];
function check(name, fn) {
  try { fn(); console.log(`  OK ${name}`); }
  catch (e) { failures.push(name); console.log(`  KO ${name}: ${e.message}`); }
}

check('request statuses canonical', () => {
  assert.deepEqual(REQUEST_STATUSES.map(s => s.value), ['nouvelle','a_qualifier','planifiee','en_cours','en_attente','terminee','cloturee','annulee']);
});
check('work order statuses canonical', () => {
  assert.deepEqual(WORK_ORDER_STATUSES.map(s => s.value), ['nouveau','planifie','en_cours','en_attente','termine','cloture','annule']);
});
check('priority/type/frequency canonical', () => {
  assert.deepEqual(PRIORITIES.map(s => s.value), ['basse','normale','haute','urgente','critique']);
  assert.deepEqual(MAINTENANCE_TYPES.map(s => s.value), ['corrective','preventive','conditionnelle','predictive','ameliorative']);
  assert.deepEqual(PLAN_FREQUENCIES.map(s => s.value), ['quotidienne','hebdomadaire','mensuelle','trimestrielle','semestrielle','annuelle']);
});

check('normalize legacy request/work order statuses', () => {
  assert.equal(normalizeRequestStatus('open'), 'nouvelle');
  assert.equal(normalizeRequestStatus('completed'), 'terminee');
  assert.equal(normalizeRequestStatus('cancelled'), 'annulee');
  assert.equal(normalizeWorkOrderStatus('draft'), 'nouveau');
  assert.equal(normalizeWorkOrderStatus('completed'), 'termine');
  assert.equal(normalizeWorkOrderStatus('cancelled'), 'annule');
});
check('normalize canonical/unknown/null statuses', () => {
  assert.equal(normalizeRequestStatus('en_cours'), 'en_cours');
  assert.equal(normalizeRequestStatus(null), 'nouvelle');
  assert.equal(normalizeRequestStatus(undefined), 'nouvelle');
  assert.equal(normalizeRequestStatus('inconnu'), 'inconnu');
});

check('normalize priorities/types/frequencies legacy', () => {
  assert.equal(normalizePriority('low'), 'basse');
  assert.equal(normalizePriority('medium'), 'normale');
  assert.equal(normalizePriority('critical'), 'critique');
  assert.equal(normalizeMaintenanceType('improvement'), 'ameliorative');
  assert.equal(normalizeFrequency('weekly'), 'hebdomadaire');
  assert.equal(normalizeFrequency('monthly'), 'mensuelle');
});
check('labels for canonical and legacy values', () => {
  assert.equal(requestStatusLabel('nouvelle'), 'Nouvelle');
  assert.equal(requestStatusLabel('open'), 'Nouvelle');
  assert.equal(workOrderStatusLabel('planifie'), 'Planifié');
  assert.equal(priorityLabel('urgent'), 'Urgente');
  assert.equal(maintenanceTypeLabel('preventive'), 'Préventive');
  assert.equal(frequencyLabel('trimestrielle'), 'Trimestrielle');
});
check('unknown label falls back to raw value', () => {
  assert.equal(requestStatusLabel('bizarre'), 'bizarre');
  assert.equal(priorityLabel(null), '-');
});

check('closed helpers', () => {
  assert.equal(isRequestClosed('terminee'), true);
  assert.equal(isRequestClosed('annulee'), true);
  assert.equal(isRequestClosed('open'), false); // open normalizes? no, maps to nouvelle
  assert.equal(isWorkOrderClosed('cloture'), true);
  assert.equal(isWorkOrderClosed('cancelled'), true);
});

check('entity/summary helpers', () => {
  assert.equal(entityNumber({ number: 'OT-1', reference: 'OLD' }), 'OT-1');
  assert.equal(entityNumber({ reference: 'OLD' }), 'OLD');
  assert.equal(equipmentLabel({ equipment_summary: { name: 'Pompe' } }), 'Pompe');
  assert.equal(equipmentLabel({ equipment: { name: 'Pompe2' } }), 'Pompe2');
  assert.equal(requesterLabel({ requested_by_summary: { display_name: 'Alice' } }), 'Alice');
  assert.equal(responsibleLabel({ responsible_summary: { display_name: 'Bob' } }), 'Bob');
  assert.equal(providerLabel({ provider_summary: { name: 'ACME' } }), 'ACME');
  assert.equal(providerLabel(null), '-');
});

if (failures.length) {
  console.error(`\n${failures.length} échec(s)`);
  process.exit(1);
}
console.log('Tous les tests maintenanceMappings sont OK');
