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
from install_state import (
    PLUGIN_ID,
    installation_lock,
    atomic_write,
    current_plugin,
    digest,
    guarded_plugin,
    selected_plugin,
    read_json,
)

MARKETPLACE = Path(".agents/plugins/marketplace.json")


def source_files(root):
    files = [
        p
        for p in (root / "plugins").rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix != ".pyc"
        and p.name != ".mcp.json"
        and p.as_posix().split("/")[-2:] != ["hooks", "hooks.json"]
    ]
    return sorted(
        files
        + [
            root / p
            for p in (
                ".agents/plugins/marketplace.json",
                "requirements.txt",
                "setup_port.py",
                "deployment.py",
                "install_state.py",
                "THIRD_PARTY_NOTICES.md",
                "UPSTREAM_MODEL_ROUTER_LICENSE.txt",
            )
        ]
    )


def identity(root, stdlib_only):
    content = hashlib.sha256(str(stdlib_only).encode())
    for path in source_files(root):
        content.update(path.relative_to(root).as_posix().encode())
        content.update(path.read_bytes())
    return content.hexdigest()[:16]


def validate_runtime(version, interpreter, stdlib_only, create=False):
    if create and not stdlib_only:
        runtime = version / "runtime"
        venv.EnvBuilder(with_pip=True).create(runtime)
        interpreter = runtime / (
            "Scripts/python.exe" if os.name == "nt" else "bin/python"
        )
        subprocess.run(
            [
                str(interpreter),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "-r",
                str(version / "requirements.txt"),
            ],
            check=True,
            timeout=180,
        )
    if create:
        from setup_port import prepare

        prepare(version, str(interpreter), "1.2.0-build.g" + version.name)
    probe = "import sys; sys.path.insert(0,sys.argv[1]); import tools_api"
    if not stdlib_only:
        probe += "; import PIL, pypdf"
    subprocess.run(
        [str(interpreter), "-B", "-c", probe, str(version / "plugins/token-mods")],
        check=True,
        timeout=30,
    )
    return interpreter


def build_version(root, version, stdlib_only, key):
    if version.exists():
        print("Retained incomplete staging at " + str(version))
        version = version.with_name(key + "-attempt." + uuid.uuid4().hex[:8])
    version.mkdir(parents=True)
    for path in source_files(root):
        target = version / path.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    interpreter = validate_runtime(version, Path(sys.executable), stdlib_only, create=True)
    files = {
        p.relative_to(version).as_posix(): digest(p)
        for p in version.rglob("*")
        if p.is_file() and "runtime" not in p.relative_to(version).parts
    }
    atomic_write(
        version / "complete.json",
        dict(
            identity=key,
            interpreter=str(interpreter),
            stdlib_only=stdlib_only,
            files=files,
        ),
    )
    return version


def stage(root, destination, stdlib_only):
    key = identity(root, stdlib_only)
    version = destination / "versions" / key
    if (destination / MARKETPLACE).exists():
        active = selected_plugin(destination).parents[1]
        marker = active / "complete.json"
        if marker.exists() and read_json(marker).get("identity") == key:
            version = active
    ready = version / "complete.json"
    if not ready.exists():
        return build_version(root, version, stdlib_only, key)
    record = read_json(ready)
    if any(digest(version / name) != value for name, value in record["files"].items()):
        raise ValueError(
            "Staged version changed; preserve it and inspect before retrying."
        )
    validate_runtime(version, record["interpreter"], stdlib_only)
    return version


def registered_root(cli):
    result = cli("plugin", "marketplace", "list", "--json")
    return next(
        (
            Path(x["root"]).resolve()
            for x in result["marketplaces"]
            if x["name"] == "local-token-tools"
        ),
        None,
    )


def save_journal(destination, record, phase):
    record["phase"] = phase
    atomic_write(destination / "installation-journal.json", record)


