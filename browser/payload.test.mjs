import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { captureFields, readPageSelection, selectionPreview, serializeCapture, sourceForPreview } from './payload.mjs';

test('default preview removes query and fragment; preserves a standard video identifier', () => {
  assert.equal(sourceForPreview('https://example.com/story?session=fixture#example'), 'https://example.com/story');
  assert.equal(sourceForPreview('https://www.youtube.com/watch?v=dQw4w9WgXcQ&feature=share'), 'https://www.youtube.com/watch?v=dQw4w9WgXcQ');
  assert.equal(sourceForPreview('http://example.com'), '');
  assert.equal(sourceForPreview('https://reader:fixture@example.com/'), '');
});

test('export preserves reviewed content, validates size and rejects non-HTTPS', () => {
  assert.deepEqual(captureFields({url:' https://example.com/story ', note:' ask ', evidence:' quote ', requestId:'fixture'}),
    {url:'https://example.com/story', note:'ask', evidence:'quote', request_id:'fixture'});
  assert.throws(() => captureFields({url:'file:///sample', note:'', evidence:''}));
  assert.throws(() => captureFields({url:'https://example.com', note:'', evidence:'é'.repeat(15000)}));
});

test('truncated selections show overflow even if trimming loses the lookahead', () => {
  const a = 'a'.repeat(24576);
  const original = globalThis.getSelection;
  try {
    globalThis.getSelection = () => a + ' TAIL';
    assert.deepEqual(selectionPreview(readPageSelection()), { text: a, overflow: true });
    globalThis.getSelection = () => a;
    assert.deepEqual(selectionPreview(readPageSelection()), { text: a, overflow: false });
    globalThis.getSelection = () => a.slice(1) + '😀';
    assert.deepEqual(selectionPreview(readPageSelection()), { text: a.slice(1), overflow: true });
    globalThis.getSelection = () => 'é'.repeat(14000);
    assert.deepEqual(selectionPreview(readPageSelection()), { text: 'é'.repeat(12288), overflow: true });
  } finally {
    if (original === undefined) delete globalThis.getSelection;
    else globalThis.getSelection = original;
  }
});

test('capture rejects URL forms only the browser would repair', () => {
  for (const url of ['https:example.com', 'https:///example.com', 'https://?example.com']) {
    assert.throws(() => captureFields({ url, note: '', evidence: '' }));
  }
  assert.equal(captureFields({url:'https://example.com:443/a?b=c', note:'', evidence:''}).url,
    'https://example.com:443/a?b=c');
});

test('the final download honors the importer limit after JSON escaping', () => {
  const url = 'https://example.com/';
  const escaped = 'a' + '\x01'.repeat(8190) + 'b';
  const large = captureFields({url, note:escaped, evidence:escaped.repeat(3), requestId:'fixture'});
  assert.throws(() => serializeCapture(large), /too large to import/);
  const small = { ...large, note: '', evidence: 'quoted \x01 text' };
  assert.deepEqual(JSON.parse(serializeCapture(small)), small);
});

test('a reviewed download imports into a private workspace', () => {
  const root = mkdtempSync(join(tmpdir(), 'bridge-browser-test-'));
  try {
    const url = 'https://example.com:443/a?b=c';
    const note = 'Review this';
    const evidence = 'Quoted unicode: café';
    const saved = join(root, 'capture.json');
    writeFileSync(saved, serializeCapture(captureFields({ url, note, evidence, requestId: 'browser-fixture' })));
    const cli = fileURLToPath(new URL('../bridge.py', import.meta.url));
    const args = [cli, '--workspace', join(root, 'workspace'), 'import', saved];
    const first = JSON.parse(execFileSync('python3', args, { encoding: 'utf8' }));
    const second = JSON.parse(execFileSync('python3', args, { encoding: 'utf8' }));
    assert.match(first.id, /^[a-f0-9]{32}$/);
    assert.deepEqual(first, second);
    assert.equal(first.url, url);
    assert.equal(first.note, note);
    assert.equal(first.evidence[0].text, evidence);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('the popup requires an explicit choice before downloading a truncated excerpt', async () => {
  const fields = Object.fromEntries(['#url', '#note', '#evidence', '#status', '#selection-warning', '#confirm-truncation']
    .map(id => [id, { value: '', hidden: true, disabled: true, required: false, checked: false }]));
  let submit;
  let downloads = 0;
  globalThis.document = {
    querySelector: id => id === 'form' ? { addEventListener: (_, fn) => { submit = fn; } } : fields[id],
    createElement: () => ({ click: () => { downloads++; }, remove() {} }),
    body: { append() {} },
  };
  globalThis.chrome = {
    tabs: { query: async () => [{ id: 1, url: 'https://example.com/story' }] },
    scripting: { executeScript: async () => [{ result: { text: 'a'.repeat(24576), overflow: true } }] },
  };
  try {
    await import('./capture.mjs');
    const checkbox = fields['#confirm-truncation'];
    assert.equal(fields['#selection-warning'].hidden, false);
    assert.equal(checkbox.required, true);
    assert.equal(checkbox.disabled, false);
    submit({ preventDefault() {} });
    assert.equal(downloads, 0);
    assert.match(fields['#status'].textContent, /Confirm/);
    checkbox.checked = true;
    submit({ preventDefault() {} });
    assert.equal(downloads, 1);
  } finally {
    delete globalThis.document;
    delete globalThis.chrome;
  }
});
