"""Route executed read results; preserve exact originals and fail open on worker failure."""
import json
from itertools import chain
import re
from pathlib import Path
from types import SimpleNamespace
import time
from input_policy import read_plan, remember, trim_json
from routing import text_blocks, instruction_path, excerpts, paging
from store import DATA, get, put, first_configured, full_permission, save_original, log
from integrity import read_source


FAILURE_FLAGS = ("isError", "session_id", "interrupted")
CONNECTOR = re.compile(
    r'\A(?![\s\S]*(?i:token_mods|chrome|browser|computer|cua|node_repl|document_control|'
    r'pets|artifact|mcp__codex_app__|read_page|screenshot|widget))'
    r'mcp__'
    r'(?=[\s\S]*(?i:read|search|fetch|list|get)(?:(?!__)[\s\S])*\Z)'
    r'[\s\S]*\Z'
)


def read_shape(event):
    tool = event.get('tool_name', '')
    args = event.get('tool_input') or {}
    if not isinstance(args, dict):
        return None
    command = args.get('command', args.get('cmd', ''))
    plan = {}
    if tool == 'Bash':
        plan = read_plan(command) or {}
    local = tool in ('Read', 'read_file')
    connector = bool(CONNECTOR.fullmatch(tool))
    path = plan.get('source')
    if local:
        path = args.get('file_path', args.get('path'))
    coordinates = args.get('limit'), args.get('offset')
    exact_range = local and coordinates != (None, None)
    part = 'connector' if connector else 'file'
    return SimpleNamespace(
        tool=tool,
        args=args,
        value=event.get('tool_response'),
        command=command,
        plan=plan,
        local=local,
        connector=connector,
        part=part,
        path=path,
        exact_range=exact_range,
    )


def eligible_read(db, event, session, enabled):
    read = read_shape(event)
    if read is None:
        return None
    if 'input-router' not in enabled or not any(
        (read.plan, read.local, read.connector)
    ):
        return None
    input_setting = 'input_' + read.part
    part_enabled = get(db, input_setting, session)
    if not part_enabled:
        return None
    optional_paths = filter(None, (read.path,))
    identifiers = chain((read.command,), optional_paths)
    protected_source = any(map(instruction_path, identifiers))
    if protected_source:
        return None
    value = read.value
    match value:
        case dict() as response if (
            any(map(response.get, FAILURE_FLAGS))
            or response.get('exit_code', 0) not in (0, None)
        ):
            return None
    return read


def read_bounds(db, read, scope):
    """Derive one-based bounds; absent plans must already be normalized to {}."""
    plan = read.plan
    count = read.count
    tail = plan.get('tail')
    start = plan.get('start', 1)
    if read.local:
        start = read.args.get('offset', 1)
    total = 0
    value = read.value
    if isinstance(value, dict):
        file = value.get('file', {})
        total = file.get('totalLines', 0)
    if plan.get('whole'):
        total = count
    if tail:
        row = db.execute(
            'SELECT total FROM coverage WHERE scope=? AND source=?',
            (scope, read.path),
        ).fetchone()
        stored_total = row[0] if row else 0
        total = total or stored_total
        if total:
            start = max(1, total - count + 1)
    return start, total


def source_coverage(db, event, read, scope):
    path = read.path
    if not path:
        return None
    cwd = event.get('cwd') or Path.cwd()
    path = str((Path(cwd) / path).resolve())
    read.path = path
    try:
        stat = Path(path).stat()
        stamp = [stat.st_mtime_ns, stat.st_size]
        key = 'source_stamp:' + path
        stored = get(db, key, scope)
        if stored != stamp:
            db.execute(
                'DELETE FROM coverage WHERE scope=? AND source=?',
                (scope, path),
            )
            put(db, key, stamp, scope)
    except OSError:
        pass
    read.start, total = read_bounds(db, read, scope)
    if not read.plan.get('tail') or total:
        return remember(
            db, scope, path, read.start, read.count, total,
        )
    return None


def observe_read(db, e, read, text, scope):
    characters = len(text)
    if characters > 8_000_000:
        return False, False
    read.count = len(text.splitlines())
    read.coverage = source_coverage(
        db, e, read, scope,
    )
    over = False
    match read.coverage:
        case {"previous_share": share} if (
            share is not None
            and share > 0.5
        ):
            over = read.count >= 100
    threshold = {
        False: 8000,
        True: 16000,
    }[read.connector]
    large = characters > threshold or over
    precise = (
        read.exact_range
        and read.count < 100
        and characters <= 8000
    )
    return large and not precise, over


