# Token Mods for Codex

Keep useful context from large reads, recover exact sources, and carry work between Codex chats.
Use nine helpers for read controls, handoffs, observed usage, bounded research, independent workers, and local image previews.

![Codex Token Mods for Windows and Linux, with an illustrated console excerpt and source controls.](docs/images/social-preview.png)

## Install on Windows or Linux

Download the platform installer from [the latest release](https://github.com/jpet121/Codex-Token-Mods/releases/latest).
Extract the Windows ZIP and run `Install-Windows.cmd`.
Extract the Linux tar archive and run `bash install-linux.sh` inside your Linux distribution.
Use `~/.local/bin/tokenmods` on Linux; add `~/.local/bin` to PATH if your shell omits it.

Use Python 3.10 or later with venv support and a signed-in native Codex CLI.
Alternatively, install current source from `main` on Windows:

```powershell
git clone https://github.com/jpet121/Codex-Token-Mods.git
cd Codex-Token-Mods
py -3 install.py
```

On Linux, run `python3 install.py` instead; keep Windows and Linux installations and Codex homes separate.

Review the hook changes in Codex, then start a fresh chat in your project folder.
Ask **“Token Mods, status.”** or use `$token-tools` to select the control skill.
Follow the [installation guide](START_HERE.md) for platform prerequisites, upgrades, recovery, and removal.
Keep the older [v1.1.0 release](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.1.0) separate from the current source.

## Try three requests

| Ask Codex | Check the result |
| --- | --- |
| “Read this report for decisions and caveats.” | Inspect the extract; request full text or exact byte ranges when wording matters. |
| “Give me a handoff for this chat.” | Review captured requests, replies, tool evidence, and workspace references before continuing. |
| “Show token usage for this chat.” | Inspect observed input, cached-input, and output counts; keep estimates separate. |

Run `tokenmods`, `tokenmods handoff`, `tokenmods full`, or `tokenmods panel` in your project folder.
Pause and restore chat choices with `tokenmods pause` and `tokenmods resume`; add `--everywhere` for global controls.

## Choose a helper

| Helper | Purpose |
| --- | --- |
| **Mods** | Inspect global/chat settings and restore prior choices. |
| **Input Router** | Shorten eligible file/connector reads; retain originals, integrity metadata, and available pagination. |
| **Handoff** | Draft a continuation; request an optional semantic model call. |
| **Savings Proof** | Report observed usage and gaps; compare matching task/input/model/effort/acceptance records. |
| **Cache Clock** | Inspect request age and cache reads; keep expiry unknown and warming disabled. |
| **Effort Optimizer** | Request advice; keep main-chat effort under the host picker. |
| **Model Router** | Request an independent worker with a configured or explicit model. |
| **Research Router** | Run bounded research, check sources, and inspect a cited synthesis. |
| **Efficient Browser Use** | Create local previews and map coordinates to original images. |

## Preserve sources and control costs

Recover saved originals with full or bounded byte-range reads; verify their size and SHA-256 sidecars.
Review incomplete extracts and handoffs before using exact wording or sharing sensitive content.
Keep captured records private under `%USERPROFILE%\.codex-token-mods`.
Leave automatic paid notes off unless explicitly enabled; expect requested workers to consume your Codex account usage.
Retain normal approvals, sandbox protections, and manual model/effort choices.
Follow the [usage evidence rules](plugins/token-mods/skills/SKILL.md#explain-usage) before interpreting savings.

## Verify and credit

[![Offline checks](https://github.com/jpet121/Codex-Token-Mods/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/jpet121/Codex-Token-Mods/actions/workflows/verify.yml)

Require all 70 preserved tests, isolated installation/recovery, and native skill discovery for each release platform.
Inspect fresh-download proof files in [the release](https://github.com/jpet121/Codex-Token-Mods/releases/latest) and [the verification record](VERIFICATION.md).
Keep local results, public CI, and older live-release evidence separate; claim no guaranteed token or billing savings.

Credit Jan Petreczko for adapting the Claude toolkit to Codex.
Credit [BenAI’s pack](https://benai.notion.site/Token-Saving-Mods-Pack-4111124570fe81728d6cc04294a399aa) for the original ideas.
Retain the [source attribution and Model Router license](THIRD_PARTY_NOTICES.md).
