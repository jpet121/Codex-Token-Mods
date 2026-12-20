# Codex Token Mods

Manage Codex context with nine helpers that shorten large tool results, recover source text and carry work between chats.

**Who it helps**

Developers who use Codex on Windows or Linux.

## Why it matters

Large reads can crowd out the details needed for the next task.

A shorter result keeps the source available for a closer check.

## Quick start

Use the release for your operating system.

1. Follow the [installation guide](START_HERE.md).
2. Try the compact output example below on a local file.

**Expected result**

You can compare the compact result with the original text.

## Limits

A summary can omit details. Check exact wording at the source.

## Help

Use the removal instructions in the installation guide to undo setup.

## Download v1.2.0

**[v1.2.0 is the current stable release.](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.2.0)**

| Platform | Download | Run after extraction |
| --- | --- | --- |
| **Windows** | [Windows installer ZIP](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/Codex-Token-Mods-1.2.0-Windows.zip) | `Install-Windows.cmd` |
| **Linux** | [Linux installer tarball](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/Codex-Token-Mods-1.2.0-Linux.tar.gz) | `bash install-linux.sh` |

[Download checksums](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/SHA256SUMS-release.txt) · [Installation, upgrades, and removal](START_HERE.md)

Both packages passed all **70 preserved tests** on their respective platforms.
Fresh public downloads passed native Codex discovery, tools, hooks, private image/PDF runtime, and removal checks.
Inspect [the release verification](VERIFICATION.md#published-v120-results) for the exact Windows and Ubuntu results.

![Windows and Linux console excerpt showing Token Mods status and full-result controls.](docs/images/social-preview.png)

## Start using Token Mods

Use Python 3.10 or later with venv support and a signed-in native Codex CLI on each operating system.
Review changed hooks in Codex, then start a fresh chat in your project folder.
Ask **“Token Mods, status.”** or select `$token-tools`.
On Linux, add `~/.local/bin` to PATH if your shell omits it.
Keep Windows and Linux installations and Codex homes separate, including when using WSL.

| Ask Codex | Check the result |
| --- | --- |
| “Read this report for decisions and caveats.” | Inspect the extract; request full text or exact byte ranges when wording matters. |
| “Give me a handoff for this chat.” | Review captured requests, replies, tool evidence, and workspace references before continuing. |
| “Show token usage for this chat.” | Inspect observed input, cached-input, and output counts; keep estimates separate. |

Run `tokenmods`, `tokenmods handoff`, `tokenmods full`, or `tokenmods panel` in your project folder.
Pause and restore chat choices with `tokenmods pause` and `tokenmods resume`; add `--everywhere` for global controls.

## Compact tool results

In this source checkout, use [the tool reference](plugins/token-mods/GUIDE.md) for topic help, project paging and compact reads.
Older clients can still request full evidence and exact bytes. Existing installed copies keep their current behavior until upgraded.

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
Keep captured records private under `~/.codex-token-mods`, using your operating system's home directory.
Leave automatic paid notes off unless explicitly enabled; expect requested workers to consume your Codex account usage.
Retain normal approvals, sandbox protections, and manual model/effort choices.
Follow the [usage evidence rules](plugins/token-mods/skills/SKILL.md#explain-usage) before interpreting savings.

## Install from source

Clone this repository and open its folder.
Run `py -3 install.py` on Windows or `python3 install.py` on Linux.
Use the [platform guide](START_HERE.md) for prerequisites, default paths, and recovery.
Keep the [older Windows v1.1.0 release](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.1.0) separate from v1.2.0.

## Verification and credit

[![Offline checks](https://github.com/jpet121/Codex-Token-Mods/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/jpet121/Codex-Token-Mods/actions/workflows/verify.yml)

Read [the verification record](VERIFICATION.md) and [v1.2.0 release notes](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.2.0).
Keep observed usage, estimates, and billed costs separate; claim no guaranteed token or billing savings.
Credit Jan Petreczko for adapting the Claude toolkit to Codex.
Credit [BenAI’s pack](https://benai.notion.site/Token-Saving-Mods-Pack-4111124570fe81728d6cc04294a399aa) for the original ideas.
Retain the [source attribution and Model Router license](THIRD_PARTY_NOTICES.md).
