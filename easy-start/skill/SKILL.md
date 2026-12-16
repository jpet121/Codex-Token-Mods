---
name: token-tools
description: Handle Token Mods status, source recovery, handoffs, screenshots, controls, and requested workers in ordinary language.
---

Use existing `token_mods` MCP tools; handle arguments internally and return useful results in plain language.
Keep session IDs, JSON and interpreter paths out of routine replies.
Load this skill with `input_router full` when shell access is unavailable.

## Select the chat

Use an environment-supplied current chat ID when available.
Otherwise inspect `mods_status sessions`, match the project, then inspect `handoff_read` for the latest user request.
Exclude worker conversations; require more than a shared folder when several chats qualify.
Offer recognizable topics when ambiguity remains; never require the person to supply a UUID.
Pass the resolved session to reports, handoffs, worker budgets and local controls.
Apply global changes only for requests such as everywhere, across projects, or from now on.
Use the per-user installation across projects and preserve normal hook trust.

## Fulfill the request

- Show status through `mods_status list`; resolve a session only for chat-specific questions.
  Report enabled/paused behavior and actual failures briefly; add usage/cache reports when requested.
- Inspect a handoff through `handoff_read`; write continuation text from captured facts.
  Use `handoff draft` for a saved file; request a semantic worker only when asked.
  Show the saved draft or copyable text and disclose capture/source gaps.
- Keep the next eligible read full through `mods full`, module `input-router`, with this session.
  Recover earlier shortened output through bounded `input_router range` reads until the requested evidence is covered.
- Stop or resume reductions through `mods off/on`, module `input-router`, without changing other module preferences.
- Read large reports through `input_router brief` with the task; label selected extracts and expand exact evidence when needed.
  Use `worker` only for requested independent or semantic reading.
- Research through `research_router run` in quick mode or `deep`; pass the question and session.
  Honor named model/effort choices, inspect sources, and report material gaps.
- Request an independent opinion through `model_router run` with sufficient source/task context.
  Supply necessary context explicitly; workers do not inherit the full conversation.
- Show screenshots through native `image_preview`, preserving coordinates; pass `full: true` for original resolution.
- Keep desktop effort/model choices with the host picker.
  Use effort advice; apply configured auto effort only to explicit workers or companion-owned sessions.

Preserve full sources and name incomplete coverage.
Keep supported capture/usage/compaction/read hooks distinct from universal model, research, or image interception.
Leave provider cache expiry unknown and background warming disabled.
Start account-consuming workers only for requested research, independent review, semantic reading, or other explicit worker actions.
Keep ordinary status, extractive reads and handoff inspection free of additional worker calls.
Leave automatic paid notes disabled unless explicitly enabled.
Retain original evidence on helper failure and use normal Codex permissions.

## Use the terminal fallback

Use installed `tokenmods` for status, handoff, full, pause/resume and panel when a terminal is available.
Let it select the current project's chat or offer topic choices.
Use `pause` to save chat choices and `resume` to restore them, respecting deliberate changes made while paused.
Add `--everywhere` only for explicit global changes.
Use MCP when nested CLI execution is unavailable; keep desktop-owned model/effort changes with the host.
