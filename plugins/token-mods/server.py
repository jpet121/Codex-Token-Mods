"""Serve local MCP tools over newline-delimited JSON-RPC without additional server dependencies."""

import json
import sys
from pathlib import Path
from tools_api import call

DESCRIPTIONS = {
    "handoff_read": "Inspect turns and evidence. Prefer compact=true. No export or worker.",
    "image_preview": "Private preview with coordinate mapping. Preserve originals.",
    "mods_status": "Settings, events, inventory, topic help or sessions by cwd and page.",
    "mods": "Manage nine helpers globally or per chat.",
    "savings_proof": "Usage, estimates and worker overlap. Billing and causal savings unknown.",
    "handoff": "Save draft. Explicit semantic mode uses a paid worker with fallback.",
    "effort_optimizer": "Advise only. Respect manual effort.",
    "model_router": "Plan or request paid read-only work. Preserve manual choices and main model.",
    "input_router": "Text/JSON/PDF. Prefer compact=true. Omit for exact bytes. Workers cost usage.",
    "research_router": "Paid bounded research with sources, dates, citations and gaps.",
    "efficient_browser_use": "Export separate preview and coordinate map. Image savings unknown.",
    "cache_clock": "Request age and cache reads. Expiry unknown. No warming.",
}
PROPS = {
    name: {"type": kind}
    for kind, names in {
        "string": "action session module name question model effort path target cwd day since before after plugin topic",
        "integer": "offset limit page pages timeout minimum",
        "number": "scale",
        "boolean": "full compact",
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
    "handoff_read": ("session", "compact"),
    "image_preview": ("path", "session", "scale", "minimum", "full"),
    "mods_status": ("action", "session", "topic", "cwd", "offset", "limit"),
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
        "compact",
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
        text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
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
