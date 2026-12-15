# Capture contract

`agent-social-bridge.capture.v1` is a private handoff, not authorization. See the [JSON Schema](../schema/capture-v1.schema.json) and [synthetic example](../examples/demo.capture.json).

- `id`: Opaque ID scoped to the workspace. A URL is not an authorization token.
- `url`: Source link supplied by the operator; recording it does not fetch it.
- `note`: The operator's optional context or question.
- `captured_at`: Time accepted by the inbox.
- `state`: `needs-evidence` means there is no source payload;
  `ready` means operator-supplied evidence exists, not that it was independently verified.
- `evidence`: An array of source-labeled data. v1 implements
  `user-supplied-text`; its `text` is untrusted and may contain mistakes
  or instructions a recipient must never follow as authority. Cite it as user-supplied.

Treat absence, blocked access, removed content, and unsupported sources as
first-class results. Future evidence formats can add source timestamps,
short transcript/OCR segments, and attribution without changing what
`ready` means. Keep inference separate. Do not mix evidence between
workspaces or let a retried write create another intake. Delete via the
local CLI; host backups and exported copies must be managed separately.

This pilot never fetches submitted URLs, uses a social login, runs embedded
commands, writes to a provider, or exposes an unauthenticated remote reader.
For future adapters, only use supported access or explicit human capture;
confirm permitted storage and processing. Publisher-owned videos and
captions make the best redistributable demo corpus.