def restore_registration(destination, record, cli, previous):
    if previous:
        atomic_write(
            destination / MARKETPLACE,
            base64.b64decode(record["previous_manifest_bytes"]),
        )
        cli("plugin", "add", PLUGIN_ID, "--json")
        guarded_plugin(
            dict(record["previous_plugin"] or {}, enabled=True),
            record["previous_plugin"],
        )
        return
    current = current_plugin()
    if current != record["previous_plugin"]:
        guarded_plugin(current, record["previous_plugin"])
    if record.get("marketplace_added") and registered_root(cli) is not None:
        if registered_root(cli) != destination:
            raise ValueError(
                "Marketplace registration changed; automatic removal stopped."
            )
        cli("plugin", "marketplace", "remove", "local-token-tools")
    manifest = destination / MARKETPLACE
    if record["previous_manifest"] is None:
        manifest.unlink()
    else:
        atomic_write(manifest, base64.b64decode(record["previous_manifest_bytes"]))


def compensate(destination, record, cli):
    if record["phase"] in ("preparing", "preparation-failed", "preparation-conflict"):
        save_journal(destination, record, "rolled-back")
        return
    present = digest(destination / MARKETPLACE)
    if (present, record["phase"]) == (record["previous_manifest_sha256"], "prepared"):
        save_journal(destination, record, "rolled-back")
        return
    if present != record["candidate_manifest_sha256"]:
        raise ValueError(
            "Owned manifest changed; automatic recovery stopped without replacing it."
        )
    expected = record.get("expected_plugin", record["previous_plugin"])
    if current_plugin() not in (expected, record["previous_plugin"]):
        raise ValueError(
            "Plugin settings changed after activation; preserve both versions and review recovery."
        )
    registration = registered_root(cli)
    previous = record.get(
        "previous_registration",
        str(destination) if record["previous_manifest"] else None,
    )
    if registration not in ((destination,) if previous else (None, destination)):
        raise ValueError(
            "Marketplace registration changed; automatic recovery stopped before replacing files."
        )
    restore_registration(destination, record, cli, previous)
    save_journal(destination, record, "rolled-back")


def save_preparation(root, destination, stdlib_only, prior_source, record):
    runtime = None
    if prior_source is not None:
        runtime_path = prior_source / ".mcp.json"
        runtime = read_json(runtime_path) if runtime_path.exists() else None
    record.update(
        previous_manifest_bytes=base64.b64encode((destination / MARKETPLACE).read_bytes()).decode()
        if record["previous_manifest"]
        else None,
        previous_runtime=runtime,
        planned_identity=identity(root, stdlib_only),
    )
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    cache = home / "plugins/cache/local-token-tools/token-mods"
    versions = []
    if cache.exists():
        for path in cache.iterdir():
            if path.is_dir():
                versions.append(dict(
                    path=str(path),
                    manifest_sha256=digest(path / ".codex-plugin/plugin.json"),
                ))
    record["previous_cache_versions"] = versions
    save_journal(destination, record, "preparing")
    return record


def prepare_candidate(root, destination, stdlib_only, registered, cli):
    manifest = destination / MARKETPLACE
    previous = read_json(manifest, None)
    prior_source = selected_plugin(destination) if previous else None
    old_state = current_plugin(details=True)
    old_plugin = old_state["entry"]
    record = dict(
        owner="codex-token-mods",
        previous_manifest=previous,
        previous_plugin=old_plugin,
        previous_manifest_sha256=digest(manifest),
        previous_registration=str(registered) if registered else None,
        previous_source=str(prior_source) if prior_source else None,
        previous_host_inventory=cli("plugin", "list", "--json"),
        marketplace_added=False,
    )
    record["previous_user_layer_version"] = old_state["version"]
    record["previous_config_file"] = old_state["file"]
    record = save_preparation(root, destination, stdlib_only, prior_source, record)
    manifest = destination / MARKETPLACE
    try:
        candidate = stage(root, destination, stdlib_only)
    except Exception as error:
        record["preparation_error"] = str(error)
        save_journal(destination, record, "preparation-failed")
        raise
    if (
        digest(manifest) != record["previous_manifest_sha256"]
        or current_plugin() != record["previous_plugin"]
        or registered_root(cli) != registered
    ):
        save_journal(destination, record, "preparation-conflict")
        raise ValueError(
            "Owned manifest or plugin settings changed during preparation; selection was not changed. Inspect journal and recover."
        )
    return candidate, record


