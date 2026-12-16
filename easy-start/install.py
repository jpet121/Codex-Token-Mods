"""Install the easy interface beside Token Mods; preserve existing plugin files and trust."""

from contextlib import suppress
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

SOURCE = Path(__file__).resolve().parent


def user_path(value=None):
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        if value is not None:
            winreg.SetValueEx(key, "Path", 0, kind, value)
    return current


def path_key(value, expand=True):
    value = os.path.expandvars(value) if expand else value
    return os.path.normcase(os.path.normpath(value))


def install_paths(a, dest):
    skill_homes = (
        a.skills_home,
        Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "skills",
    )
    skills = next(filter(None, skill_homes)).resolve()
    skill = skills / "token-tools"
    bin_dir = (
        dest.parent / "bin"
        if os.name == "nt" or a.destination
        else Path.home() / ".local/bin"
    )
    launcher = bin_dir / {"nt": "tokenmods.cmd", "posix": "tokenmods"}[os.name]
    roots = (a.marketplace, dest.parent / "marketplace")
    marketplace = next(filter(None, roots)).resolve()
    core = marketplace / "plugins/token-mods"
    manifest = marketplace / ".agents/plugins/marketplace.json"
    if manifest.exists():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        item = next(x for x in data["plugins"] if x["name"] == "token-mods")
        source = item["source"]
        relative = source["path"] if isinstance(source, dict) else source
        core = (marketplace / relative).resolve()
        if not core.is_relative_to(marketplace.resolve()):
            raise SystemExit("Plugin source escapes this marketplace.")

    return SimpleNamespace(
        a=a,
        dest=dest,
        skill=skill,
        bin_dir=bin_dir,
        launcher=launcher,
        marketplace=marketplace,
        core=core,
        state=dest / "installation.json",
    )


def installation_record(c):
    if os.name == "nt" and c.dest.name != "easy-start":
        raise SystemExit(
            "Choose an installation directory named easy-start so the portable launcher can find it."
        )
    if c.core in (c.dest, *c.dest.parents):
        raise SystemExit(
            "The easy interface must stay outside the existing hook plugin."
        )
    saved = (
        json.loads(c.state.read_text(encoding="utf-8")) if c.state.exists() else None
    )
    if not saved:
        return {}
    if saved.get("owner") != "token-mods-easy-start":
        raise SystemExit("This destination belongs to something else.")
    if set(saved["files"]) != {
        str(c.dest / "tokenmods.py"),
        str(c.skill / "SKILL.md"),
        str(c.launcher),
    }:
        raise SystemExit(
            "The installation record does not match these owned destinations."
        )
    return saved


def publish_interface(c, saved):
    if not saved:
        for target, label in (
            (c.dest / "tokenmods.py", "interface file"),
            (c.skill, "token-tools skill"),
            (c.launcher, "tokenmods launcher"),
        ):
            if target.exists():
                raise SystemExit(
                    "An existing " + label + " is present; refusing to replace it."
                )
    c.dest.mkdir(parents=True, exist_ok=True)
    c.skill.mkdir(parents=True, exist_ok=True)
    c.bin_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for source, target in (
        (SOURCE / "tokenmods.py", c.dest / "tokenmods.py"),
        (SOURCE / "skill/SKILL.md", c.skill / "SKILL.md"),
    ):
        if (
            target.exists()
            and saved
            and hashlib.sha256(target.read_bytes()).hexdigest()
            != saved["files"].get(str(target))
        ):
            backup = c.dest / (
                target.name
                + ".before-"
                + hashlib.sha256(target.read_bytes()).hexdigest()[:10]
            )
            shutil.copy2(target, backup)
        shutil.copy2(source, target)
        files[str(target)] = hashlib.sha256(target.read_bytes()).hexdigest()
    return files


def update_path(c, added=False, remove=False):
    if os.name != "nt" or c.a.no_path:
        return added
    current = user_path()
    normalized = path_key(str(c.bin_dir), expand=False)
    if remove:
        parts = filter(
            lambda part: not part or path_key(part) != normalized,
            current.split(";"),
        )
        user_path(";".join(parts))
        return added
    if normalized in map(path_key, filter(None, current.split(";"))):
        return added
    user_path(
        current
        + (";" if current and not current.endswith(";") else "")
        + str(c.bin_dir)
    )
    added = True
    try:
        import ctypes

        result = ctypes.c_size_t()
        ctypes.windll.user32.SendMessageTimeoutW(
            0xFFFF, 0x1A, 0, "Environment", 2, 1000, ctypes.byref(result)
        )
    except (AttributeError, OSError):
        pass
    return added


