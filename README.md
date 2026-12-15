# Agent Social Bridge

**Share what you saw with an agent, not just a link.**

Save a link and a note to a private workspace. Attach text you explicitly
captured or copied. Any compatible agent can read the same bundle using a
local CLI or read-only MCP. A URL without source evidence stays marked
`needs-evidence`; saved does not mean watched.

## Try it locally

Requires Python 3.12+ on macOS or Linux. No dependencies or provider accounts.

```sh
python3 bridge.py --workspace ~/.agent-social-bridge/pilot add \
  --url https://example.com/demo --note 'What should we test in CI?' \
  --evidence 'Example evidence supplied by the person sharing the link.'
python3 bridge.py --workspace ~/.agent-social-bridge/pilot list
python3 bridge.py --workspace ~/.agent-social-bridge/pilot markdown CAPTURE_ID
```

`show CAPTURE_ID` is the portable versioned JSON export; `markdown CAPTURE_ID`
is for tools without MCP. To enrich an existing link use `attach CAPTURE_ID
--evidence-file /absolute/path/to/captured.txt`. Give an agent the ID and the question first, not the
full bundle by default. Explicitly authorize the client before giving it
workspace access, and consider where that client processes content.

## Connect a reader

Set the local MCP transport to stdio, command `python3` (or its absolute
path), and args `["/absolute/path/mcp_bridge.py", "--workspace",
"/absolute/path/private-workspace"]`. Start one instance per authorized
workspace. It exposes `social-bridge://capture/<id>` resources plus
`list_captures` and `read_capture` for clients that surface tools instead
of resources. There are no MCP write tools and no bearer token in the reader.

### Use with Phantom

Keep the intake workspace outside the fleet's shared state. For a trusted
local Claude lane, register the read-only connector using Phantom's existing
connector configuration CLI:

```sh
phm connectors add social-bridge --kind mcp-stdio --command python3 \
  --arg /absolute/path/mcp_bridge.py --arg /absolute/path/private-workspace --scope bridge-read \
  --tool claude --lane work --json
phm connectors config --client claude --lane work --json
```

Pick an existing lane you actually trust; `work` is an example. Rendered
configuration is not proof the client connected, and the declared scope is
not a permission grant. This is an opt-in local integration, not a Phantom
release or remote fleet route. Pass the opaque capture ID in the request and
ask the agent to cite the evidence. Do not transmit the store, capture token,
or full private receipt to the fleet bus.

## Capture selected text in Chrome

Load the `browser/` directory as an unpacked extension on a test profile.
Select text in a tab, click the extension, review what it captured, and save
the capture file. Import it with `python3 bridge.py --workspace /path/to/inbox
import /path/to/agent-social-capture.json`. The export is an ordinary local
file; delete it when you no longer need it. The extension requests no
persistent host access, collects no cookies, and sends no network requests.
It does not download video or automatically scrape comments.

## Phone and rollout

- [iOS Shortcut setup](docs/PHONE.md) for a private, authenticated pilot.
- [Thirty-share benchmark](docs/PILOT.md) and [blank scorecard](examples/pilot.csv).
- [Data contract and boundaries](docs/FORMAT.md).

Current release candidate: URL, user note and user-supplied text evidence.
No automated site retrieval, private-account access, video decoding, speech
transcription, OCR, native iOS share extension, or automated discovery. We
will choose the next capture adapter based on where the pilot fails rather
than promising universal platform coverage.

Run the tests with `python3 -m unittest discover -s tests -v`.
