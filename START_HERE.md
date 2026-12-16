# Install Codex Token Mods v1.2.0

Install the same nine helpers on Windows or Linux through [the stable v1.2.0 release](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.2.0).
Use Python 3.10 or later with venv support and an installed, signed-in native Codex CLI.
Find Codex setup instructions at [the official CLI guide](https://developers.openai.com/codex/cli/).

## Windows

1. Download the [Windows installer ZIP](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/Codex-Token-Mods-1.2.0-Windows.zip) and [checksums](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/SHA256SUMS-release.txt).
2. Compare `Get-FileHash .\Codex-Token-Mods-1.2.0-Windows.zip -Algorithm SHA256` with the matching checksum entry.
3. Extract the ZIP and open its `Codex-Token-Mods-1.2.0` folder.
4. Run `Install-Windows.cmd`; allow the private runtime dependencies and optional user PATH addition.
5. Review changed hooks through Codex and start a fresh project chat.

Use `py -3 --version` and `codex --version` to check prerequisites.
Find Python at [Python for Windows](https://www.python.org/downloads/windows/) if needed.

## Linux

Install Codex within Linux; a Windows installation does not supply the Linux runtime or its sign-in.
Use `python3-venv` on Ubuntu/Debian if Python lacks venv support.
Download the [Linux installer tarball](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/Codex-Token-Mods-1.2.0-Linux.tar.gz) and [checksums](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/SHA256SUMS-release.txt).
Run these commands in the download folder:

```bash
sha256sum --check SHA256SUMS-release.txt --ignore-missing
tar -xzf Codex-Token-Mods-1.2.0-Linux.tar.gz
cd Codex-Token-Mods-1.2.0
bash install-linux.sh
export PATH="$HOME/.local/bin:$PATH"
tokenmods --json --everywhere
```

Review changed hooks through your Linux Codex host, then start a fresh project chat.
Keep Windows and Linux installations and Codex homes separate, including when using WSL.
Install `python3-tk` separately if you want the optional graphical panel.

## Use across projects

Ask **“Token Mods, status.”** in a fresh Codex chat; select `$token-tools` if needed.
Run terminal commands in your project folder; select a chat by topic when several captured chats share that folder.

| Command | Result |
| --- | --- |
| `tokenmods` | Show chat status, enabled helpers, and available usage counts. |
| `tokenmods handoff` | Save a continuation draft; review it before sharing. |
| `tokenmods full` | Keep the next eligible read in full. |
| `tokenmods pause` / `tokenmods resume` | Pause or restore chat choices; add `--everywhere` for global changes. |
| `tokenmods panel` | Open the optional graphical settings panel. |

Use ordinary local tools without a separate API key.
Expect requested workers to consume your Codex account usage; automatic paid notes remain off unless enabled.
Keep the default 90-second worker timeout and 12-call session budget unless explicitly changed.
Configure Firecrawl separately for its optional fallback; use separate text recognition for scanned PDFs.

## Default locations

| Item | Windows | Linux |
| --- | --- | --- |
| Marketplace | `%LOCALAPPDATA%\CodexTokenMods\marketplace` | `~/.local/share/codex-token-mods/marketplace` |
| Launcher | `%LOCALAPPDATA%\CodexTokenMods\bin\tokenmods.cmd` | `~/.local/bin/tokenmods` |
| Captured records | `%USERPROFILE%\.codex-token-mods` | `~/.codex-token-mods` |

Keep captured prompts, replies, originals, and handoffs private.

## Upgrade, recover, and remove

Run the new platform installer again to upgrade; retain the registered marketplace root and previous versions.
Leave Token Mods plugin settings unchanged during installation and recovery.
Inspect `marketplace/installation-journal.json` after interruption; preserve conflicting files before retrying.

| Action | Windows | Linux |
| --- | --- | --- |
| Install or upgrade | `Install-Windows.cmd` | `bash install-linux.sh` |
| Recover | `Install-Windows.cmd --recover` | `bash install-linux.sh --recover` |
| Remove owned registration/interface | `Install-Windows.cmd --uninstall` | `bash install-linux.sh --uninstall` |

Preserve prior sources, runtimes, host caches, chat records, plugin choices, and unrelated Codex settings.
Expect recovery to stop when another writer changes the owned manifest or plugin entry.
Use `--destination <marketplace>` for an isolated installation and `--no-path` to leave PATH alone.
Use `--stdlib-only` to skip private image/PDF dependencies; supply those packages separately when needed.
Retain incomplete staging folders for diagnosis; retry into a fresh version folder.

## Recover exact evidence

Request Input Router `full` or `range` for a saved-original path.
Check `integrity.status`; `verified` compares the complete file against its size and SHA-256 sidecar.
Treat `unrecorded` legacy files as readable without historical integrity proof.
Preserve altered files after an integrity error; retrieve the original source again.
Expect partial UTF-8 ranges to include exact base64 bytes alongside replacement-character text.

[Project overview](README.md) · [Published verification](VERIFICATION.md#published-v120-results)