def write_launcher(c, saved):
    target = c.launcher
    if (
        target.exists()
        and saved
        and hashlib.sha256(target.read_bytes()).hexdigest()
        != saved["files"].get(str(target))
    ):
        backup = c.dest / (
            target.name + ".before-" + hashlib.sha256(target.read_bytes()).hexdigest()[:10]
        )
        shutil.copy2(target, backup)
    interpreter = sys.executable
    runtime_config = c.core / ".mcp.json"
    if runtime_config.exists():
        interpreter = json.loads(runtime_config.read_text(encoding="utf-8"))[
            "mcpServers"
        ]["token_mods"]["command"]
    if os.name == "nt":
        command = '@echo off\r\nrem token-mods-easy-start\r\nsetlocal\r\nset "PYTHONUTF8=1"\r\n'
        command += 'set "TOKEN_MODS_MARKETPLACE_DIR=' + str(c.marketplace) + '"\r\n'
        command += '"' + interpreter + '" "%~dp0..\\easy-start\\tokenmods.py" %*\r\n'
        c.launcher.write_text(command, encoding="utf-8", newline="")
    else:
        import shlex

        command = (
            "#!/bin/sh\nexport TOKEN_MODS_MARKETPLACE_DIR="
            + shlex.quote(str(c.marketplace))
            + "\nexec "
            + shlex.quote(interpreter)
            + " "
            + shlex.quote(str(c.dest / "tokenmods.py"))
            + ' "$@"\n'
        )
        c.launcher.write_text(command, encoding="utf-8")
        c.launcher.chmod(0o755)
    return hashlib.sha256(c.launcher.read_bytes()).hexdigest()


def parse_install_options(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--uninstall", action="store_true")
    p.add_argument("--destination", type=Path)
    p.add_argument(
        "--marketplace",
        type=Path,
        help="Use this registered marketplace root for the launcher.",
    )
    p.add_argument("--skills-home", type=Path)
    p.add_argument(
        "--no-path",
        action="store_true",
        help="Install the launcher without adding its folder to user PATH.",
    )
    a = p.parse_args(argv)
    base = {
        "nt": Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local/share")) / "CodexTokenMods",
        "posix": Path.home() / ".local/share/codex-token-mods",
    }[os.name]
    destinations = (a.destination, base / "easy-start")
    dest = next(filter(None, destinations)).resolve()
    c = install_paths(a, dest)
    if not a.uninstall and not (c.core / "tools_api.py").is_file() and not a.destination:
        raise SystemExit("Install the main Codex Token Mods package first.")
    return c


def main(argv=None):
    c = parse_install_options(argv)
    saved = installation_record(c)
    if c.a.uninstall:
        if not saved:
            raise SystemExit("No owned easy-interface installation found here.")
        for file, digest in saved["files"].items():
            target = Path(file)
            if (
                target.is_file()
                and hashlib.sha256(target.read_bytes()).hexdigest() == digest
            ):
                target.unlink()
        if saved.get("path_added"):
            update_path(c, True, remove=True)
        c.state.unlink()
        for folder in (c.skill, c.bin_dir, c.dest):
            with suppress(OSError):
                folder.rmdir()
        print(
            "Removed the easy interface. Token Mods, hooks and recorded chats remain installed."
        )
        return
    files = publish_interface(c, saved)
    files[str(c.launcher)] = write_launcher(c, saved)
    added = update_path(c, bool(saved.get("path_added")))
    c.state.write_text(
        json.dumps(
            dict(owner="token-mods-easy-start", files=files, path_added=added), indent=2
        ),
        encoding="utf-8",
    )
    print(
        'Installed. Open a fresh Codex chat and ask normally: "Token Mods, give me a handoff."'
    )
    print(
        "In a new terminal: tokenmods | tokenmods handoff | tokenmods full | tokenmods pause | tokenmods resume"
    )
    print("Existing hook commands and approval/sandbox settings were not changed.")


if __name__ == "__main__":
    main()
