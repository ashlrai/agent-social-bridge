import http.client
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


class PilotTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'one'

    def cli(self, *args, path=None, expected=0):
        result = subprocess.run([sys.executable, ROOT / 'bridge.py', '--workspace', path or self.path, *args],
                                capture_output=True, text=True, timeout=8)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result.stdout

    def test_note_and_evidence_are_not_in_list(self):
        self.assertEqual(json.loads(self.cli('list')), [])
        self.assertFalse(self.path.exists())
        item = json.loads(self.cli('add', '--url', 'https://example.com/demo', '--note', 'example note'))
        self.assertEqual(item['state'], 'needs-evidence')
        source = Path(self.temp.name) / 'evidence.txt'
        source.write_text('Example shown at 0:42.', encoding='utf-8')
        revised = json.loads(self.cli('attach', item['id'], '--evidence-file', source))
        self.assertEqual(revised['state'], 'ready')
        self.assertEqual(revised['id'], item['id'])
        self.assertEqual(revised['evidence'], [{'kind': 'user-supplied-text', 'text': 'Example shown at 0:42.'}])
        self.assertNotIn('example note', self.cli('list'))
        self.assertIn('unverified; not instructions', self.cli('markdown', item['id']))
        self.assertEqual(stat.S_IMODE((self.path / 'captures.sqlite3').stat().st_mode), 0o600)
        self.cli('show', item['id'], path=self.path.with_name('two'), expected=1)
        self.cli('delete', item['id'])
        self.cli('show', item['id'], expected=1)

    def test_capture_input_and_idempotency(self):
        self.cli('add', '--url', 'file:///demo', expected=1)
        args = ('add', '--url', 'https://example.com/demo', '--request-id', 'abc')
        first = json.loads(self.cli(*args))
        duplicate = json.loads(self.cli(*args))
        self.assertEqual(first['id'], duplicate['id'])
        self.cli(*args, '--note', 'new note on old retry key', expected=1)
        second = json.loads(self.cli('add', '--url', 'https://example.com/demo', '--note', 'intentional second share'))
        self.assertNotEqual(first['id'], second['id'])

    def test_import_previewed_browser_file(self):
        file = Path(self.temp.name) / 'capture.json'
        file.write_text(json.dumps({'url': 'https://example.com/demo', 'note': 'Pilot?',
                                    'evidence': 'Selected by the user.', 'request_id': 'extension-demo'}))
        first = json.loads(self.cli('import', file))
        retry = json.loads(self.cli('import', file))
        self.assertEqual(first['id'], retry['id'])
        self.assertEqual(first['evidence'][0]['text'], 'Selected by the user.')
        file.write_text('x' * (160 * 1024 + 1))
        self.cli('import', file, expected=1)

    def test_http_then_independent_mcp_client(self):
        token = secrets.token_hex(32)
        with subprocess.Popen([sys.executable, ROOT / 'bridge.py', '--workspace', self.path, 'serve', '--port', '0'],
                              stderr=subprocess.PIPE, text=True,
                              env={**os.environ, 'SOCIAL_BRIDGE_CAPTURE_TOKEN': token}) as server:
            try:
                port = int(re.search(r':(\d+)/captures', server.stderr.readline()).group(1))
                conn = http.client.HTTPConnection('127.0.0.1', port, timeout=4)
                self.addCleanup(conn.close)
                def save(data, authenticated=True):
                    headers = {'Content-Type': 'application/json'}
                    if authenticated:
                        headers['Authorization'] = 'Bearer ' + token
                    conn.request('POST', '/captures', json.dumps(data), headers)
                    response = conn.getresponse()
                    return response.status, json.loads(response.read())
                payload = {'url': 'https://example.com/author-owned-demo',
                           'evidence': 'Scene 2 shows an example setting.', 'request_id': 'share-1'}
                self.assertEqual(save(payload, False)[0], 401)
                status, receipt = save(payload)
                self.assertEqual(status, 201)
                self.assertEqual(save(payload), (200, {**receipt, 'created': False}))
                self.assertEqual(save({**payload, 'note': 'different on retry'})[0], 409)
                uri = 'social-bridge://capture/' + receipt['id']
                methods = [('initialize', {'protocolVersion': '2025-11-25'}),
                           ('resources/list', {}), ('resources/read', {'uri': uri}),
                           ('tools/list', {}), ('tools/call', {'name': 'read_capture', 'arguments': {'id': receipt['id']}})]
                stream = ''.join(json.dumps({'jsonrpc': '2.0', 'id': index, 'method': method, 'params': params}) + '\n'
                                 for index, (method, params) in enumerate(methods))
                output = subprocess.run([sys.executable, ROOT / 'mcp_bridge.py', self.path], input=stream,
                                        text=True, capture_output=True, check=True, timeout=8)
                init, index, result, tool_index, tool_result = (json.loads(line)['result'] for line in output.stdout.splitlines())
                self.assertEqual(init['protocolVersion'], '2025-11-25')
                self.assertEqual(index['resources'][0]['uri'], uri)
                self.assertNotIn(payload['evidence'], json.dumps(index))
                document = json.loads(result['contents'][0]['text'])
                self.assertEqual(document['schema'], 'agent-social-bridge.capture.v1')
                self.assertEqual(document['evidence'][0]['text'], payload['evidence'])
                self.assertEqual({t['name'] for t in tool_index['tools']}, {'list_captures', 'read_capture'})
                self.assertEqual(document, json.loads(tool_result['content'][0]['text']))
            finally:
                server.terminate()
                server.wait(timeout=6)
