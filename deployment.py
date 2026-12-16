"""Stage immutable versions and compensate only owned installation changes."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import venv
import uuid
from install_state import (PLUGIN_ID, acquire_lock, atomic_write, current_plugin,
                           digest, guarded_plugin, selected_plugin)

MARKETPLACE = Path(".agents/plugins/marketplace.json")


def source_files(root):
    files = [p for p in (root / "plugins").rglob("*") if p.is_file()
             and "__pycache__" not in p.parts and p.suffix != ".pyc"
             and p.name != ".mcp.json" and p.as_posix().split("/")[-2:] != ["hooks", "hooks.json"]]
    return sorted(files + [root / p for p in (
        ".agents/plugins/marketplace.json", "requirements.txt",
        "setup_port.py", "deployment.py", "install_state.py",
        "THIRD_PARTY_NOTICES.md", "UPSTREAM_MODEL_ROUTER_LICENSE.txt")])


def identity(root, stdlib_only):
    content = hashlib.sha256(str(stdlib_only).encode())
    for path in source_files(root):
        content.update(path.relative_to(root).as_posix().encode())
        content.update(path.read_bytes())
    return content.hexdigest()[:16]


def stage(root, destination, stdlib_only):
    from setup_port import prepare
    probe = "import sys; sys.path.insert(0,sys.argv[1]); import tools_api"
    if not stdlib_only: probe += "; import PIL, pypdf"
    key = identity(root, stdlib_only)
    version = destination / "versions" / key
    manifest = destination / MARKETPLACE
    if manifest.exists():
        active = selected_plugin(destination).parents[1]
        marker = active / "complete.json"
        if marker.exists() and json.loads(marker.read_text(encoding="utf-8")).get("identity") == key:
            version = active
    ready = version / "complete.json"
    if ready.exists():
        record = json.loads(ready.read_text(encoding="utf-8"))
        if any(digest(version / name) != value for name, value in record["files"].items()):
            raise ValueError("Staged version changed; preserve it and inspect before retrying.")
        subprocess.run([record['interpreter'], '-B', '-c', probe,
                        str(version / 'plugins/token-mods')], check=True, timeout=30)
        return version
    if version.exists():
        print("Retained incomplete staging at " + str(version))
        version = version.with_name(key + "-attempt." + uuid.uuid4().hex[:8])
    version.mkdir(parents=True)
    for path in source_files(root):
        target = version / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    interpreter = Path(sys.executable)
    if not stdlib_only:
        runtime = version / "runtime"
        venv.EnvBuilder(with_pip=True).create(runtime)
        interpreter = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run([str(interpreter), "-m", "pip", "install", "--disable-pip-version-check",
                        "-r", str(version / "requirements.txt")], check=True, timeout=180)
    prepare(version, str(interpreter), "1.2.0-build.g" + version.name)
    subprocess.run([str(interpreter), "-B", "-c", probe,
                    str(version / "plugins/token-mods")], check=True, timeout=30)
    files = {p.relative_to(version).as_posix(): digest(p) for p in version.rglob("*")
             if p.is_file() and "runtime" not in p.relative_to(version).parts}
    atomic_write(ready, dict(identity=key, interpreter=str(interpreter), stdlib_only=stdlib_only, files=files))
    return version


def registered_root(cli):
    result = cli("plugin", "marketplace", "list", "--json")
    return next((Path(x["root"]).resolve() for x in result["marketplaces"]
                 if x["name"] == "local-token-tools"), None)


def save_journal(destination, record, phase):
    record["phase"] = phase
    atomic_write(destination / "installation-journal.json", record)


def compensate(destination, record, cli):
    manifest = destination / MARKETPLACE
    if record['phase'] in ('preparing', 'preparation-failed', 'preparation-conflict'):
        save_journal(destination, record, 'rolled-back')
        return
    present = digest(manifest)
    if present == record["previous_manifest_sha256"] and record["phase"] == "prepared":
        save_journal(destination, record, "rolled-back")
        return
    if present != record["candidate_manifest_sha256"]:
        raise ValueError("Owned manifest changed; automatic recovery stopped without replacing it.")
    expected = record.get("expected_plugin", record["previous_plugin"])
    if current_plugin() not in (expected, record["previous_plugin"]):
        raise ValueError("Plugin settings changed after activation; preserve both versions and review recovery.")
    registration = registered_root(cli)
    previous_registration = record.get('previous_registration', str(destination) if record['previous_manifest'] else None)
    if registration not in (None, destination) or previous_registration and registration != destination:
        raise ValueError('Marketplace registration changed; automatic recovery stopped before replacing files.')
    if previous_registration:
        atomic_write(manifest, base64.b64decode(record['previous_manifest_bytes']))
        cli("plugin", "add", PLUGIN_ID, "--json")
        selected = dict(record["previous_plugin"] or {}, enabled=True)
        guarded_plugin(selected, record["previous_plugin"])
    else:
        current = current_plugin()
        if current != record['previous_plugin']:
            guarded_plugin(current, record['previous_plugin'])
        if record.get("marketplace_added") and registered_root(cli) is not None:
            if registered_root(cli) != destination:
                raise ValueError("Marketplace registration changed; automatic removal stopped.")
            cli("plugin", "marketplace", "remove", "local-token-tools")
        if record['previous_manifest'] is None: manifest.unlink()
        else: atomic_write(manifest, base64.b64decode(record['previous_manifest_bytes']))
    save_journal(destination, record, "rolled-back")


def install(root, destination, stdlib_only=False, recover=False):
    from setup_port import cli
    destination = destination.resolve()
    if destination == root or destination.is_relative_to(root):
        raise ValueError("Choose an installation outside the source checkout.")
    destination.mkdir(parents=True, exist_ok=True)
    lock = acquire_lock(destination, recover)
    try:
        journal = destination / "installation-journal.json"
        record = json.loads(journal.read_text(encoding="utf-8")) if journal.exists() else None
        if recover:
            if not record or record["phase"] in ("complete", "rolled-back"):
                raise ValueError("No interrupted activation requires recovery.")
            compensate(destination, record, cli)
            return
        if record and record["phase"] not in ("complete", "rolled-back", 'preparation-failed'):
            raise ValueError(f"Inspect {journal}; run --recover with this destination before retrying.")
        registered = registered_root(cli)
        if registered is not None and registered != destination:
            raise ValueError("This marketplace name is registered elsewhere; preserve it and choose the registered root.")
        manifest = destination / MARKETPLACE
        previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else None
        if previous is not None:
            selected_plugin(destination)
        old_state = current_plugin(details=True)
        old_plugin = old_state['entry']
        record = dict(owner='codex-token-mods', previous_manifest=previous,
                      previous_plugin=old_plugin, previous_manifest_sha256=digest(manifest),
                      previous_registration=str(registered) if registered else None,
                      previous_source=str(selected_plugin(destination)) if previous else None,
                      previous_host_inventory=cli('plugin', 'list', '--json'), marketplace_added=False)
        prior_source = selected_plugin(destination) if previous else None
        prior_mcp = prior_source / '.mcp.json' if prior_source else None
        record.update(previous_manifest_bytes=base64.b64encode(manifest.read_bytes()).decode() if previous else None,
                      previous_user_layer_version=old_state['version'], previous_config_file=old_state['file'],
                      previous_runtime=json.loads(prior_mcp.read_text(encoding='utf-8')) if prior_mcp and prior_mcp.exists() else None,
                      planned_identity=identity(root, stdlib_only))
        home = Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))
        cache = home/'plugins/cache/local-token-tools/token-mods'
        record['previous_cache_versions'] = [dict(path=str(p), manifest_sha256=digest(p/'.codex-plugin/plugin.json'))
                                              for p in cache.iterdir() if p.is_dir()] if cache.exists() else []
        save_journal(destination, record, 'preparing')
        try:
            candidate = stage(root, destination, stdlib_only)
        except Exception as error:
            record['preparation_error'] = str(error)
            save_journal(destination, record, 'preparation-failed')
            raise
        if (digest(manifest) != record['previous_manifest_sha256'] or current_plugin() != old_plugin
                or registered_root(cli) != registered):
            save_journal(destination, record, 'preparation-conflict')
            raise ValueError('Owned manifest or plugin settings changed during preparation; selection was not changed. Inspect journal and recover.')
        version = json.loads((candidate / 'plugins/token-mods/.codex-plugin/plugin.json').read_text(encoding='utf-8'))['version']
        installed = cli('plugin', 'list', '--json')['installed']
        if (registered == destination and previous and selected_plugin(destination) == candidate / 'plugins/token-mods'
                and any(p['pluginId'] == PLUGIN_ID and p['version'] == version and p['installed'] for p in installed)):
            record['candidate'] = str(candidate)
            save_journal(destination, record, 'complete')
            print("Already selected immutable source at " + str(candidate))
            return
        selected = json.loads((candidate / MARKETPLACE).read_text(encoding="utf-8"))
        selected["plugins"][0]["source"] = dict(source="local", path="./" + (candidate / "plugins/token-mods").relative_to(destination).as_posix())
        record['candidate'] = str(candidate)
        encoded = json.dumps(selected, ensure_ascii=False, indent=2).encode("utf-8")
        record["candidate_manifest_sha256"] = hashlib.sha256(encoded).hexdigest()
        save_journal(destination, record, "prepared")
        if digest(manifest) != record["previous_manifest_sha256"]:
            raise ValueError("Marketplace manifest changed before activation.")
        atomic_write(manifest, selected)
        save_journal(destination, record, "manifest-selected")
        activate(destination, record, registered, cli)
    finally:
        lock.unlink()


def activate(destination, record, registered, cli):
    try:
        record["marketplace_added"] = registered is None
        save_journal(destination, record, "registering-marketplace")
        cli("plugin", "marketplace", "add", str(destination), "--json")
        record["marketplace_added"] = registered is None
        save_journal(destination, record, "registering-plugin")
        if current_plugin() != record['previous_plugin']:
            raise ValueError('Owned plugin settings changed before host registration; review recovery journal.')
        record["expected_plugin"] = dict(record["previous_plugin"] or {}, enabled=True)
        save_journal(destination, record, "registering-plugin")
        cli("plugin", "add", PLUGIN_ID, "--json")
        if current_plugin() != record["expected_plugin"]:
            raise ValueError("Plugin state changed during installation; inspect recovery journal.")
        if record["previous_plugin"] is not None:
            guarded_plugin(record["expected_plugin"], record["previous_plugin"])
            record["expected_plugin"] = record["previous_plugin"]
        save_journal(destination, record, "complete")
        print("Installed immutable source at " + record["candidate"])
        print("Start a fresh session and review changed hooks normally; previous versions and records remain.")
    except Exception as error:
        try:
            compensate(destination, record, cli)
        except Exception as recovery:
            save_journal(destination, record, "recovery-required")
            raise RuntimeError(f"{error}; scoped recovery stopped: {recovery}. Inspect {destination / 'installation-journal.json'}") from error
        raise