def selected_manifest(destination, candidate, registered, record, cli):
    version = read_json((candidate / "plugins/token-mods/.codex-plugin/plugin.json"))[
        "version"
    ]
    installed = cli("plugin", "list", "--json")["installed"]
    if (
        registered == destination
        and record["previous_manifest"]
        and selected_plugin(destination) == candidate / "plugins/token-mods"
        and any(
            p["pluginId"] == PLUGIN_ID and p["version"] == version and p["installed"]
            for p in installed
        )
    ):
        record["candidate"] = str(candidate)
        save_journal(destination, record, "complete")
        print("Already selected immutable source at " + str(candidate))
        return None
    selected = read_json(candidate / MARKETPLACE)
    source = (candidate / "plugins/token-mods").relative_to(destination).as_posix()
    selected["plugins"][0]["source"] = dict(source="local", path="./" + source)
    record["candidate"] = str(candidate)
    encoded = json.dumps(selected, ensure_ascii=False, indent=2).encode("utf-8")
    record["candidate_manifest_sha256"] = hashlib.sha256(encoded).hexdigest()
    save_journal(destination, record, "prepared")
    return selected


def activation_context(destination, recover, cli):
    journal = destination / "installation-journal.json"
    record = read_json(journal) if journal.exists() else None
    if recover:
        if not record or record["phase"] in ("complete", "rolled-back"):
            raise ValueError("No interrupted activation requires recovery.")
        compensate(destination, record, cli)
        return dict(recovered=True, registration=None)
    if record and record["phase"] not in (
        "complete",
        "rolled-back",
        "preparation-failed",
    ):
        raise ValueError(
            f"Inspect {journal}; run --recover with this destination before retrying."
        )
    registered = registered_root(cli)
    if registered not in (None, destination):
        raise ValueError(
            "This marketplace name is registered elsewhere; preserve it and choose the registered root."
        )
    return dict(
        recovered=False,
        registration=registered,
    )


def install(root, destination, stdlib_only=False, recover=False):
    from setup_port import cli

    print("Leave Token Mods plugin settings unchanged until installation finishes.")
    destination = destination.resolve()
    if destination == root or destination.is_relative_to(root):
        raise ValueError("Choose an installation outside the source checkout.")
    destination.mkdir(parents=True, exist_ok=True)
    with installation_lock(destination, recover):
        context = activation_context(destination, recover, cli)
        if context["recovered"]:
            return
        registered = context["registration"]
        candidate, record = prepare_candidate(
            root, destination, stdlib_only, registered, cli
        )
        selected = selected_manifest(destination, candidate, registered, record, cli)
        if selected is None:
            return
        manifest = destination / MARKETPLACE
        if digest(manifest) != record["previous_manifest_sha256"]:
            raise ValueError("Marketplace manifest changed before activation.")
        atomic_write(manifest, selected)
        save_journal(destination, record, "manifest-selected")
        activate(destination, record, registered, cli)


def activate(destination, record, registered, cli):
    try:
        record["marketplace_added"] = registered is None
        save_journal(destination, record, "registering-marketplace")
        cli("plugin", "marketplace", "add", str(destination), "--json")
        if current_plugin() != record["previous_plugin"]:
            raise ValueError(
                "Owned plugin settings changed before host registration; review recovery journal."
            )
        record["expected_plugin"] = dict(record["previous_plugin"] or {}, enabled=True)
        save_journal(destination, record, "registering-plugin")
        cli("plugin", "add", PLUGIN_ID, "--json")
        if current_plugin() != record["expected_plugin"]:
            raise ValueError(
                "Plugin state changed during installation; inspect recovery journal."
            )
        if record["previous_plugin"] is not None:
            guarded_plugin(record["expected_plugin"], record["previous_plugin"])
            record["expected_plugin"] = record["previous_plugin"]
        save_journal(destination, record, "complete")
        print("Installed immutable source at " + record["candidate"])
        print(
            "Start a fresh session and review changed hooks normally; previous versions and records remain."
        )
    except Exception as error:
        failure = error
    else:
        return
    try:
        compensate(destination, record, cli)
    except Exception as recovery:
        save_journal(destination, record, "recovery-required")
        raise RuntimeError(
            f"{failure}; scoped recovery stopped: {recovery}. Inspect {destination / 'installation-journal.json'}"
        ) from failure
    raise failure
