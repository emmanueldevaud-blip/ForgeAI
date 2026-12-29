import assert from 'node:assert/strict';
import fs from 'node:fs';

const source = fs.readFileSync(new URL('../../src/public/js/pages/SportStrategyPanel.js', import.meta.url), 'utf8')
  .replace(/^import\s[\s\S]*?from\s+['"][^'"]+['"];?\s*$/gm, '')
  .replace('export async function openStrategyPanel', 'async function openStrategyPanel');

const api = {
  listCheckpoints: async () => [], createCheckpoint: async () => {}, updateCheckpoint: async () => {}, deleteCheckpoint: async () => {},
  listSegments: async () => [], updateSegment: async () => {}, listNutritionSegments: async () => [],
  createNutritionSegment: async () => {}, updateNutritionSegment: async () => {}, recalculateRoadbook: async () => ({}),
  compareRoadbookStrategies: async () => null, listStrategies: async () => [], selectStrategy: async () => {},
  updateStrategy: async () => {}, updateRoadbook: async () => {}, listNutritionProducts: async () => [],
  createNutritionProduct: async () => {}, updateNutritionProduct: async () => {}, deleteNutritionProduct: async () => {},
};

function makeHarness(overrides = {}, checkpoint = false) {
  const focused = { isConnected: true, focus() { document.activeElement = this; } };
  const root = {
    html: '',
    set innerHTML(value) { this.html = String(value); },
    get innerHTML() { return this.html; },
    querySelector(selector) {
      if (selector === '.strategy-print-root') return { appendChild() {} };
      if (selector === '#cp-tbody') return tbody;
      if (selector === '[data-cp-save-all]') return saveButton;
      if (selector === '[data-cp-editor-msg]') return message;
      if (selector.startsWith('#course-tab-')) return tabs.find(tab => tab.id === selector.slice(1)) || null;
      return null;
    },
    querySelectorAll(selector) {
      if (selector === '[data-course-tab]') return tabs;
      if (selector === '[data-course-section]' || selector === '[role="tabpanel"]') return [];
      if (selector === '[data-cp-row]') return checkpoint ? [row] : [];
      if (selector === '[data-cp-move-up], [data-cp-move-down]') return checkpoint ? [moveDown] : [];
      return [];
    },
  };
  const dialog = { focus() { document.activeElement = this; }, getAttribute() { return null; } };
  const closeButton = { handlers: {}, addEventListener(type, fn) { this.handlers[type] = fn; }, focus() { document.activeElement = this; } };
  const modal = {
    handlers: {}, removed: false,
    set innerHTML(value) { this.html = value; }, get innerHTML() { return this.html; },
    addEventListener(type, fn) { this.handlers[type] = fn; },
    querySelector(selector) { return selector === '#strategy-panel-root' ? root : selector === '[role="dialog"]' ? dialog : null; },
    querySelectorAll(selector) {
      if (selector === '[data-close]') return [closeButton];
      if (selector.startsWith('button:not')) return [firstFocusable, lastFocusable];
      return [];
    },
    contains(node) { return node === dialog || node === firstFocusable || node === lastFocusable || node === closeButton; },
    remove() { this.removed = true; },
  };
  const firstFocusable = { focus() { document.activeElement = this; }, closest() { return null; } };
  const lastFocusable = { focus() { document.activeElement = this; }, closest() { return null; } };
  const tabs = ['roadbook', 'strategie', 'nutrition', 'params'].map(key => ({
    id: `course-tab-${key}`, key, handlers: {},
    addEventListener(type, fn) { this.handlers[type] = fn; },
    getAttribute(name) { return name === 'data-course-tab' ? this.key : null; },
    focus() { document.activeElement = this; },
  }));
  const message = { textContent: '' };
  const barrier = {
    value: 'broken', attrs: {}, focused: false,
    setAttribute(name, value) { this.attrs[name] = value; }, focus() { this.focused = true; document.activeElement = this; },
  };
  const nextRow = {};
  const row = {
    style: {}, getAttribute(name) { return name === 'data-cp-row' ? '1' : null; },
    querySelector(selector) { return selector.includes('barrier_time_min_from_start') ? barrier : null; },
    closest() { return this; },
    get nextElementSibling() { return nextRow; },
  };
  const tbody = {
    inserted: null,
    querySelectorAll(selector) { return selector === 'tr[data-cp-row]' ? [row] : []; },
    insertBefore(node, target) { this.inserted = [node, target]; },
  };
  const moveDown = {
    handler: null,
    addEventListener(type, fn) { if (type === 'click') this.handler = fn; },
    closest() { return row; },
    hasAttribute(name) { return name === 'data-cp-move-down'; },
  };
  const saveButton = { disabled: false, handlers: {}, addEventListener(type, fn) { this.handlers[type] = fn; } };
  const previous = focused;
  const document = { activeElement: previous, body: { appendChild() {} }, createElement() { return modal; } };
  const stubs = { ...api, ...overrides };
  const makePanel = new Function(...Object.keys(stubs), 'document', 'window', `${source}; return openStrategyPanel;`);
  return { open: makePanel(...Object.values(stubs), document, { print() {} }), root, modal, tabs, document, previous, firstFocusable, lastFocusable, message, barrier, saveButton, moveDown, tbody, row, nextRow };
}

