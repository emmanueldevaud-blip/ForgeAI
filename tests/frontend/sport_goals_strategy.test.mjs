import assert from 'node:assert/strict';
import fs from 'node:fs';

const source = fs.readFileSync(new URL('../../src/public/js/pages/SportGoalsPage.js', import.meta.url), 'utf8');
const router = fs.readFileSync(new URL('../../src/public/js/app-erp.js', import.meta.url), 'utf8');
assert.match(router, /addRoute\('\/sport\/goals'/);
assert.match(source, /data-course-open=/);
assert.match(source, /async _openCourse\(goalId\)/);
assert.match(source, /openStrategyPanel\(/);

console.log('Sport goals route opens the current course panel');
