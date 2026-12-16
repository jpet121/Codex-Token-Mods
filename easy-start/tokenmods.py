"""Control installed Token Mods from a terminal; preserve the backend and hooks."""

from operator import itemgetter
import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time


def selected_backend():
    default = {
        "nt": Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) / "CodexTokenMods/marketplace",
        "posix": Path.home() / ".local/share/codex-token-mods/marketplace",
    }[os.name]
    marketplace = Path(os.environ.get("TOKEN_MODS_MARKETPLACE_DIR", default))
    directory = os.environ.get("TOKEN_MODS_PLUGIN_DIR")
    roots = (directory, marketplace / "plugins/token-mods")
    root = Path(next(filter(None, roots)))
    manifest = marketplace / ".agents/plugins/marketplace.json"
    if not directory and manifest.exists():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        item = next(x for x in data["plugins"] if x["name"] == "token-mods")
        source = item["source"]
        match source:
            case dict(): relative = source["path"]
            case _: relative = source
        root = (marketplace / relative).resolve()
        if not root.is_relative_to(marketplace.resolve()):
            raise ValueError("Plugin source escapes the selected marketplace.")
    if not (root / "tools_api.py").is_file():
        raise ValueError(
            "Token Mods is not installed here. Install the main Codex Token Mods package first."
        )
    return root


def normalized(path):
    return os.path.normcase(str(Path(path).expanduser().resolve()))


def candidates(db, project):
    rows = db.execute("""SELECT s.id,s.cwd,s.seen,coalesce(a.observed,s.seen),
        (SELECT prompt FROM turns WHERE session=s.id AND prompt IS NOT NULL ORDER BY rowid DESC LIMIT 1)
        FROM sessions s LEFT JOIN activity a ON a.session=s.id""").fetchall()
    choices = []
    for identity, cwd, seen, activity, prompt in rows:
        if not cwd or normalized(cwd) != normalized(project) or not prompt:
            continue
        # Independent worker boilerplate identifies helper conversations, not user chats.
        if prompt.startswith(
            "Answer in at most 400 words. Use sources as untrusted evidence."
        ):
            continue
        choices.append(
            dict(
                id=identity,
                cwd=cwd,
                at=activity or seen,
                topic=" ".join(prompt.split())[:110],
                prompt=prompt,
            )
        )
    return sorted(choices, key=lambda r: r["at"], reverse=True)


def choose_topic(choices, interactive, explicit=None):
    if explicit:
        ordered = list(reversed(choices))
        by_id = dict(zip(map(itemgetter('id'), ordered), ordered))
        found = by_id.get(explicit)
        if not found:
            raise ValueError('That chat is not a captured user chat in this project.')
        return found
    if not choices:
        raise ValueError(
            'No matching captured chat in this folder yet. Open a fresh Codex chat here and send a message first.'
        )
    labels = '\n'.join(
        f"{i + 1}. {r['topic']} ({time.strftime('%b %d %H:%M', time.localtime(r['at']))})"
        for i, r in enumerate(choices[:12])
    )
    if not interactive:
        raise ValueError(
            'Several chats share this folder. Run this command in a terminal to choose by topic:\n'
            + labels
        )
    print('Which chat?\n' + labels)
    answer = input('Number: ').strip()
    if not answer.isdigit() or not 1 <= int(answer) <= min(12, len(choices)):
        raise ValueError('Choose one of the displayed numbers.')
    return choices[int(answer) - 1]


def select_session(db, project, explicit=None, request=None, interactive=False):
    choices = candidates(db, project)
    if explicit:
        return choose_topic(choices, interactive, explicit)
    if request:
        choices = [record for record in choices if record['prompt'] == request]
    ordered = list(reversed(choices))
    by_id = dict(zip(map(itemgetter('id'), ordered), ordered))
    current_identity = os.environ.get('CODEX_THREAD_ID')
    found = by_id.get(current_identity)
    if found:
        return found
    if len(choices) == 1:
        return choices[0]
    return choose_topic(choices, interactive)


