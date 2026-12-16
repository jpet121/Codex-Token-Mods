# Install Token Mods on Windows or Linux

## Prepare

Use Python 3.10 or later and a signed-in Codex CLI with plugin and hook support.
Check `py -3 --version` and `codex --version` in PowerShell.
Start `codex` and sign in if needed.
Find installers at [Codex CLI](https://developers.openai.com/codex/cli/) and [Python for Windows](https://www.python.org/downloads/windows/).

1. Check out `main` or extract the current source archive; open PowerShell beside `install.py`.
2. Run `py -3 install.py`.
   Allow dependency downloads into the private runtime and the optional `tokenmods` launcher addition to your user PATH.
3. Review nine `token-mods@local-token-tools` hooks in **Settings → Hooks** or `/hooks`.
   Review changed hook content again when requested.
4. Start a fresh Codex chat in a project folder; ask **“Token Mods, status.”**
   Prefix the request with `$token-tools` if Codex needs help selecting the skill.

## Use across projects

### Install on Linux

Install a native Linux Codex CLI; a Windows installation does not supply the Linux runtime.
Use Python 3.10 or later with venv support; install `python3-venv` on Ubuntu/Debian when needed.
Download and extract the Linux archive from [the latest release](https://github.com/jpet121/Codex-Token-Mods/releases/latest).
Run these commands inside the extracted folder:

```bash
bash install-linux.sh
export PATH="$HOME/.local/bin:$PATH"
tokenmods --json --everywhere
```

Sign in to Codex within Linux and review the registered hooks through that host.
Start a fresh Codex session in your Linux project and ask “Token Mods, status.”

Keep Windows and Linux installations and Codex homes separate, including when using WSL.
Install `python3-tk` separately if you want the optional graphical panel.

### Use the installed controls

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

## Upgrade and recover

Run `py -3 install.py` again from the new checkout.
Leave plugin settings unchanged during installation and recovery; preserve an interrupted installation's journal.
Keep the registered marketplace root, including a legacy installation at `%LOCALAPPDATA%\CodexTokenMods\marketplace`.
Create each source version and private runtime directly beneath `marketplace/versions/<identity>`.
Preserve prior sources, runtimes, host caches, chat records, plugin choices, and unrelated Codex settings.
Review changed hooks through Codex; start a fresh chat to load the selected build.

Inspect `marketplace/installation-journal.json` after an interrupted activation.
Run `py -3 install.py --recover` with the same destination to restore the prior owned selection.
Expect recovery to stop if another writer changed the owned manifest or plugin entry.
Preserve conflicting files and inspect the journal before retrying.
Use `--destination <marketplace>` for an isolated install, `--no-path` to leave PATH alone.
Use `--stdlib-only` to skip the private image/PDF dependencies; supply those packages separately when needed.
Retain incomplete staging directories for diagnosis; retry into a fresh version directory.

## Recover exact evidence

Request Input Router `full` or `range` for a saved-original path.
Check `integrity.status`: `verified` compares the whole file with its size and SHA-256 sidecar.
Treat `unrecorded` legacy files as readable without historical integrity proof.
Preserve altered files after an integrity error; retrieve the original source again.
Expect partial UTF-8 ranges to include exact base64 bytes alongside replacement-character text.
Keep captured prompts, replies, connector content, and handoff files private; they can contain sensitive material.

## Remove

Run `py -3 install.py --uninstall` to unregister the plugin and remove its owned interface and PATH entry.
Retain core source, runtimes, backups, and captured chats.
Run `py -3 easy-start/install.py --uninstall` to remove only the easy interface.

[Project overview](README.md) · [Verification and tested versions](VERIFICATION.md)
