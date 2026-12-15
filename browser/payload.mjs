const encoder = new TextEncoder();
const bytes = (text) => encoder.encode(text).length;
const EVIDENCE_BYTES = 24576;
const IMPORT_BYTES = 160 * 1024;

// Chrome serializes this function into the active page; it must be self-contained.
export function readPageSelection() {
  const text = String(globalThis.getSelection()?.toString() ?? '');
  return { text: text.slice(0, 24576), overflow: text.length > 24576 };
}

export function selectionPreview(capture) {
  let count = 0;
  let end = 0;
  for (const ch of capture.text) {
    count += bytes(ch);
    if (count > EVIDENCE_BYTES) break;
    end += ch.length;
  }
  const overflow = capture.overflow || end < capture.text.length;
  let text = capture.text.slice(0, end);
  // The initial transport cut can land within a UTF-16 surrogate pair.
  if (overflow && /[\uD800-\uDBFF]$/u.test(text)) text = text.slice(0, -1);
  return { text, overflow };
}

export function sourceForPreview(raw) {
  let url;
  try { url = new URL(raw); } catch { return ''; }
  if (url.protocol !== 'https:' || url.username || url.password || url.port) return '';
  const youtube = url.hostname === 'www.youtube.com' || url.hostname === 'youtube.com';
  const video = youtube && url.pathname === '/watch' ? url.searchParams.get('v') : null;
  url.search = '';
  url.hash = '';
  if (video && /^[a-zA-Z0-9_-]{11}$/.test(video)) url.searchParams.set('v', video);
  return url.href;
}

export function captureFields({ url, note, evidence, requestId }) {
  const values = [url.trim(), note.trim(), evidence.trim()];
  const parsed = new URL(values[0]);
  if (!/^https:\/\/[^/?#]+/i.test(values[0]) || parsed.protocol !== 'https:' || parsed.username || parsed.password || parsed.port ||
      /[\s\x00-\x1f\x7f\\]/u.test(values[0])) throw new Error('Use a plain HTTPS link.');
  if (values.some((value, i) => bytes(value) > [4096, 8192, EVIDENCE_BYTES][i] || value.includes('\0'))) {
    throw new Error('The capture is too large. Shorten the note or selected text.');
  }
  return { url: values[0], note: values[1], evidence: values[2], request_id: requestId };
}

// Match the local importer's limit on the final UTF-8 JSON, not just the raw fields.
export function serializeCapture(input) {
  const json = JSON.stringify(input);
  if (bytes(json) > IMPORT_BYTES) {
    throw new Error('The capture file is too large to import. Shorten the note or selected text.');
  }
  return json;
}
