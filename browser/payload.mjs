const bytes = (text) => new TextEncoder().encode(text).length;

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
  if (parsed.protocol !== 'https:' || parsed.username || parsed.password || parsed.port ||
      /[\s\x00-\x1f\x7f\\]/u.test(values[0])) throw new Error('Use a plain HTTPS link.');
  if (values.some((value, i) => bytes(value) > [4096, 8192, 24576][i] || value.includes('\0'))) {
    throw new Error('The capture is too large. Shorten the note or selected text.');
  }
  return { url: values[0], note: values[1], evidence: values[2], request_id: requestId };
}
