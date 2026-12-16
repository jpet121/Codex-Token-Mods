"""Serve local MCP tools over newline-delimited JSON-RPC without additional server dependencies."""

import json
import sys
from pathlib import Path
from tools_api import call

DESCRIPTIONS = {
    "handoff_read": "Inspect captured turns, tools, Git state and evidence gaps; no export or model call.",
    "image_preview": "Return a private-cache preview with original-coordinate mapping; preserve original media.",
    "mods_status": "Inspect settings, sessions, events, plugins or help; use mods to change settings.",
    "mods": "Control all nine helpers globally or per chat; retain choices across projects.",
    "savings_proof": "Report observed counts, missing values, text estimates and overlapping worker overhead; causal/billed savings stay unknown.",
    "handoff": "Save a continuation draft with source evidence; explicit semantic mode uses a paid worker and preserves fallback.",
    "effort_optimizer": "Advise main-chat effort without changing it; explicit worker settings win.",
    "model_router": "Plan or explicitly run a paid read-only worker; preserve manual model/effort and leave the main model unchanged.",
    "input_router": "Extract text/JSON/PDF or recover exact byte ranges; preserve originals. Explicit semantic workers consume account usage.",
    "research_router": "Run paid bounded quick/deep research with fetched sources, date windows, citations, gaps and saved reports.",
    "efficient_browser_use": "Create a distinct local preview and coordinate map; preserve the original and leave image-token savings unknown.",
    "cache_clock": "Report observed request age/cache reads; leave provider expiry unknown and warming disabled.",
}
PROPS = {
    name: {"type": kind}
    for kind, names in {
        "string": "action session module name question model effort path target cwd day since before after plugin",
        "integer": "offset limit page pages timeout minimum",
        "number": "scale",
        "boolean": "full",
    }.items()
    for name in names.split()
}
PROPS.update(
    value={},
    part={"type": "string", "enum": ["file", "connector"]},
    mode={"type": "string", "enum": ["auto", "quick", "deep"]},
    parts={"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 4},
)
FIELDS = {
    "handoff_read": ("session",),
    "image_preview": ("path", "session", "scale", "minimum", "full"),
    "mods_status": ("action", "session"),
    "mods": ("action", "session", "module", "name", "value", "part", "plugin"),
    "savings_proof": ("action", "session", "day", "before", "after"),
    "handoff": ("action", "session", "model", "effort", "timeout"),
    "effort_optimizer": ("action", "question", "session", "model", "effort"),
    "model_router": (
        "action",
        "question",
        "session",
        "model",
        "effort",
        "cwd",
        "timeout",
    ),
    "input_router": (
        "action",
        "path",
        "question",
        "session",
        "offset",
        "limit",
        "page",
        "pages",
        "model",
        "effort",
        "timeout",
    ),
    "research_router": (
        "action",
        "question",
        "session",
        "model",
        "effort",
        "cwd",
        "timeout",
        "mode",
        "parts",
        "since",
    ),
    "efficient_browser_use": (
        "action",
        "path",
        "target",
        "session",
        "scale",
        "minimum",
        "full",
        "question",
        "model",
        "effort",
        "timeout",
    ),
    "cache_clock": ("session",),
}
ACTIONS = {
    "mods_status": ["list", "sessions", "events", "inventory", "help"],
    "mods": [
        "list",
        "on",
        "off",
        "hide",
        "show",
        "full",
        "set",
        "reset",
        "sessions",
        "events",
        "inventory",
        "plugin",
    ],
    "input_router": ["brief", "range", "full", "worker"],
    "research_router": ["run", "deep"],
    "model_router": ["plan", "run", "judge"],
    "effort_optimizer": ["plan", "judge"],
    "handoff": ["draft", "semantic"],
    "efficient_browser_use": ["preview", "describe"],
    "savings_proof": ["report", "compare"],
}


READ_ONLY = (
    'handoff_read', 'image_preview', 'mods_status', 'input_router',
    'model_router', 'research_router', 'savings_proof',
    'effort_optimizer', 'cache_clock',
)


def discovery(method):
    if method == 'initialize':
        manifest = Path(__file__).parent / '.codex-plugin/plugin.json'
        version = json.loads(manifest.read_text(encoding='utf-8'))['version']
        return {
            'protocolVersion': '2024-11-05',
            'capabilities': {'tools': {}},
            'serverInfo': {'name': 'token-mods', 'version': version},
        }
    if method == 'ping':
        return {}
    if method != 'tools/list':
        raise ValueError('Method not found: ' + method)
    tools = []
    for name, description in DESCRIPTIONS.items():
        fields = {key: dict(PROPS[key]) for key in FIELDS[name]}
        if name in ACTIONS:
            fields['action']['enum'] = ACTIONS[name]
        schema = {
            'type': 'object',
            'properties': fields,
            'additionalProperties': False,
        }
        annotations = {
            'readOnlyHint': name in READ_ONLY,
            'destructiveHint': False,
            'openWorldHint': name == 'research_router',
        }
        tools.append({
            'name': name,
            'description': description,
            'inputSchema': schema,
            'annotations': annotations,
        })
    return {'tools': tools}


def tool_result(params):
    try:
        name = params['name']
        arguments = params.get('arguments') or {}
        result = call(name, arguments)
        text = json.dumps(result, ensure_ascii=False, indent=2)
        content = [{'type': 'text', 'text': text}]
        if name == 'image_preview':
            import base64
            path = Path(result['path'])
            raw = path.read_bytes()
            encoded = base64.b64encode(raw).decode()
            content.append({
                'type': 'image',
                'mimeType': 'image/png',
                'data': encoded,
            })
        return {
            'content': content,
            'isError': False,
        }
    except Exception as error:
        return {
            'content': [{'type': 'text', 'text': str(error)}],
            'isError': True,
        }


def main():
    for line in sys.stdin:
        identity = None
        try:
            request = json.loads(line)
            identity = request.get('id') if isinstance(request, dict) else None
            if 'id' not in request:
                continue
            method = request['method']
            params = request.get('params') or {}
            if method == 'tools/call':
                result = tool_result(params)
            else:
                result = discovery(method)
            response = {
                'jsonrpc': '2.0',
                'id': request['id'],
                'result': result,
            }
        except Exception as error:
            response = {
                'jsonrpc': '2.0',
                'id': identity,
                'error': {
                    'code': -32603,
                    'message': str(error),
                },
            }
        encoded = json.dumps(response, ensure_ascii=True)
        print(encoded, flush=True)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    main()
