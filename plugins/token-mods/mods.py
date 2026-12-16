"""Handle Codex hooks and terminal controls; pass through original results on failure and preserve approvals."""

import argparse
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from store import NAMES, database, active, get, put, log, full_permission
from routing import decision, confident


def context(event, text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def session_start(h):
    h.db.execute(
        "INSERT OR REPLACE INTO sessions VALUES(?,?,?,?)",
        (h.session, h.e.get("cwd"), h.e.get("model"), time.time()),
    )
    if "mods" in h.enabled:
        root = Path(__file__).resolve().parent
        return context(
            h.event,
            f"Token Mods: read controls/instructions through mods_status action help, or {root / 'skills/SKILL.md'}. "
            f"Use {sys.executable} {root / 'mods.py'} list for settings. "
            "Manual model, effort, exact reads and full-result requests take priority. "
            "Large supported read results may be replaced by labeled extracts with a saved original. "
            "Retrieve originals for exact quotes, edits or missing evidence. No background warm requests run.",
        )


def prompt_advice(h, prompt):
    if "handoff" in h.enabled:
        h.db.execute(
            "INSERT INTO turns VALUES(?,?,?,NULL) ON CONFLICT(session,turn) DO UPDATE SET prompt=excluded.prompt",
            (h.session, h.turn, prompt),
        )
        if get(h.db, "handoff_due", h.session) and not get(
            h.db, "handoff:hidden", h.session
        ):
            put(h.db, "handoff_due", False, h.session)
            return context(
                h.event,
                "Token Mods: observed request input crossed the handoff threshold. This is a context-size proxy. "
                "A draft can be prepared on request; the current chat remains active.",
            )
    if "effort-optimizer" not in h.enabled or get(h.db, "effort", h.session) != "suggest":
        return {}
    pick = decision(prompt)
    log(h.db, h.session, "effort-optimizer", "advice", **pick)
    if pick["tier"] != "standard" and not get(h.db, "effort-optimizer:hidden", h.session):
        return context(
            h.event,
            f"Token Mods effort advice: {pick['effort']}; current setting is unchanged. "
            "Only change main-thread effort using the user-owned picker or a client that owns turn/start.",
        )
    return {}


def prompt_submit(h):
    prompt = h.e.get("prompt", "")
    if prompt != get(h.db, "query", h.scope):
        h.db.execute("UPDATE coverage SET notes=NULL WHERE scope=?", (h.scope,))
    put(h.db, "query", prompt, h.scope)
    phrases = {
        "input-router": (
            "full result",
            "full output",
            "full text",
            "verbatim",
            "exact text",
            "unabridged",
        ),
        "efficient-browser-use": (
            "full resolution",
            "full size",
            "full-size screenshot",
        ),
    }
    for module, words in phrases.items():
        if any(word in prompt.casefold() for word in words):
            full_permission(h.db, module, h.scope, grant=True)
    return prompt_advice(h, prompt)


def capture_stop(h):
    if "handoff" not in h.enabled:
        return {}
    h.db.execute(
        "INSERT INTO turns VALUES(?,?,NULL,?) ON CONFLICT(session,turn) DO UPDATE SET reply=excluded.reply",
        (h.session, h.turn, h.e.get("last_assistant_message")),
    )


def capture_compaction(h):
    log(
        h.db,
        h.session,
        "savings-proof",
        h.event,
        turn=h.turn,
        trigger=h.e.get("trigger"),
    )


def capture_interrupt(h):
    log(h.db, h.session, "mods", "interrupted", turn=h.turn)


def capture_request(h):
    if "cache-clock" in h.enabled:
        h.db.execute(
            "INSERT OR REPLACE INTO activity VALUES(?,?)", (h.session, time.time())
        )
    if "savings-proof" in h.enabled:
        h.db.execute(
            "INSERT INTO requests VALUES(?,?,?,?,?,?)",
            (
                h.session,
                h.turn,
                time.time(),
                h.e.get("model"),
                h.e.get("status"),
                json.dumps(h.e.get("token_usage")),
            ),
        )
    usage = h.e.get("token_usage") or {}
    threshold = get(h.db, "handoff_next_threshold", h.session) or get(
        h.db, "handoff_threshold", h.session
    )
    if "handoff" in h.enabled and usage.get("input_tokens", 0) >= threshold:
        put(h.db, "handoff_due", True, h.session)
        put(h.db, "handoff_next_threshold", usage["input_tokens"] + 100000, h.session)


def agent_advice(h, args):
    db = h.db
    session = h.session
    prompt = args.get('message', args.get('prompt', ''))
    if (
        args.get('fork_turns') != 'none'
        or args.get('model')
        or not isinstance(prompt, str)
    ):
        return {}
    pick = decision(prompt)
    configured = get(db, 'model_' + pick['tier'], session) or os.getenv(
        'CODEX_FLOW_MODEL_' + pick['tier'].upper()
    )
    if not configured:
        return {}
    if not confident(pick):
        return {}
    log(
        db, session, 'model-router', 'suggested',
        model=configured, **pick,
    )
    replacement = {**args, 'model': configured}
    return context(
        h.event,
        'Token Mods suggests these arguments; preserve normal approval: '
        + json.dumps(replacement),
    )


def pre_tool(h):
    tool, args = h.e.get('tool_name', ''), h.e.get('tool_input')
    if not isinstance(args, dict):
        return {}
    if (
        tool in ('spawn_agent', 'Agent', 'collaboration.spawn_agent')
        and 'model-router' in h.enabled
    ):
        return agent_advice(h, args)
    if (
        tool not in (
            'mcp__chrome-devtools__take_screenshot',
            'mcp__chrome_devtools__take_screenshot',
        )
        or 'efficient-browser-use' not in h.enabled
    ):
        return {}
    if {'format', 'quality', 'filePath', 'scale', 'clip', 'fullPage'}.intersection(args):
        return {}
    if full_permission(h.db, 'efficient-browser-use', h.scope):
        return {}
    log(
        h.db, h.session, 'efficient-browser-use', 'jpeg-advice',
        token_savings=None,
    )
    replacement = {**args, 'format': 'jpeg', 'quality': 75}
    return context(
        h.event,
        'Token Mods suggests these arguments; preserve normal approval: '
        + json.dumps(replacement),
    )


def post_tool(h):
    if "handoff" in h.enabled:
        from insights import redact

        h.db.execute(
            "INSERT INTO tool_history VALUES(?,?,?,?,?,?)",
            (
                h.session,
                h.turn,
                time.time(),
                h.e.get("tool_name"),
                json.dumps(
                    redact(json.dumps(h.e.get("tool_input"), ensure_ascii=False))[
                        :12000
                    ]
                ),
                redact(str(h.e.get("tool_response", "")))[:800],
            ),
        )
    from input_flow import route_result

    return route_result(h.db, h.e, h.session, h.scope, h.enabled)


EVENTS = {
    "SessionStart": session_start,
    "UserPromptSubmit": prompt_submit,
    "Stop": capture_stop,
    "PreCompact": capture_compaction,
    "PostCompact": capture_compaction,
    "Interrupt": capture_interrupt,
    "PostModelRequest": capture_request,
    "PreToolUse": pre_tool,
    "PostToolUse": post_tool,
}


def hook(db, e):
    event, session = e["hook_event_name"], e["session_id"]
    scope = session + (":" + e["agent_id"] if e.get("agent_id") else "")
    turn = e.get("turn_id", "")
    enabled = active(db, session)
    if os.environ.get("TOKEN_MODS_WORKER") == "1":
        enabled -= {
            "input-router",
            "research-router",
            "model-router",
            "effort-optimizer",
        }
    handler = EVENTS.get(event)
    if not handler:
        return {}
    state = SimpleNamespace(
        db=db,
        e=e,
        event=event,
        session=session,
        scope=scope,
        turn=turn,
        enabled=enabled,
    )
    return handler(state) or {}


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hook")
    sub.add_parser("sessions")
    for name in ("list", "usage", "events"):
        q = sub.add_parser(name)
        q.add_argument("--session", default="")
        if name == "usage":
            q.add_argument("--day")
    for name in ("on", "off", "full"):
        q = sub.add_parser(name)
        q.add_argument("module", choices=NAMES)
        q.add_argument("--session", default="")
    q = sub.add_parser("set")
    q.add_argument("name")
    q.add_argument("value")
    q.add_argument("--session", default="")
    q = sub.add_parser("reset")
    q.add_argument("name")
    q.add_argument("--session", default="")
    for name in ("handoff", "clock"):
        q = sub.add_parser(name)
        q.add_argument("session")
    return p.parse_args()


def main():
    a = parse_args()
    if a.cmd == "hook":
        try:
            event = json.load(sys.stdin)
            with database() as db:
                db.execute("BEGIN IMMEDIATE")
                output = hook(db, event)
            print(json.dumps(output, ensure_ascii=True))
        except Exception as error:
            print("{}")
            print("Token Mods passed original through: " + str(error), file=sys.stderr)
        return
    from tools_api import call

    params = vars(a).copy()
    params["action"] = params.pop("cmd")
    if a.cmd == "set":
        try:
            params["value"] = json.loads(a.value)
        except ValueError:
            pass
    name = {"usage": "savings_proof", "clock": "cache_clock", "handoff": "handoff"}.get(
        a.cmd, "mods"
    )
    print(json.dumps(call(name, params), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    main()