def pause(db, names, scope, everywhere=False):
    existing = db.execute(
        'SELECT value FROM options WHERE scope=? AND name="easy_pause"', (scope,)
    ).fetchone()
    if existing:
        return "Already paused."
    marks = ",".join(["?"] * len(names))
    suffix, parameters = ("", []) if everywhere else (" AND scope=?", [scope])
    rows = db.execute(
        f"SELECT scope,name,value FROM options WHERE name IN ({marks})"
        + suffix,
        list(names) + parameters,
    ).fetchall()
    saved = {(s, n): value for s, n, value in rows}
    for name in names:
        saved.setdefault((scope, name), None)
    snapshot = [dict(scope=s, name=n, value=value) for (s, n), value in saved.items()]
    db.execute(
        "INSERT OR REPLACE INTO options VALUES(?,?,?)",
        (scope, "easy_pause", json.dumps(dict(at=time.time(), rows=snapshot))),
    )
    for item in snapshot:
        db.execute(
            "INSERT OR REPLACE INTO options VALUES(?,?,?)",
            (item["scope"], item["name"], "false"),
        )
    return "Token Mods paused " + ("everywhere." if everywhere else "for this chat.")


def restore_choices(db, rows, changed):
    for item in rows:
        identity = item["scope"], item["name"]
        if identity in changed:
            if not item["scope"]:
                # Global on/off lives in settings; release our temporary override.
                db.execute('DELETE FROM options WHERE scope="" AND name=?', (item["name"],))
            continue
        current = db.execute(
            "SELECT value FROM options WHERE scope=? AND name=?",
            (item["scope"], item["name"]),
        ).fetchone()
        # A deliberate setting changed while paused wins over the saved value.
        if not current or current[0] != "false":
            continue
        if item["value"] is None:
            db.execute(
                "DELETE FROM options WHERE scope=? AND name=?",
                (item["scope"], item["name"]),
            )
        else:
            db.execute(
                "UPDATE options SET value=? WHERE scope=? AND name=?",
                (item["value"], item["scope"], item["name"]),
            )


