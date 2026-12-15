# Install Token Mods on Windows

## Prepare

Use Python 3.10 or later and a signed-in Codex CLI with plugin and hook support.
Check `py -3 --version` and `codex --version` in PowerShell.
Start `codex` and sign in if needed.
Find installers at [Codex CLI](https://developers.openai.com/codex/cli/) and [Python for Windows](https://www.python.org/downloads/windows/).

1. Download the [Windows installer ZIP](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.1.0/Token-Mods-Windows-Team.zip).
2. Compare its SHA-256 with the [release page](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.1.0).
   Run `Get-FileHash .\Token-Mods-Windows-Team.zip -Algorithm SHA256`.
3. Extract the ZIP; open PowerShell in the folder containing `install.py`.
4. Run `py -3 install.py`.
   Allow dependency downloads into the private runtime and the optional `tokenmods` launcher addition to your user PATH.
5. Review nine `token-mods@local-token-tools` hooks in **Settings → Hooks** or `/hooks`.
   Review changed hook content again when requested.
6. Start a fresh Codex chat in a project folder; ask **“Token Mods, status.”**
   Prefix the request with `$token-tools` if Codex needs help selecting the skill.

## Use across projects

Open a new terminal to receive the PATH change.
Run commands in your project folder; select a chat by topic when several captured chats share that folder.

| Command | Result |
| --- | --- |
| `tokenmods` | Show chat status, enabled helpers, and available usage counts. |
| `tokenmods handoff` | Save a continuation draft; review it before sharing. |
| `tokenmods full` | Keep the next eligible read in full. |
| `tokenmods pause` / `tokenmods resume` | Pause or restore chat module choices; add `--everywhere` for global changes. |
| `tokenmods panel` | Open settings. |

Use ordinary local tools without a separate API key.
Expect requested workers to consume your Codex account usage.
Allow 90 seconds per worker and 12 calls per supplied session by default; count failed calls against that budget.
Configure Firecrawl separately when using that optional fallback.
Read PDF text layers; use separate visual inspection or text recognition for scans.

## Remove

Run `py -3 install.py --uninstall` from the extracted folder.
Unregister the plugin and remove owned easy-interface files and its PATH entry.
Retain core source, runtime, backups, and captured chat records on disk.
Run `py -3 easy-start/install.py --uninstall` to remove only the easy interface.

[Project overview](README.md) · [Verification and tested versions](VERIFICATION.md)