let createCalls = 0;
const loadFailure = makeHarness({ listCheckpoints: async () => { throw new Error('checkpoints unavailable'); } });
await loadFailure.open({ roadbook: { id: 8, nom_course: 'Test' } });
assert.match(loadFailure.root.innerHTML, /role="alert"[^>]*>checkpoints unavailable/);

const invalidBarrier = makeHarness({ listCheckpoints: async () => [{ id: 1 }] , createCheckpoint: async () => { createCalls++; } }, true);
await invalidBarrier.open({ roadbook: { id: 8, nom_course: 'Test' } });
await invalidBarrier.saveButton.handlers.click();
assert.equal(createCalls, 0, 'invalid barrier must prevent persistence');
assert.equal(invalidBarrier.barrier.attrs['aria-invalid'], 'true');
assert.equal(invalidBarrier.barrier.focused, true);
assert.match(invalidBarrier.message.textContent, /format HH:MM/);
assert.match(invalidBarrier.root.innerHTML, /aria-label="Heure de barriere du checkpoint/);
invalidBarrier.moveDown.handler();
assert.deepEqual(invalidBarrier.tbody.inserted, [invalidBarrier.nextRow, invalidBarrier.row]);
assert.match(invalidBarrier.message.textContent, /Ordre modifi/);

const accessible = makeHarness();
await accessible.open({ roadbook: { id: 8, nom_course: 'Test' } });
assert.match(accessible.modal.innerHTML, /role="dialog" aria-modal="true"/);
assert.match(accessible.root.innerHTML, /role="tablist"/);
assert.match(accessible.root.innerHTML, /aria-controls="course-panel-roadbook"/);
assert.match(source, /role="tabpanel"/);
assert.equal(accessible.document.activeElement, accessible.modal.querySelector('[role="dialog"]'));
accessible.document.activeElement = accessible.tabs[0];
let prevented = false;
accessible.tabs[0].handlers.keydown({ key: 'ArrowRight', preventDefault() { prevented = true; } });
assert.equal(prevented, true);
assert.match(accessible.root.innerHTML, /id="course-tab-strategie"[^>]*aria-selected="true"/);
accessible.document.activeElement = accessible.lastFocusable;
prevented = false;
accessible.modal.handlers.keydown({ key: 'Tab', shiftKey: false, preventDefault() { prevented = true; } });
assert.equal(prevented, true);
assert.equal(accessible.document.activeElement, accessible.firstFocusable);
prevented = false;
accessible.modal.handlers.keydown({ key: 'Tab', shiftKey: true, preventDefault() { prevented = true; } });
assert.equal(prevented, true);
assert.equal(accessible.document.activeElement, accessible.lastFocusable);
accessible.modal.handlers.keydown({ key: 'Escape', preventDefault() {} });
assert.equal(accessible.modal.removed, true);
assert.equal(accessible.document.activeElement, accessible.previous);

console.log('Sport strategy panel: load errors, barrier validation, keyboard reorder, tabs and modal focus OK');
