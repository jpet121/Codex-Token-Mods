"""Install, upgrade or unregister this plugin without replacing unrelated Codex config."""

import argparse
import base64
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT / "plugins/token-mods"


EVENTS = (
    "SessionStart",
    "UserPromptSubmit",
    "PostModelRequest",
    "Stop",
    "PreToolUse",
    "PostToolUse",
    "PreCompact",
    "PostCompact",
    "Interrupt",
)


def prepare(root=ROOT, interpreter=None, version="1.2.0"):
    plugin = root / "plugins/token-mods"
    interpreter = interpreter or sys.executable
    argv = [str(interpreter), str(plugin / "mods.py"), "hook"]
    if os.name == "nt":
        code = (
            "[Console]::InputEncoding=[Text.UTF8Encoding]::new($false); [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); & "
            + " ".join("'" + s.replace("'", "''") + "'" for s in argv)
        )
        command = (
            "powershell.exe -NoProfile -NonInteractive -EncodedCommand "
            + base64.b64encode(code.encode("utf-16-le")).decode()
        )
    else:
        command = shlex.join(argv)
    hooks = {
        e: [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": command,
                        "timeout": 3 if e == "Interrupt" else 10,
                    }
                ]
            }
        ]
        for e in EVENTS
    }
    hooks["PreToolUse"][0]["matcher"] = (
        "^(Agent|spawn_agent|collaboration.spawn_agent|mcp__chrome[-_]devtools__take_screenshot)$"
    )
    hooks["PostToolUse"][0]["hooks"][0]["timeout"] = 45
    (plugin / "hooks").mkdir(exist_ok=True)
    (plugin / "hooks/hooks.json").write_text(
        json.dumps({"hooks": hooks}, indent=2), encoding="utf-8"
    )
    write_protocols(plugin, interpreter, version)


def write_protocols(plugin, interpreter, version):
    manifest = json.loads(
        (plugin / ".codex-plugin/plugin.json").read_text(encoding="utf-8")
    )
    manifest["version"] = version
    (plugin / ".codex-plugin/plugin.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    mcp = {
        "mcpServers": {
            "token_mods": {
                "command": str(interpreter),
                "args": [str(plugin / "server.py")],
                "env": {"PYTHONUTF8": "1"},
                "env_vars": [
                    "TOKEN_MODS_DIR",
                    "TOKEN_MODS_CODEX",
                    "TOKEN_MODS_WORKER",
                    "CODEX_FLOW_MODEL_QUICK",
                    "CODEX_FLOW_MODEL_STANDARD",
                    "CODEX_FLOW_MODEL_DEEP",
                ],
                "startup_timeout_sec": 10,
                "tool_timeout_sec": 330,
            }
        }
    }
    (plugin / ".mcp.json").write_text(json.dumps(mcp, indent=2), encoding="utf-8")


def cli(*args):
    exe = shutil.which(os.environ.get("TOKEN_MODS_CODEX", "codex"))
    if not exe:
        raise SystemExit(
            "Codex CLI was not found. Set TOKEN_MODS_CODEX or add it to PATH."
        )
    result = subprocess.run(
        [exe, *args], capture_output=True, text=True, encoding="utf-8", timeout=90
    )
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout)[-3000:])
    print(result.stdout.strip())
    return json.loads(result.stdout) if result.stdout.strip().startswith("{") else None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare-only", action="store_true")
    p.add_argument("--uninstall", action="store_true")
    p.add_argument(
        "--recover", action="store_true",
        help="Inspect and compensate an interrupted owned activation.",
    )
    p.add_argument("--destination", type=Path)
    p.add_argument(
        "--stdlib-only",
        action="store_true",
        help="Skip the private image/PDF runtime; those optional actions need their packages installed separately.",
    )
    a = p.parse_args()
    if a.prepare_only:
        prepare()
        return
    from deployment import install, registered_root

    dest = (
        a.destination
        or (
            Path(os.environ["LOCALAPPDATA"]) / "CodexTokenMods/marketplace"
            if os.name == "nt"
            else Path.home() / ".local/share/codex-token-mods/marketplace"
        )
    ).resolve()
    if a.uninstall:
        if registered_root(cli) != dest:
            raise ValueError(
                "This destination is not the registered owned marketplace."
            )
        cli("plugin", "remove", "token-mods@local-token-tools")
        cli("plugin", "marketplace", "remove", "local-token-tools")
        print(
            "Unregistered Token Mods. Source, runtimes, backups and captured records retained."
        )
        return
    install(ROOT, dest, a.stdlib_only, a.recover)


if __name__ == "__main__":
    main()
