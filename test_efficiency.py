"""Exercise compact responses against synthetic local records only."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT/'plugins/token-mods'
sys.path.insert(0, str(PLUGIN))
import server
import store
import tools_api
import mods


class Compact(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for module in (store, tools_api):
            change = patch.object(module, 'DATA', self.root)
            change.start()
            self.addCleanup(change.stop)

    def request(self, name, **args):
        result = server.tool_result(dict(name=name, arguments=args))
        self.assertFalse(result['isError'], result)
        text = result['content'][0]['text']
        self.assertEqual(text, json.dumps(json.loads(text), ensure_ascii=False, separators=(',', ':')))
        return text, json.loads(text)

    def test_exact_round_trip_and_fallback(self):
        path = self.root/'sample.txt'
        data = 'abc日本語\r\n😀'.encode()*256
        path.write_bytes(data)
        args = dict(path=str(path), action='full')
        old, original = self.request('input_router', **args)
        new, result = self.request('input_router', compact=True, **args)
        self.assertLess(len(new), len(old)*0.6)
        self.assertEqual(base64.b64decode(original.pop('exact_bytes_base64')), data)
        self.assertEqual(original, result)
        self.assertEqual(result['text'].encode(), data)
        for offset, limit in [(4, 3), (0, 4)]:
            _, part = self.request('input_router', action='range', path=str(path),
                                   compact=True, offset=offset, limit=limit)
            self.assertEqual(base64.b64decode(part['exact_bytes_base64']), data[offset:offset+limit])
        path.write_bytes(b'\xff')
        self.assertEqual(self.request('input_router', compact=True, **args)[1]['exact_bytes_base64'], '/w==')

    def test_handoff_keeps_one_copy(self):
        with store.database() as db:
            db.execute('INSERT INTO turns VALUES(?,?,?,?)', ('s','t','Inspect /src/demo','Done'))
            for i in range(20):
                db.execute('INSERT INTO tool_history VALUES(?,?,?,?,?,?)',
                           ('s','t',i,'read','{}','unique-result-'+str(i)))
        old, whole = self.request('handoff_read', session='s')
        new, compact = self.request('handoff_read', session='s', compact=True)
        self.assertLess(len(new), 0.65*len(old))
        self.assertEqual(compact['evidence'], whole['evidence'])
        self.assertIn('/src/demo', compact['paths'])
        self.assertEqual(new.count('unique-result-19'), 1)
        self.assertFalse(compact['exported'])
        self.assertFalse((self.root/'handoffs').exists())

    def test_filtered_paging_and_all_projects(self):
        with store.database() as db:
            for i in range(101):
                db.execute('INSERT INTO sessions VALUES(?,?,?,?)',
                           (str(i), str(self.root/str(i%10)), 'demo', 1))
        args = dict(action='sessions')
        old, all_rows = self.request('mods_status', **args)
        self.assertEqual(len(all_rows), 101)
        new, page = self.request('mods_status', cwd=str(self.root/'1'), limit=4, **args)
        self.assertLess(len(new), len(old)//5)
        self.assertEqual((page['total'], page['matches']), (101, 10))
        seen = []
        while True:
            seen.extend(r['session'] for r in page['sessions'])
            if 'next_offset' not in page:
                break
            _, page = self.request('mods_status', cwd=str(self.root/'1'), limit=4,
                                   offset=page['next_offset'], **args)
        self.assertEqual(sorted(seen), sorted(str(i) for i in range(1,101,10)))
        self.assertEqual(self.request('mods_status', limit=10, **args)[1]['matches'], 101)
        for bad in [dict(limit=101), dict(offset=-1), dict(limit=True), dict(cwd='')]:
            with self.assertRaises(ValueError):
                tools_api.call('mods_status', dict(args, **bad))

    def test_topics_and_schema(self):
        tools = {t['name']:t['inputSchema']['properties'] for t in server.discovery('tools/list')['tools']}
        for tool in ('input_router','handoff_read'):
            self.assertIn('compact', tools[tool])
        self.assertTrue({'topic','offset','limit','cwd'} <= tools['mods_status'].keys())
        full = tools_api.help_text('full')
        for topic in ('controls','reads','workers','handoff','usage'):
            self.assertIn(tools_api.help_text(topic), full)
        with self.assertRaises(ValueError):
            tools_api.help_text('../unknown')
        self.assertLess(len(tools_api.help_text('overview')), 1500)
        self.assertLess(len((ROOT/'easy-start/skill/SKILL.md').read_text()), 1500)
        self.assertLess(len(self.request('mods_status')[0]), 1200)

    def test_hooks_do_not_echo_arguments(self):
        with store.database() as db:
            h = type('Hook', (), dict(db=db, session='test', enabled=store.NAMES,
                                       event='SessionStart', e={}))
            message = mods.session_start(h)['hookSpecificOutput']['additionalContext']
            self.assertIn(str(PLUGIN/'skills/SKILL.md'), message)
            self.assertLess(len(message)-len(str(PLUGIN)), 220)
            store.put(db,'model_standard','demo','test')
            with patch.object(mods,'decision',return_value={'tier':'standard'}), patch.object(mods,'confident',return_value=True):
                suggestion = mods.agent_advice(h,dict(fork_turns='none', message='private example '*500))
            self.assertNotIn('private example', str(suggestion))
            self.assertIn('demo', str(suggestion))


if __name__ == '__main__':
    unittest.main(verbosity=2)
