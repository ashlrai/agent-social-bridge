import { captureFields, readPageSelection, selectionPreview, serializeCapture, sourceForPreview } from './payload.mjs';

const url = document.querySelector('#url');
const note = document.querySelector('#note');
const evidence = document.querySelector('#evidence');
const status = document.querySelector('#status');
const confirmation = document.querySelector('#confirm-truncation');

try {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const source = sourceForPreview(tab?.url);
  if (source) {
    if (url.value === '') url.value = source;
    const [capture] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: readPageSelection,
    });
    if (evidence.value === '' && typeof capture?.result?.text === 'string') {
      const preview = selectionPreview(capture.result);
      evidence.value = preview.text;
      if (preview.overflow) {
        confirmation.disabled = false;
        confirmation.required = true;
        document.querySelector('#selection-warning').hidden = false;
      }
    }
  }
} catch {
  status.textContent = 'This tab does not support selection capture. You can paste the link and text.';
}

let previousInput;
let previousId;
document.querySelector('form').addEventListener('submit', (event) => {
  event.preventDefault();
  try {
    if (confirmation.required && !confirmation.checked) {
      throw new Error('Confirm that you want to save only the text shown.');
    }
    const input = captureFields({ url: url.value, note: note.value, evidence: evidence.value });
    const serialized = JSON.stringify(input);
    if (previousInput !== serialized) {
      previousId = crypto.randomUUID();
      previousInput = serialized;
    }
    const object = URL.createObjectURL(new Blob([serializeCapture({ ...input, request_id: previousId })],
      { type: 'application/json' }));
    const download = document.createElement('a');
    download.href = object;
    download.download = 'agent-social-capture.json';
    document.body.append(download);
    download.click();
    download.remove();
    setTimeout(() => URL.revokeObjectURL(object), 1000);
    status.textContent = 'Capture file created. Import it into your private inbox.';
  } catch (error) {
    status.textContent = error.message || 'Capture could not be saved.';
  }
});
