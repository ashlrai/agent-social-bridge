# Thirty-share pilot

Record the next 30 things you would actually share. Keep real URLs, notes and
bundles in your private workspace. Copy the CSV template outside the checkout.
Use only anonymous case IDs and exclude private anecdotes in any published
metrics.

1. Start a fresh chat with one agent and paste the URL and your normal request.
   Time to its first useful answer, or mark unresolved at 120 seconds.
2. Share the same item with the same intent through the bridge. Use a fresh
   session, the same model and the same time limit. Alternate which arm goes
   first, so the process doesn't systematically favor the second pass.
3. A useful answer solves the request or identifies the precise missing evidence.
   Report successful source interpretation separately: the agent correctly
   cites something actually captured, not merely a title or URL. Track whether
   you had to restate what was in the source. Track metadata-only and blocked
   items separately so they do not inflate usable-media coverage.
4. Compare p50/p90 time to usefulness, successful interpretation, user
   restatements, and citations supported by reviewed evidence. Keep timed-out
   counts alongside percentiles. Compare capture time and agent response time
   separately where possible.

Suggested decision bar (not results): no cross-workspace disclosures, no
unsupported citation presented as evidence, and median time at least 25% below
baseline on successfully interpreted items without lowering interpretation rate.
If most failures lack payload, improve capture before adding another model. If
capture is fast and reliable but Shortcuts setup is the obstacle, build the
native share extension. Add an Android share target after testing on-device.
