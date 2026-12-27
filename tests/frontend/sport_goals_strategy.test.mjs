import assert from 'node:assert/strict';
import fs from 'node:fs';

const source = fs.readFileSync(new URL('../../src/public/js/pages/SportGoalsPage.js', import.meta.url), 'utf8')
  .replace(/^import\s[\s\S]*?from\s+['"][^'"]+['"];?\s*$/gm, '')
  .replace(/export class/g, 'class')
  .replace(/export function/g, 'function');

assert.doesNotMatch(source, /listRoadbooks|data-roadbook|Roadmap/);

let modalConfig;
let modalClosed = false;
let nextStrategy = '';
let saveError = null;
let savedGoalId;
let savedPayload;
const message = { textContent: '' };
const submit = { disabled: false, textContent: '' };
const form = {
  handlers: {},
  addEventListener(type, handler) { this.handlers[type] = handler; },
  querySelector() { return message; },
};
const modal = {
  element: { querySelector(selector) { return selector === '#goal-strategy-form' ? form : submit; } },
  close() { modalClosed = true; },
};
const openModal = (config) => { modalConfig = config; return modal; };
const updateSportGoal = async (id, payload) => {
  if (saveError) throw saveError;
  savedGoalId = id;
  savedPayload = payload;
};
const SportGoalsPage = new Function('openModal', 'updateSportGoal', `${source}; return SportGoalsPage;`)(openModal, updateSportGoal);

globalThis.document = {
  createElement() {
    let text = '';
    return { set textContent(value) { text = String(value); }, get innerHTML() { return text; } };
  },
};
globalThis.FormData = class {
  get() { return nextStrategy; }
};

const page = new SportGoalsPage(null);
page.goals = [{ id: 12, name: 'Trail test', metadata_json: { race_strategy: 'Départ prudent', preserved: true } }];
page.initialize = async () => {};
page._renderContent = () => {};

assert.match(page._goalCard(page.goals[0]), /data-goal-strategy="12">Stratégie/);
assert.match(page._goalCard({ id: 13, name: 'Sans stratégie' }), /data-goal-strategy="13">Stratégie/);

page._openStrategyModal(12);
assert.match(modalConfig.title, /Trail test/);
assert.match(modalConfig.content, /Départ prudent/);
nextStrategy = '  Gestion régulière des ravitos  ';
await form.handlers.submit({ preventDefault() {} });
assert.equal(savedGoalId, 12);
assert.deepEqual(savedPayload.metadata_json, { race_strategy: 'Gestion régulière des ravitos', preserved: true });
assert.equal(modalClosed, true);

modalClosed = false;
page.goals = [{ id: 13, name: 'Sans stratégie', metadata_json: {} }];
page._openStrategyModal(13);
assert.match(modalConfig.content, /placeholder="Départ prudent/);

saveError = Object.assign(new Error('API indisponible'), { data: { detail: 'API indisponible' } });
page._openStrategyModal(13);
await form.handlers.submit({ preventDefault() {} });
assert.equal(message.textContent, 'API indisponible');
assert.equal(submit.disabled, false);
assert.equal(modalClosed, false);

console.log('Sport goals strategy flow: button, consultation, persistence and save error OK');