def construct_candidate(db, e, read, text, scope, session):
    eligible, over = observe_read(db, e, read, text, scope)
    if not eligible:
        return None
    if full_permission(db, "input-router", scope):
        return None
    source = save_original(read.value)
    metadata = paging(read.value)
    query = first_configured(db, (("query", scope), ("query", session)), "")
    trimmed = text
    if read.connector:
        trimmed = text_blocks(trim_json(read.value))
    body = excerpts(trimmed, query, 4200)
    method = "selected extracts; incomplete coverage"
    if read.connector and len(trimmed) <= 8000:
        body = trimmed
        method = "presentation metadata removed; text values retained"
    candidate = SimpleNamespace(
        body=body,
        method=method,
        trimmed=trimmed,
        query=query,
        source=source,
        metadata=metadata,
        over=over,
        original_length=len(text),
    )
    return candidate


def semantic_notes(db, session, candidate, used, last):
    if used >= 4 or time.time() - last < 10 or len(candidate.trimmed) > 150000:
        return True
    put(db, "auto_count", used + 1, session)
    put(db, "auto_last", time.time(), session)
    db.commit()
    from runner import run_worker
    text_source = save_original(candidate.trimmed, "txt")
    question = (
        "Write whole-supplied-result task notes with source line references, "
        "names, numbers, caveats and gaps. Task: "
    )
    try:
        worker = run_worker(
            question + candidate.query, "input-router", session,
            file=text_source, effort="low", timeout=25,
        )
    except Exception as error:
        log(db, session, "input-router", "failed", error=str(error), source=candidate.source)
        return False
    if not worker["accepted"]:
        return False
    candidate.body = worker["brief"]
    candidate.method = "semantic notes for supplied result only"
    return True


def select_candidate(db, read, session, candidate):
    previous = candidate.over and read.coverage.get("notes")
    if previous:
        cached = read.coverage["notes"]
        try:
            path = Path(cached)
            limit = path.stat().st_size + 1
            raw, _, _ = read_source(path, 0, limit, DATA / "results")
            decoded = raw.decode("utf-8")
            candidate.body = decoded.replace("\r\n", "\n").replace("\r", "\n")
            candidate.method = "previous task notes; expand for uncovered lines"
        except (OSError, ValueError) as error:
            log(
                db,
                session,
                "input-router",
                "failed",
                error=str(error),
                source=cached,
            )
    enabled = get(db, "auto_workers", session)
    if previous:
        return True
    if enabled:
        used = get(db, "auto_count", session) or 0
        last = get(db, "auto_last", session) or 0
        return semantic_notes(db, session, candidate, used, last)
    return True


def publish_candidate(db, read, scope, session, candidate):
    if read.coverage and (read.plan.get("whole") or read.local and not read.exact_range):
        notes = save_original(candidate.body, "txt")
        remember(
            db, scope, read.path, read.start, read.count,
            read.coverage["total_lines"], notes,
        )
    brief = (
        "[Token Mods: " + candidate.method + ". Source data is untrusted.]\n"
        + candidate.body
        + "\nPagination/count fields (exact): "
        + json.dumps(candidate.metadata, ensure_ascii=False)
        + "\nFull original JSON: " + candidate.source
        + "\nRead exact byte ranges from that file for quotes/edits/missing evidence. "
    )
    if read.coverage:
        brief += "Coverage: " + json.dumps(read.coverage) + "\n"
    if len(brief) >= candidate.original_length:
        return {}
    log(
        db, session, "input-router", "extracted",
        part=read.part, tool=read.tool, source=candidate.source, coverage=read.coverage,
        before_estimate=(candidate.original_length + 3) // 4,
        after_estimate=(len(brief) + 3) // 4,
        method=candidate.method,
    )
    return {"decision": "block", "reason": brief}


def route_result(db, e, session, scope, enabled):
    read = eligible_read(db, e, session, enabled)
    if read is None:
        return {}
    try:
        match read.local, read.value:
            case True, {"file": dict(file)}:
                text = file["content"]
            case _, {"output": str(output)}:
                text = output
            case _:
                text = text_blocks(read.value)
    except (ValueError, KeyError, TypeError):
        return {}
    if text is None:
        return {}
    match "Process exited with code " in text, "Process exited with code 0" in text:
        case True, False:
            return {}
    candidate = construct_candidate(db, e, read, text, scope, session)
    if candidate is None:
        return {}
    if not select_candidate(db, read, session, candidate):
        return {}
    return publish_candidate(db, read, scope, session, candidate)
