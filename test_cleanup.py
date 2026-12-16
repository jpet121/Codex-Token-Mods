"""Preserve malformed-event accounting beside valid worker output; make no model calls."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).parent / 'plugins/token-mods'))
from codex_flow import read_events


class EventAccounting(unittest.TestCase):
    def test_malformed_neighbors_keep_usage_and_fail_acceptance(self):
        usage = dict(input_tokens=10, cached_input_tokens=2, output_tokens=1)
        cases = [
            dict(type='item.completed', item=None),
            dict(type='item.completed', item=[]),
            dict(type='item.completed', item=dict(type='agent_message')),
            dict(type='turn.completed', usage=['invalid']),
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'events.jsonl'
            for malformed in cases:
                events = [dict(type='turn.started'), malformed,
                          dict(type='item.completed', item=dict(type='agent_message', text='Retain this reply.')),
                          dict(type='turn.completed', usage=usage)]
                path.write_text('\n'.join(map(json.dumps, events)), encoding='utf-8')
                result, reply = read_events(path)
                self.assertEqual(result['malformed'], 1)
                self.assertEqual(result['usage'], usage)
                self.assertEqual(reply, 'Retain this reply.')
                self.assertFalse(result['clean'])
                self.assertFalse(result['usage_complete'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
