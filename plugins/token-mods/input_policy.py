"""Classify reads, trim connector presentation metadata and track interval coverage without losing original evidence."""

import json
import re
import shlex
from operator import itemgetter, methodcaller, sub
from routing import instruction_path, decode_json, INVALID_JSON

READERS = {
    "get-content",
    "gc",
    "cat",
    "head",
    "tail",
    "sed",
    "awk",
    "gawk",
    "nl",
    "jq",
    "yq",
    "curl",
    "wget",
    "grep",
    "rg",
    "bat",
    "more",
    "less",
    "tac",
    "zcat",
    "strings",
    "pdftotext",
}
HELPERS = {
    "sort",
    "sort-object",
    "select-object",
    "select-string",
    "where-object",
    "uniq",
    "cut",
    "tr",
    "column",
    "fold",
    "expand",
    "wc",
}
DROP = re.compile(
    r"(?i)^(?:avatar(?:_url)?|thumbnail(?:_url)?|icon(?:_url)?|image_url|logo_url|html|.*_html|rich_text|.*_rich_text|__typename|etag|_links|_meta|color|.*_color|emoji|placeholder)$"
)


COMMAND = re.compile(
    r"""(?![\s\S]*\$\()(?![\s\S]*\$\{)"""
    r"""(?![\s\S]*\.(?:ipynb|png|jpe?g|gif|webp|docx|xlsx|pptx|pdf)\b)"""
    r"""(?:'[^']*'|"[^"]*"|[^'";&`\n<>])*""",
    re.I,
)
PARTS = re.compile(r"""(?:'[^']*'|"[^"]*"|[^'"|])*\|""")
BAD_OPTIONS = re.compile(
    r"(?i)--files\b|--files-with(?:out)?-matches|--count|(?:^|\s)-[lcL]\b|--pre\b|--exec\b"
)


def _read_groups(command):
    if instruction_path(command):
        return None
    if COMMAND.fullmatch(command) is None:
        return None
    groups = []
    reader_seen = False
    allowed = READERS | HELPERS
    strip_quotes = methodcaller("strip", "\"'")
    for part in PARTS.findall(command + "|"):
        segment = part[:-1]
        try:
            raw_tokens = shlex.split(segment, posix=False)
        except ValueError:
            return None
        tokens = list(map(strip_quotes, raw_tokens))
        name = next(iter(tokens), "").lower()
        if name not in allowed:
            return None
        if BAD_OPTIONS.search(segment):
            return None
        arguments = tokens[1:]
        reader_seen |= name in READERS
        groups.append((name, arguments))
    return groups if reader_seen else None


SOURCE_READERS = {"get-content", "gc", "cat", "head", "tail", "nl", "bat"}

SOURCE_OPTIONS = {
    "-literalpath": "source",
    "-path": "source",
    "-totalcount": "limit",
    "-head": "limit",
    "-first": "limit",
    "-n": "limit",
    "-tail": "tail",
}

SELECT_OPTIONS = {"-skip": ("start", 1), "-first": ("limit", 0)}

SED_RANGE = re.compile(r"(\d+)(?:,(\d+))?p")


def _source_arguments(args):
    values = {"source": [], "limit": [], "tail": []}
    index = 0
    argument_count = len(args)
    ignored = {"-raw", "-encoding", "utf8", "utf-8"}
    while index < argument_count:
        argument = args[index]
        option = argument.lower()
        field = SOURCE_OPTIONS.get(option)
        if field is not None and index + 1 < argument_count:
            values[field].append(args[index + 1])
            index += 2
            continue
        if option not in ignored and not argument.startswith("-"):
            values["source"].append(argument)
        index += 1
    try:
        limits = list(map(int, values["limit"]))
    except ValueError:
        return None
    sources = values["source"]
    source = sources[0] if len(sources) == 1 else None
    limit = next(reversed(limits), None)
    tail = bool(values["tail"])
    return source, limit, tail


def _read_limits(groups, source, start, limit, tail):
    plan = dict(
        source=source,
        start=start,
        limit=limit,
        tail=tail,
    )
    try:
        for name, args in groups[1:]:
            if name != "select-object":
                continue
            lower = list(map(str.lower, args))
            for key in SELECT_OPTIONS.keys() & set(lower):
                field, adjustment = SELECT_OPTIONS[key]
                token_index = lower.index(key) + 1
                raw_value = args[token_index]
                value = int(raw_value)
                plan[field] = value + adjustment
    except (ValueError, IndexError):
        return None
    # Whole-source eligibility uses the original reader, before pipeline selectors.
    plan["whole"] = (
        source is not None and limit is None and not tail and len(groups) == 1
    )
    return plan


def read_plan(command):
    groups = _read_groups(command)
    if not groups:
        return None
    source, start, limit, tail = None, 1, None, False
    match groups[0]:
        case ("sed", ["-n", specification, _, *_]):
            bounds = SED_RANGE.fullmatch(specification)
            if bounds is not None:
                source = groups[0][1][-1]
                start = int(bounds[1])
                limit = int(bounds[2] or bounds[1]) - start + 1
        case (name, args) if name in SOURCE_READERS:
            parsed = _source_arguments(args)
            if parsed is None:
                return None
            source, limit, tail = parsed
            tail = tail or name == "tail"
    return _read_limits(groups, source, start, limit, tail)


def trim_json(value):
    if isinstance(value, list):
        return list(map(trim_json, value))
    if not isinstance(value, dict):
        return value
    out = {}
    for key, child in value.items():
        if DROP.fullmatch(key):
            continue
        if key != "text" or not isinstance(child, str):
            out[key] = trim_json(child)
            continue
        decoded = decode_json(child, INVALID_JSON)
        if decoded is INVALID_JSON:
            out[key] = child
            continue
        out[key] = json.dumps(
            trim_json(decoded),
            ensure_ascii=False,
            indent=2,
        )
    return out


def remember(db, scope, source, start, count, total, notes=None):
    row = db.execute(
        "SELECT ranges,total,notes FROM coverage WHERE scope=? AND source=?",
        (scope, source),
    ).fetchone()
    raw, stored_total, stored_notes = row or ("[]", 0, None)
    ranges = json.loads(raw)
    starts = map(itemgetter(0), ranges)
    ends = map(itemgetter(1), ranges)
    previous = sum(map(sub, ends, starts))
    total = total or stored_total
    notes = notes or stored_notes
    ranges.append([max(1, start), max(1, start) + count])
    merged = []
    for low, high in sorted(ranges):
        if merged and low <= merged[-1][1]:
            merged[-1][1] = max(high, merged[-1][1])
        else:
            merged.append([low, high])
    db.execute(
        "INSERT OR REPLACE INTO coverage VALUES(?,?,?,?,?)",
        (scope, source, json.dumps(merged), total, notes),
    )
    starts = map(itemgetter(0), merged)
    ends = map(itemgetter(1), merged)
    lines = sum(map(sub, ends, starts))
    return dict(
        previous_share=previous / total if total else None,
        lines_seen=lines,
        total_lines=total,
        notes=notes,
    )
