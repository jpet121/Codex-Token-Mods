# Token Mods for Codex

Manage Codex context and token usage on Windows.
Extract relevant lines from large reads, recover originals, and carry decisions into another chat.

![Recover the delivery date from a 2,001-line report and verify the saved original.](docs/images/social-preview.png)

Run the [offline replay](examples/replay_read.py) from this checkout:

```powershell
py -3 examples/replay_read.py
```

Find delivery date `2026-12-03` in the extract.
Check that the saved original matches the complete synthetic report, character for character.

Install this rebuild from its source checkout using [the Windows guide](START_HERE.md).
Keep the published v1.1.0 release separate from this unreleased build.

## Try three requests

| Ask Codex | Check the result |
| --- | --- |
| “Read this report for the decisions and caveats.” | Inspect the extract. Request “Show the full result” for exact wording. |
| “Give me a handoff for this chat.” | Continue from captured turns, available tool evidence, and observed Git state. |
| “Show token usage for this chat.” | Inspect observed input, cached-input, and output counts when available. |

Report worker overhead separately where available; avoid adding overlapping counts.
Require matched, accepted workloads before claiming savings.
Treat usage counts alone as insufficient evidence of dollar savings.

## Choose a helper

| Helper | Purpose |
| --- | --- |
| **Mods** | Inspect or change global/chat settings; restore prior choices when resuming. |
| **Input Router** | Shorten eligible file/connector reads; retain originals and available pagination fields. |
| **Handoff** | Draft a continuation from captured turns; request an optional semantic model call. |
| **Savings Proof** | Report observed usage and measurement gaps; compare matching task/input/model/effort/acceptance records. |
| **Cache Clock** | Inspect request age and measured cache reads; leave expiry unknown and warming disabled. |
| **Effort Optimizer** | Request effort advice; control desktop model and effort through the host picker. |
| **Model Router** | Request an independent worker with a configured or explicitly selected model. |
| **Research Router** | Run bounded research, check sources, and inspect a cited synthesis. |
| **Efficient Browser Use** | Create local image previews and map coordinates to originals. |

## Install and operate

Follow the [Windows guide](START_HERE.md) for prerequisites, hook review, first use, pause, resume, and removal.
Allow dependency downloads during the first installation.
Use local tools without a separate API key.
Expect requested research, semantic reading, and independent workers to consume Codex account usage.
Leave automatic paid notes disabled unless explicitly enabled.

Find captured prompts, replies, originals, and usage records under `%USERPROFILE%\.codex-token-mods`.
Review handoffs before sharing them.

## Verify and credit

[![Offline checks](https://github.com/jpet121/Codex-Token-Mods/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/jpet121/Codex-Token-Mods/actions/workflows/verify.yml)

Inspect the [verification record](VERIFICATION.md) for current rebuild checks, earlier release evidence, limitations, and reproduction commands.
Credit Jan Petreczko for adapting the Claude toolkit to Codex.
Credit [BenAI’s pack](https://benai.notion.site/Token-Saving-Mods-Pack-4111124570fe81728d6cc04294a399aa) for the token-saving ideas.
Retain the [source attribution and Model Router license](THIRD_PARTY_NOTICES.md).
