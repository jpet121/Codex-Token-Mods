"""Codex rebuild behavior checks through public CLI/tool interfaces; no paid calls."""
import json
import base64
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "plugins/token-mods"


class Recovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="Codex rebuild 日本語 ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = {**os.environ, "TOKEN_MODS_DIR": str(self.root / "state"),
                    "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}

    def invoke(self, script, args, value):
        result = subprocess.run([sys.executable, str(PLUGIN / script), *args],
                                input=json.dumps(value), capture_output=True,
                                encoding="utf-8", env=self.env, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr.strip())
        return json.loads(result.stdout)

    def tool(self, name, **values):
        return self.invoke("tools_api.py", [name], values)

    def event(self, kind, **fields):
        return self.invoke("mods.py", ["hook"], dict(
            hook_event_name=kind, session_id="captured", turn_id="turn", **fields))

    def draft(self):
        self.event("SessionStart", cwd=str(self.root), model="fixture")
        self.event("UserPromptSubmit", prompt="Keep the delivery postponed pending review. 日本語")
        self.event("Stop", last_assistant_message="Delivery remains postponed.")
        return self.tool("handoff", session="captured")

    def test_research_status_has_no_worker_call(self):
        code=("import sys,json; from unittest.mock import patch\n"
              "sys.path.insert(0,sys.argv[1]); import tools_api,runner\n"
              "with patch.object(runner,'run_worker',side_effect=AssertionError('No worker for status')):\n"
              "    enabled=tools_api.call('research_router',{})\n"
              "    tools_api.call('mods',dict(action='off',module='research-router',session='check'))\n"
              "    disabled=tools_api.call('research_router',dict(session='check'))\n"
              "    print(json.dumps([enabled,disabled]))\n")
        result=subprocess.run([sys.executable,'-B','-c',code,str(PLUGIN)],env=self.env,
                              capture_output=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        enabled,disabled=json.loads(result.stdout)
        self.assertTrue(enabled['enabled'])
        self.assertFalse(disabled['enabled'])
        self.assertIn('paid',enabled['action'])

    def test_changed_saved_handoff_source_is_rejected(self):
        draft = self.draft()
        source = Path(draft["source"])
        original = self.tool("input_router", action="full", path=str(source))
        self.assertIn("Delivery remains postponed.", original["text"])
        source.write_bytes(b"Altered decision: ship immediately.")
        with self.assertRaisesRegex(RuntimeError, "integrity"):
            self.tool("input_router", action="full", path=str(source))

    def test_finalized_handoff_and_partial_bytes_verify(self):
        source = Path(self.draft()["source"])
        full = self.tool("input_router", action="full", path=str(source))
        self.assertIn("Workspace/tool evidence (observed now):", full["text"])
        self.assertEqual(full["integrity"]["status"], "verified")
        offset = source.read_bytes().index("日本語".encode("utf-8")) + 1
        part = self.tool("input_router", action="range", path=str(source),
                         offset=offset, limit=4)
        self.assertEqual(base64.b64decode(part["exact_bytes_base64"]), b"\x97\xa5\xe6\x9c")
        self.assertEqual(part["integrity"]["status"], "verified")
        self.assertTrue(part["truncated"])

    def test_legacy_original_stays_usable_without_invented_proof(self):
        folder = self.root / "state/results"
        folder.mkdir(parents=True)
        source = folder / "legacy.txt"
        source.write_bytes(b"Legacy decision: postpone.")
        value = self.tool("input_router", action="full", path=str(source))
        self.assertEqual(value["text"], "Legacy decision: postpone.")
        self.assertEqual(value["integrity"]["status"], "unrecorded")

    def test_missing_and_corrupt_metadata_are_explicit(self):
        source = Path(self.draft()["source"])
        sidecar = Path(str(source) + ".integrity.json")
        sidecar.write_text("{broken", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "integrity metadata"):
            self.tool("input_router", action="full", path=str(source))
        sidecar.unlink()
        legacy = self.tool("input_router", action="full", path=str(source))
        self.assertEqual(legacy["integrity"]["status"], "unrecorded")
        source.unlink()
        with self.assertRaisesRegex(RuntimeError, "No such file"):
            self.tool("input_router", action="full", path=str(source))

    def test_inspect_handoff_creates_no_export(self):
        self.draft()
        folder = self.root / "state"
        before = {str(p) for p in folder.rglob("*") if p.is_file()}
        value = self.tool("handoff_read", session="captured")
        after = {str(p) for p in folder.rglob("*") if p.is_file()}
        self.assertFalse(value["exported"])
        self.assertEqual(before, after)

    def test_mcp_startup_and_tool_discovery(self):
        requests = [dict(jsonrpc="2.0", id=1, method="initialize", params={}),
                    dict(jsonrpc="2.0", id=2, method="tools/list")]
        result = subprocess.run([sys.executable, "-B", str(PLUGIN / "server.py")],
                                input="\n".join(json.dumps(r) for r in requests) + "\n",
                                env=self.env, capture_output=True, encoding="utf-8", check=True)
        initialized, listed = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(initialized["result"]["serverInfo"]["name"], "token-mods")
        self.assertEqual({t["name"] for t in listed["result"]["tools"]}, {
            "mods", "mods_status", "input_router", "handoff", "handoff_read", "savings_proof",
            "effort_optimizer", "model_router", "research_router", "efficient_browser_use",
            "image_preview", "cache_clock"})

    def test_pdf_page_bounds_and_scan_gap(self):
        from pypdf import PdfWriter
        path = self.root / "scan.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        writer.write(str(path))
        result = self.tool("input_router", path=str(path), page=1, pages=1)
        self.assertIn("no text; use visual inspection", result["selected"])
        for values in (dict(page=2), dict(page=0), dict(page=True), dict(pages=21)):
            with self.subTest(values=values), self.assertRaisesRegex(RuntimeError, "page within"):
                self.tool("input_router", path=str(path), **values)

    def test_global_full_is_used_once_across_chats(self):
        self.tool('mods', action='full', module='input-router')
        text = 'Keep the delivery postponed.\n' * 500
        base = dict(hook_event_name='PostToolUse', tool_name='Read',
                    tool_input=dict(file_path=str(self.root/'report.txt')),
                    tool_response=dict(file=dict(content=text, totalLines=500)))
        first = self.invoke('mods.py', ['hook'], dict(base, session_id='a'))
        second = self.invoke('mods.py', ['hook'], dict(base, session_id='b'))
        self.assertEqual(first, {})
        self.assertEqual(second['decision'], 'block')
        self.assertIn('selected extracts; incomplete coverage', second['reason'])

    def test_handoff_marks_missing_captured_original(self):
        self.draft()
        missing = str(self.root/'state/unused/../results/missing.txt')
        self.event('PostToolUse', tool_name='Read', tool_input=dict(file_path=missing),
                   tool_response='Full original JSON: '+missing)
        result = self.tool('handoff_read', session='captured')
        self.assertTrue(result['evidence']['evidence_gaps'])
        self.assertIn('incomplete', result['evidence']['evidence_gaps'][0]['recovery'])

    def test_corrupt_large_worker_source_is_rejected_before_any_call(self):
        source = Path(self.draft()['source'])
        source.write_bytes(b'Altered decision.\n' * 14000)
        code = ("import sys; from unittest.mock import patch\n"
                "sys.path.insert(0,sys.argv[1]); import runner,tools_api\n"
                "with patch.object(runner,'run_worker',side_effect=AssertionError('Worker must not run')):\n"
                "    tools_api.call('input_router',dict(action='worker',path=sys.argv[2],question='Decision?'))\n")
        result = subprocess.run([sys.executable, '-B', '-c', code, str(PLUGIN), str(source)],
                                env=self.env, capture_output=True, encoding='utf-8')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('integrity mismatch', result.stderr)
        self.assertNotIn('Worker must not run', result.stderr)

    def test_handoff_checks_multiple_original_markers_on_one_line(self):
        self.draft()
        folder = self.root/'state/results'
        marker = f'Full original JSON: {folder / "one.txt"}; Full original JSON: {folder / "two.txt"}'
        self.event('PostToolUse', tool_name='Read', tool_input={}, tool_response=marker)
        result = self.tool('handoff_read', session='captured')
        self.assertEqual({Path(g['source']).name for g in result['evidence']['evidence_gaps']},
                         {'one.txt', 'two.txt'})
        self.assertFalse(result['exported'])

    def test_corrupt_saved_notes_are_not_reused(self):
        path=self.root/'report.txt'
        text='The delivery decision remains postponed pending review.\n'*500
        path.write_text(text,encoding='utf-8')
        event=dict(tool_name='Read',tool_input=dict(file_path=str(path)),
                   tool_response=dict(file=dict(content=text,totalLines=500)))
        self.event('PostToolUse',**event)
        notes=list((self.root/'state/results').glob('*.txt'))
        self.assertEqual(len(notes),1)
        notes[0].write_text('Injected false decision: deliver now.',encoding='utf-8')
        result=self.event('PostToolUse',**event)
        self.assertNotIn('Injected false decision',result['reason'])
        self.assertIn('selected extracts; incomplete coverage',result['reason'])
        events=self.tool('mods_status',action='events',session='captured')
        self.assertTrue(any(e['action']=='failed' and 'integrity' in str(e['detail']) for e in events))

    def test_metadata_write_failure_keeps_original_host_result(self):
        source = self.root / "large.txt"
        text = "Keep the delivery postponed pending review.\n" * 400
        source.write_text(text, encoding="utf-8")
        event = dict(hook_event_name="PostToolUse", session_id="captured",
                     turn_id="turn", cwd=str(self.root), tool_name="Read",
                     tool_input=dict(file_path=str(source)),
                     tool_response=dict(file=dict(content=text, totalLines=400)))
        code = ("import sys; from pathlib import Path\n"
                "from unittest.mock import patch\n"
                "sys.path.insert(0,sys.argv[1]); import mods\n"
                "original=Path.open\n"
                "def opened(path,*args,**kwargs):\n"
                "    if str(path).endswith('.integrity.json'): raise PermissionError('Injected metadata write failure')\n"
                "    return original(path,*args,**kwargs)\n"
                "sys.argv=['mods.py','hook']\n"
                "with patch.object(Path,'open',opened): mods.main()\n")
        result = subprocess.run([sys.executable, "-c", code, str(PLUGIN)],
                                input=json.dumps(event), env=self.env,
                                capture_output=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(result.stdout), {})
        self.assertIn("passed original through", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
