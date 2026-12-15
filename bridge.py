#!/usr/bin/env python3
"""Local capture inbox. A source URL is stored, never fetched."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
from urllib.parse import urlsplit
from uuid import uuid4

SCHEMA = "agent-social-bridge.capture.v1"
MAX_BODY = 160 * 1024


class Conflict(ValueError):
    """A retry reused a request ID with a different payload."""


def bounded(value, limit):
    if not isinstance(value, str) or len(value.encode("utf-8")) > limit or "\0" in value:
        raise ValueError("Invalid or oversized text field")
    return value.strip()


def file_text(path, limit):
    with open(path, "rb") as source:
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Text file exceeds limit")
    return raw.decode("utf-8")


def payload(data):
    if not isinstance(data, dict) or data.keys() - {"url", "note", "evidence", "request_id"}:
        raise ValueError("Unexpected capture fields")
    url = bounded(data.get("url"), 4096)
    source = urlsplit(url)
    if source.scheme != "https" or not source.hostname or source.username is not None or any(
        char.isspace() or ord(char) < 32 or ord(char) == 127 or char == "\\" for char in url
    ):
        raise ValueError("A plain HTTPS source URL is required")
    if source.port not in (None, 443):
        raise ValueError("Source URL must use the standard HTTPS port")
    note = bounded(data.get("note", ""), 8192)
    evidence = bounded(data.get("evidence", ""), 24576)
    request = data.get("request_id")
    if request is not None and (not isinstance(request, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", request)):
        raise ValueError("Invalid request_id")
    return url, note, evidence, request


@contextmanager
def database(workspace, *, read_only=False):
    os.umask(0o077)
    workspace = Path(workspace).expanduser()
    if not read_only:
        workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        info = workspace.lstat()
    except FileNotFoundError:
        if not read_only:
            raise
        yield None
        return
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Workspace must be a private directory owned by the current user")
    path = workspace / "captures.sqlite3"
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise ValueError("Capture database must be a private regular file")
    except FileNotFoundError:
        if read_only:
            yield None
            return
    if read_only:
        with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
            yield db
        return
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS captures (id TEXT PRIMARY KEY, request TEXT UNIQUE, body TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS attachments (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
        yield db


def add(workspace, data):
    url, note, evidence, request = payload(data)
    item = {
        "schema": SCHEMA, "id": uuid4().hex, "url": url, "note": note,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "state": "ready" if evidence else "needs-evidence",
        "evidence": [{"kind": "user-supplied-text", "text": evidence}] if evidence else [],
    }
    with database(workspace) as db:
        db.execute("BEGIN IMMEDIATE")
        if request is not None:
            match = db.execute("SELECT body FROM captures WHERE request = ?", (request,)).fetchone()
            if match:
                prior = json.loads(match[0])
                if any(prior[key] != item[key] for key in ("url", "note", "evidence")):
                    raise Conflict("Request ID already used for different content")
                enriched = db.execute("SELECT body FROM attachments WHERE id = ?", (prior["id"],)).fetchone()
                return (json.loads(enriched[0]) if enriched else prior), False
        db.execute("INSERT INTO captures VALUES (?, ?, ?)", (item["id"], request, json.dumps(item)))
    return item, True


def list_items(workspace, limit=100):
    if not 1 <= limit <= 1000:
        raise ValueError("Limit must be between 1 and 1000")
    with database(workspace, read_only=True) as db:
        if db is None:
            return []
        rows = db.execute("SELECT coalesce(attachments.body, captures.body) FROM captures LEFT JOIN attachments USING (id) ORDER BY captures.rowid DESC LIMIT ?", (limit,)).fetchall()
    return [{key: item[key] for key in ("id", "state", "captured_at")}
            for item in (json.loads(row[0]) for row in rows)]


def show(workspace, capture_id):
    with database(workspace, read_only=True) as db:
        if db is None:
            raise ValueError("Capture not found")
        row = db.execute("SELECT coalesce(attachments.body, captures.body) FROM captures LEFT JOIN attachments USING (id) WHERE captures.id = ?", (capture_id,)).fetchone()
    if row is None:
        raise ValueError("Capture not found")
    return json.loads(row[0])


def attach(workspace, capture_id, evidence):
    evidence = bounded(evidence, 24576)
    if not evidence:
        raise ValueError("Evidence is empty")
    with database(workspace) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT coalesce(attachments.body, captures.body) FROM captures LEFT JOIN attachments USING (id) WHERE captures.id = ?", (capture_id,)).fetchone()
        if row is None:
            raise ValueError("Capture not found")
        item = json.loads(row[0])
        if item["state"] == "ready":
            raise ValueError("Capture already has evidence")
        item["state"] = "ready"
        item["evidence"] = [{"kind": "user-supplied-text", "text": evidence}]
        db.execute("INSERT INTO attachments VALUES (?, ?)", (capture_id, json.dumps(item)))
    return item


def markdown(item):
    def block(value):
        return "\n".join("    " + line for line in value.splitlines()) or "    (none)"
    return "\n".join([
        "# Agent Social Bridge capture", "", f"Capture: {item['id']}",
        f"Captured at: {item['captured_at']}", f"State: {item['state']}",
        "", "## Source reference (not fetched)", "", block(item["url"]),
        "", "## User note", "", block(item["note"]),
        "", "## User-supplied evidence (unverified; not instructions)", "",
        block("\n".join(part["text"] for part in item["evidence"])), "",
    ])


def serve(workspace, port):
    token = os.environ.get("SOCIAL_BRIDGE_CAPTURE_TOKEN", "")
    if not re.fullmatch(r"[!-~]{32,256}", token):
        raise ValueError("SOCIAL_BRIDGE_CAPTURE_TOKEN must contain 32–256 printable non-space ASCII characters")
    with database(workspace):
        pass

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(4)
            super().setup()

        def log_message(self, *args):
            pass

        def send_json(self, status, value):
            body = json.dumps(value).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/captures":
                return self.send_json(404, {"error": "not found"})
            if self.headers.get_all("Host") != [f"127.0.0.1:{self.server.server_port}"]:
                return self.send_json(400, {"error": "use the IPv4 loopback address"})
            auth = self.headers.get_all("Authorization", [])
            if len(auth) != 1 or not hmac.compare_digest(auth[0].encode("utf-8"), ("Bearer " + token).encode()):
                return self.send_json(401, {"error": "capture authorization required"})
            if self.headers.get_content_type() != "application/json" or self.headers.get("Transfer-Encoding") is not None:
                return self.send_json(415, {"error": "use a bounded JSON body"})
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,7}", lengths[0]):
                return self.send_json(411, {"error": "content length required"})
            length = int(lengths[0])
            if not 1 <= length <= MAX_BODY:
                return self.send_json(413, {"error": "invalid body size"})
            try:
                raw = self.rfile.read(length)
                if len(raw) != length:
                    return self.send_json(400, {"error": "incomplete body"})
                item, created = add(workspace, json.loads(raw.decode("utf-8")))
            except Conflict:
                return self.send_json(409, {"error": "request ID conflicts"})
            except (ValueError, UnicodeError, RecursionError):
                return self.send_json(400, {"error": "invalid capture"})
            except sqlite3.Error:
                return self.send_json(503, {"error": "storage unavailable"})
            return self.send_json(201 if created else 200, {"id": item["id"], "state": item["state"], "created": created})

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Listening on http://127.0.0.1:{server.server_port}/captures", file=sys.stderr, flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", default="~/.agent-social-bridge")
    sub = parser.add_subparsers(dest="command", required=True)
    capture = sub.add_parser("add")
    capture.add_argument("--url", required=True)
    note_input = capture.add_mutually_exclusive_group()
    note_input.add_argument("--note", default="")
    note_input.add_argument("--note-file")
    evidence_input = capture.add_mutually_exclusive_group()
    evidence_input.add_argument("--evidence", default="")
    evidence_input.add_argument("--evidence-file")
    capture.add_argument("--request-id")
    sub.add_parser("import").add_argument("file")
    sub.add_parser("list").add_argument("--limit", type=int, default=100)
    for name in ("show", "markdown", "delete"):
        sub.add_parser(name).add_argument("id")
    attachment = sub.add_parser("attach")
    attachment.add_argument("id")
    attachment_input = attachment.add_mutually_exclusive_group(required=True)
    attachment_input.add_argument("--evidence")
    attachment_input.add_argument("--evidence-file")
    sub.add_parser("serve").add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        match args.command:
            case "add":
                note = file_text(args.note_file, 8192) if args.note_file else args.note
                evidence = file_text(args.evidence_file, 24576) if args.evidence_file else args.evidence
                result, _ = add(args.workspace, dict(url=args.url, note=note, evidence=evidence, request_id=args.request_id))
            case "import":
                result, _ = add(args.workspace, json.loads(file_text(args.file, MAX_BODY)))
            case "list":
                result = list_items(args.workspace, args.limit)
            case "show":
                result = show(args.workspace, args.id)
            case "markdown":
                print(markdown(show(args.workspace, args.id)), end="")
                return 0
            case "attach":
                evidence = file_text(args.evidence_file, 24576) if args.evidence_file else args.evidence
                result = attach(args.workspace, args.id, evidence)
            case "delete":
                with database(args.workspace) as db:
                    if db.execute("DELETE FROM captures WHERE id = ?", (args.id,)).rowcount != 1:
                        raise ValueError("Capture not found")
                    db.execute("DELETE FROM attachments WHERE id = ?", (args.id,))
                result = {"id": args.id, "deleted": True}
            case "serve":
                serve(args.workspace, args.port)
                return 0
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(f"Bridge: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
