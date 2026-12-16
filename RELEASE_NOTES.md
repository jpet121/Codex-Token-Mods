# Codex Token Mods 1.2.0 — Windows and Linux

Install the same nine Codex context helpers on Windows or Linux.
Keep saved originals, integrity checks, bounded workers, handoffs, and reversible chat/global controls.

## Windows

Download `Codex-Token-Mods-1.2.0-Windows.zip` and `SHA256SUMS-release.txt`.
Verify the ZIP hash, extract it, and run `Install-Windows.cmd`.
Use Python 3.10 or later and an installed, signed-in Windows Codex CLI.
Review changed hooks in Codex and start a fresh chat.

## Linux

Download `Codex-Token-Mods-1.2.0-Linux.tar.gz` and `SHA256SUMS-release.txt`.
Verify the archive hash, then run:

```bash
tar -xzf Codex-Token-Mods-1.2.0-Linux.tar.gz
cd Codex-Token-Mods-1.2.0
bash install-linux.sh
export PATH="$HOME/.local/bin:$PATH"
```

Use Python 3.10 or later with venv support and an installed, signed-in Linux Codex CLI.
Use `python3-venv` on Ubuntu/Debian when the standard venv module is unavailable.
Install `python3-tk` separately if you want the optional graphical panel.
Start a fresh Codex session; review and enable the supplied hooks through the host.

## Verify and recover

Run `tokenmods --json --everywhere` to inspect global status without making a model call.
Ask Codex **“Token Mods, status.”** or select `$token-tools` in a fresh project chat.
Use the installed private image/PDF runtime; keep manual model, effort, approval, and sandbox controls.
Retain prior installed versions and the recovery journal.
Run the platform installer with `--recover` after inspecting an interrupted installation.
Run it with `--uninstall` to remove the owned registration and terminal interface.

Inspect `verification-draft-Windows.json` and `verification-draft-Linux.json` for all 70 preserved tests and native integration checks.
Inspect `verification-public-Windows.json` and `verification-public-Linux.json` for fresh anonymous download/install results.
Require both platforms to pass before promoting this release from prerelease to stable.
Keep all seven original test files unchanged; make no paid model turns during verification.
Treat account sign-in, interactive hook trust, and paid research/model acceptance as user-owned steps.

Read [the installation guide](https://github.com/jpet121/Codex-Token-Mods/blob/main/START_HERE.md) for upgrades, paths, and removal.
