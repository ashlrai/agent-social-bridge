import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { captureFields, sourceForPreview } from './payload.mjs';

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
