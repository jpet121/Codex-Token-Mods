"""Verify recorded original bytes; keep legacy and unrelated reads explicit."""

import hashlib
from itertools import chain
import json
import os
from pathlib import Path
import re


def metadata(path, folder):
    if path.parent != Path(folder).resolve():
        return None, "not_recorded"
    sidecar = Path(str(path) + ".integrity.json")
    if not sidecar.exists():
        return None, "unrecorded"
    try:
        if sidecar.stat().st_size > 4096:
            raise ValueError("metadata exceeds its format limit")
        value = json.loads(sidecar.read_text(encoding="utf-8"))
        match value:
            case {
                "kind": "token-mods-original",
                "schema": 1,
                "size": int() as size,
                "sha256": str() as digest,
            } if (
                {type(value["schema"]), type(size)} == {int}
                and size >= 0
                and re.fullmatch(r"[0-9a-f]{64}", digest)
            ):
                return value, "verified"
        raise ValueError("invalid recorded identity")
    except (ValueError, TypeError, AttributeError) as error:
        message = f"Saved original integrity metadata is invalid: {sidecar}"
        raise ValueError(message) from error


def read_source(path, offset, limit, folder):
    path = Path(path).resolve()
    recorded, status = metadata(path, folder)
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if recorded:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)
            if (
                before.st_size != recorded["size"]
                or digest.hexdigest() != recorded["sha256"]
            ):
                raise ValueError(
                    f"Saved original integrity mismatch: {path}. Preserve it and recover the source again."
                )
        stream.seek(offset)
        raw = stream.read(limit)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(
                f"Source changed during integrity/read verification: {path}"
            )
    identity = dict(status=status)
    if recorded:
        identity.update(sha256=recorded["sha256"], size=recorded["size"])
    else:
        identity["note"] = (
            "No previously recorded digest; this read does not prove historical integrity."
        )
    return raw, identity, after.st_size


def reference_paths(values, root):
    pattern = re.compile(r"""[A-Za-z]:[\\/][^\r\n"'<>]+|/[^\r\n"'<>]+""")
    markers = re.compile(r"(?:Full original JSON|Original source):\s*", re.I)
    candidates = set()
    pending = [values]
    while pending:
        value = pending.pop()
        match value:
            case dict():
                pending.extend(value.values())
            case list():
                pending.extend(value)
            case str():
                candidates.add(value)
                parts = markers.split(value)
                candidates.update(chain.from_iterable(map(pattern.findall, parts)))
    paths = set()
    for candidate in candidates:
        try:
            path = Path(candidate.strip().rstrip(").,;"))
            match (
                path.is_absolute(),
                path.drive.startswith("\\\\"),
                path.drive.casefold() == root.drive.casefold(),
            ):
                case (False, _, _) | (_, True, False):
                    continue
            path = path.resolve()
            if path.parent == root:
                paths.add(path)
        except (OSError, ValueError):
            continue
    return paths
