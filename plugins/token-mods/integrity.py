"""Verify recorded original bytes; keep legacy and unrelated reads explicit."""
import hashlib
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
        valid = (value.get("kind") == "token-mods-original"
                 and type(value.get("schema")) is int and value["schema"] == 1
                 and type(value.get("size")) is int and value["size"] >= 0
                 and isinstance(value.get("sha256"), str)
                 and len(value["sha256"]) == 64
                 and set(value["sha256"]) <= set("0123456789abcdef"))
        if not valid:
            raise ValueError("invalid recorded identity")
        return value, "verified"
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError(f"Saved original integrity metadata is invalid: {sidecar}") from error


def read_source(path, offset, limit, folder):
    path = Path(path).resolve()
    recorded, status = metadata(path, folder)
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if recorded:
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)
            if (before.st_size != recorded["size"]
                    or digest.hexdigest() != recorded["sha256"]):
                raise ValueError(f"Saved original integrity mismatch: {path}. Preserve it and recover the source again.")
        stream.seek(offset)
        raw = stream.read(limit)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError(f"Source changed during integrity/read verification: {path}")
    identity = dict(status=status)
    if recorded:
        identity.update(sha256=recorded["sha256"], size=recorded["size"])
    else:
        identity["note"] = "No previously recorded digest; this read does not prove historical integrity."
    return raw, identity, after.st_size


def references(values, folder):
    """Inspect captured private-original references without creating an export."""
    root = Path(folder).resolve()
    pattern = re.compile(r'''[A-Za-z]:[\\/][^\r\n"'<>]+|/[^\r\n"'<>]+''')
    paths = set()
    pending = [values]
    while pending:
        value = pending.pop()
        if isinstance(value, dict): pending.extend(value.values())
        elif isinstance(value, list): pending.extend(value)
        elif isinstance(value, str):
            candidates = [value]
            for part in re.split(r'(?:Full original JSON|Original source):\s*', value, flags=re.I):
                candidates.extend(pattern.findall(part))
            for candidate in candidates:
                try:
                    path = Path(candidate.strip().rstrip(').,;'))
                    if not path.is_absolute(): continue
                    if path.drive.startswith('\\\\') and path.drive.casefold() != root.drive.casefold(): continue
                    path = path.resolve()
                    if path.parent == root: paths.add(str(path))
                except (OSError, ValueError): pass
    checks, gaps = [], []
    for value in sorted(paths):
        try:
            _, identity, _ = read_source(value, 0, 0, folder)
            checks.append(dict(source=value, integrity=identity))
        except (ValueError, OSError) as error:
            gaps.append(dict(source=value, error=str(error), recovery='Retrieve the original source again; captured evidence is incomplete.'))
    return checks, gaps