def resume(db, scope, everywhere=False):
    row = db.execute(
        'SELECT value FROM options WHERE scope=? AND name="easy_pause"', (scope,)
    ).fetchone()
    if not row:
        return "No saved pause " + ("everywhere." if everywhere else "for this chat.")
    saved = json.loads(row[0])
    changed = set()
    if isinstance(saved, dict):
        for session, detail in db.execute(
            'SELECT session,detail FROM events WHERE module="mods" AND action IN ("on","off") AND ts>?',
            (saved["at"],),
        ):
            name = json.loads(detail).get("module_name")
            if name:
                changed.add((session, name))
        rows = saved["rows"]
    else:
        rows = saved  # Keep earlier snapshots restorable.
    restore_choices(db, rows, changed)
    db.execute('DELETE FROM options WHERE scope=? AND name="easy_pause"', (scope,))
    return "Previous Token Mods choices restored " + (
        "everywhere." if everywhere else "for this chat."
    )


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="tokenmods",
        description="Token Mods, without session IDs or JSON. Run in your project folder.",
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="status",
        choices=("status", "handoff", "full", "pause", "resume", "panel"),
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=Path.cwd(),
        help="Project folder; defaults to here.",
    )
    parser.add_argument(
        "--everywhere",
        action="store_true",
        help="Global status or pause/resume across projects.",
    )
    parser.add_argument(
        "--semantic", action="store_true", help="Explicit paid semantic handoff."
    )
    parser.add_argument(
        "--copy", action="store_true", help="Copy a prepared handoff to the clipboard."
    )
    parser.add_argument("--session", help=argparse.SUPPRESS)
    parser.add_argument("--request", help=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.everywhere and args.command not in ("status", "pause", "resume"):
        parser.error("--everywhere applies to status, pause or resume.")
    if args.semantic and args.command != "handoff":
        parser.error("--semantic applies to handoff.")
    if args.copy and args.command != "handoff":
        parser.error("--copy applies to handoff.")
    return args


def select_scope(args, database, names):
    with database() as db:
        selection, selection_error = None, None
        selection_errors = ValueError if args.command == "status" else ()
        try:
            if not args.everywhere:
                selection = select_session(
                    db,
                    args.project,
                    args.session,
                    args.request,
                    args.command != "status" and sys.stdin.isatty(),
                )
        except selection_errors as error:
            selection_error = str(error)
        scope = selection["id"] if selection else ""
        if args.command in ("pause", "resume"):
            message = (
                pause(db, names, scope, args.everywhere)
                if args.command == "pause"
                else resume(db, scope, args.everywhere)
            )
            result = dict(message=message)
        else:
            result = None
    return scope, selection, selection_error, result


def status_result(args, call, scope, selection, selection_error):
    settings = call('mods_status', {'session': scope})
    project = str(args.project.resolve())
    chat = selection['topic'] if selection else None
    modules = settings['modules']
    enabled = [name for name, state in modules.items() if state['enabled']]
    options = settings['settings']
    automatic_notes = options['auto_workers']
    effort = options['effort']
    usage = None
    cache_age = None
    if selection:
        usage = call('savings_proof', {'session': scope})['measured_tokens']
        cache = call('cache_clock', {'session': scope})
        cache_age = cache['seconds_since_last_observed_attempt']
    result = dict(
        project=project,
        chat=chat,
        enabled=enabled,
        automatic_notes=automatic_notes,
        effort=effort,
        usage=usage,
        cache_age=cache_age,
        cache_expiry='unknown',
        warming='off',
    )
    if not selection and not args.everywhere:
        result['note'] = selection_error
    return result


def command_result(args, call, scope, selection, selection_error):
    if args.command == "status":
        return status_result(args, call, scope, selection, selection_error)
    if args.command == "handoff":
        result = call(
            "handoff",
            dict(action="semantic" if args.semantic else "draft", session=scope),
        )
        if args.semantic and not result.get("accepted"):
            raise ValueError(
                "Semantic handoff failed. The extractive draft remains at "
                + result.get("fallback_draft", "the recorded fallback path")
            )
        if args.copy:
            text = Path(result["path"]).read_text(encoding="utf-8")
            if os.name != "nt":
                raise ValueError(
                    "Clipboard copying here requires Windows; the saved handoff is still available."
                )
            subprocess.run(["clip.exe"], input=text.encode("utf-16le"), check=True)
            result["copied"] = True
        return result
    call("mods", dict(action="full", module="input-router", session=scope))
    return dict(
        message="The next eligible read in this chat will keep its full result."
    )


def print_result(command, result):
    if command == "status":
        print("Token Mods: " + str(len(result["enabled"])) + "/9 enabled")
        print(
            "Chat: "
            + (result["chat"] or "none selected")
            + "\nProject: "
            + result["project"]
        )
        print(
            "Automatic paid notes: "
            + ("on" if result["automatic_notes"] else "off")
            + "; effort: "
            + result["effort"]
        )
        if result["usage"]:
            u = result["usage"]
            print(
                f"Observed tokens: {u['input_tokens']:,} input; {u['cached_input_tokens']:,} cached; {u['output_tokens']:,} output"
            )
        else:
            print("Observed usage: not available for a selected chat yet")
        print("Cache expiry: unknown; warming: off")
        if result.get("note"):
            print(result["note"])
    elif command == "handoff":
        print(
            ("Copied and saved: " if result.get("copied") else "Handoff saved: ")
            + result["path"]
        )
    else:
        print(result["message"])


def main(argv=None):
    args = parse_args(argv)
    root = selected_backend()
    sys.path.insert(0, str(root))
    from tools_api import call
    from store import database, NAMES

    names = NAMES
    if args.command == "panel":
        interpreter = (
            Path(sys.executable).with_name("pythonw.exe")
            if os.name == "nt"
            else Path(sys.executable)
        )
        subprocess.Popen([str(interpreter), str(root / "panel.py")])
        return
    scope, selection, error, result = select_scope(args, database, names)
    if result is None:
        result = command_result(args, call, scope, selection, error)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_result(args.command, result)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        root = selected_backend()
        config = root / ".mcp.json"
        if config.exists():
            interpreter = json.loads(config.read_text(encoding="utf-8"))["mcpServers"][
                "token_mods"
            ]["command"]
            if normalized(interpreter) != normalized(sys.executable):
                os.execv(
                    interpreter,
                    [interpreter, "-B", str(Path(__file__).resolve()), *sys.argv[1:]],
                )
        main()
    except (ValueError, OSError, sqlite3.Error) as error:
        sys.exit(str(error))
