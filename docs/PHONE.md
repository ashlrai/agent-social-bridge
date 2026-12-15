# Phone capture pilot

The included capture server binds to 127.0.0.1. That is not an iPhone address.
Do not open a public tunnel to it. For a team pilot, first configure a private
HTTPS ingress you already administer that can reach the Mac's loopback service.
Require device access, restrict forwarding to POST /captures, and keep the
capture bearer token separate from the local MCP reader. This repository does
not configure or enable ingress.

On the Mac, set `SOCIAL_BRIDGE_CAPTURE_TOKEN` locally to a new high-entropy
token, then run:

```sh
python3 bridge.py --workspace ~/.agent-social-bridge/pilot serve --port 8765
```

The private ingress must forward the Host header as `127.0.0.1:8765`
and pass the authorization header. Keep request bodies out of ingress logs.

In Apple Shortcuts, create **Send to Agent**, enable Show in Share Sheet, and
accept URLs and text. Extract the selected URL, allow a short optional note, and
use Get Contents of URL with POST and a JSON body:

    {"url":"<shortcut input URL>","note":"<optional note>"}

Supply the installed workspace's secret as an Authorization Bearer header.
Keep the configured Shortcut private. Never put the token in a publicly shared
Shortcut, URL, screenshot, or repo. Use a separate workspace and token for a
different recipient. Show “Saved” only after a 2xx response with a capture ID.
On failure say it wasn't saved and keep the original item so the user can retry.

For retriable delivery, generate a UUID once and include it as `request_id`; reuse that same ID on a retry of the same share. A separate intentional share gets a new ID.

For a blocked link, capture authorized selected text with the CLI (or supply it
in the JSON `evidence` field) without changing the original source URL. The
current pilot does not ingest binary media or extract text from screenshots.
