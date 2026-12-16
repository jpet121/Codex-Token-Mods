"""Keep owned installation state and version-guarded host configuration."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import uuid

PLUGIN_ID = "token-mods@local-token-tools"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def atomic_write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
    with temporary.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def config_client():
    sys.path.insert(0, str(Path(__file__).parent / "plugins/token-mods"))
    from companion import Client
    return Client(interactive=False)


def plugin_state(client):
    response = client.request("config/read", {"includeLayers": True})
    layer = next((x for x in response.get("layers") or []
                  if x["name"].get("type") == "user"), None)
    if layer is None:
        raise ValueError("Host supplied no user configuration version; activation stopped.")
    return dict(entry=(layer.get("config") or {}).get("plugins", {}).get(PLUGIN_ID),
                version=layer["version"], file=layer["name"]["file"])


def guarded_plugin(expected, value):
    client = config_client()
    try:
        current = plugin_state(client)
        if current["entry"] != expected:
            raise ValueError("Owned plugin settings changed; preserve current settings and review installation recovery.")
        return client.request("config/value/write", dict(
            keyPath="plugins." + json.dumps(PLUGIN_ID), mergeStrategy="replace",
            value=value, filePath=current["file"], expectedVersion=current["version"]))
    finally:
        client.close()


def current_plugin(details=False):
    client = config_client()
    try:
        state = plugin_state(client)
        return state if details else state["entry"]
    finally:
        client.close()


def live_process(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return ctypes.get_last_error() == 5
    try:
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
            return True
        return code.value == 259
    finally:
        kernel.CloseHandle(handle)


def acquire_lock(destination, recover=False):
    path = destination / ".token-mods-install.lock"
    if path.exists() and recover:
        previous = read_json(path)
        if (previous.get("owner") != "codex-token-mods" or previous.get("host") != socket.gethostname()
                or live_process(previous["pid"])):
            raise ValueError("Installation lock is active or foreign; preserve it for review.")
        path.unlink()
    value = dict(pid=os.getpid(), host=socket.gethostname(), owner="codex-token-mods")
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream)
    return path


def selected_plugin(destination):
    manifest = destination / ".agents/plugins/marketplace.json"
    data = read_json(manifest)
    if data.get("name") != "local-token-tools":
        raise ValueError("Destination belongs to another marketplace.")
    item = next(x for x in data["plugins"] if x["name"] == "token-mods")
    source = item["source"]
    relative = source["path"] if isinstance(source, dict) else source
    plugin = (destination / relative).resolve()
    if not plugin.is_relative_to(destination.resolve()):
        raise ValueError("Owned plugin source escapes its marketplace.")
    return plugin
