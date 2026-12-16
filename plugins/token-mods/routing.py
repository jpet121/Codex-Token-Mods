"""Extract conservatively and select independent workers without a paid classifier."""

import json
import re


from heapq import heapify, heappop
INVALID_JSON = object()


def decode_json(text, fallback=...):
    try:
        return json.loads(text)
    except ValueError:
        if fallback is ...:
            raise
        return fallback


def confident(pick, minimum=0.6, deep_minimum=None):
    confidence = pick.get("confidence")
    if confidence is None:
        return False
    if deep_minimum is not None:
        minimum = deep_minimum if pick["tier"] == "deep" else minimum
    return confidence >= minimum


def selected_effort(explicit, pick, automatic=True):
    return explicit or (pick["effort"] if automatic else None)


DEEP_WORDS = {
    "architecture", "audit", "investigate", "debug", "prove", "design",
    "security", "concurrency", "migration", "verify", "compare",
}
EASY_WORDS = {"extract", "format", "list", "translate", "sort", "summarize", "summarise"}
CHANGE_WORDS = {"implement", "fix", "write", "change", "delete", "run", "build", "deploy", "rename"}


def decision(prompt):
    words = set(re.findall(r"[a-z]+", prompt.lower()))
    high = words & DEEP_WORDS
    easy = words & EASY_WORDS
    changes = words & CHANGE_WORDS
    quick = easy and not changes and len(prompt) <= 400
    tier = "deep" if high else "quick" if quick else "standard"
    return dict(
        tier=tier,
        effort={"quick": "low", "standard": "medium", "deep": "high"}[tier],
        confidence=0.8 if tier != "standard" else None,
        confidence_kind="uncalibrated rule score",
        reason={
            "deep": "risk/verification vocabulary",
            "quick": "bounded read-only task",
            "standard": "ambiguous or ordinary work; keep defaults",
        }[tier],
    )


def text_blocks(value):
    match value:
        case str():
            return value
        case list():
            return "\n".join(text_blocks(x) for x in value)
        case dict():
            if value.get("type") in ("image", "audio", "resource_link") or value.get("isError"):
                raise ValueError("media, resource handles, or failed result")
            if value.get("type") == "text":
                return value.get("text", "")
            if "content" in value:
                return text_blocks(value["content"])
            return json.dumps(value, ensure_ascii=False, indent=2)
    return str(value)


def excerpts(text, query, cap=5000):
    terms = set(re.findall(r"\w+", query.casefold()))
    chunks = []
    # Fixed chunks bound each candidate, including JSON on one enormous line.
    for number, line in enumerate(text.splitlines(), 1):
        for offset in range(0, len(line), 1200):
            part = line[offset : offset + 1200]
            score = len(terms.intersection(re.findall(r"\w+", part.casefold())))
            chunks.append((-score, number, offset, part))
    heapify(chunks)
    selected, used = [], 0
    while chunks:
        _, number, offset, part = heappop(chunks)
        entry = f"L{number} char {offset}: {part}"
        if used + len(entry) > cap:
            continue
        selected.append((number, offset, entry))
        used += len(entry) + 1
        if used >= cap - 200:
            break
    selected.sort()
    entries = []
    for _, _, entry in selected:
        entries.append(entry)
    return "\n".join(entries)


PAGING = re.compile(
    r"^(page|page_number|current_page|per_page|page_size|page_count|pages|total_pages|count|total|total_count|has_more|has_next|has_next_page|next_page|next_page_token|next_cursor|cursor|offset|limit)$",
    re.I,
)


def paging_field(key, child, name, out):
    if (
        key is not None
        and PAGING.match(key)
        and not isinstance(child, (dict, list))
    ):
        out[name] = child
        return
    if isinstance(child, (dict, list)):
        paging(
            child,
            name,
            out,
        )
        return
    match key, child:
        case "text", str() if child.lstrip().startswith(("{", "[")):
            try:
                paging(
                    json.loads(child),
                    name,
                    out,
                )
            except ValueError:
                pass


def paging(value, prefix="", out=None):
    out = {} if out is None else out
    match value:
        case dict():
            children = (
                (key, prefix + "." + key if prefix else key, child)
                for key, child in value.items()
            )
        case list():
            children = (
                (None, prefix + f"[{index}]", child)
                for index, child in enumerate(value)
            )
        case _:
            return out
    for key, name, child in children:
        paging_field(key, child, name, out)
    return out


def instruction_path(text):
    return bool(
        re.search(
            r"(?i)(?:AGENTS|CLAUDE|SKILL)\.md|[/\\]skills[/\\]|[/\\]memor(?:y|ies)[/\\]|settings(?:\.local)?\.json|switches\.json|config\.toml",
            text,
        )
    )
