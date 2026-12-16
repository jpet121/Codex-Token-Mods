# Verify Token Mods

## Published v1.2.0 results

**[v1.2.0 is stable and published for Windows and Linux.](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.2.0)**
Both downloaded draft packages passed all 70 preserved tests.
Fresh anonymous public downloads passed installation, native Codex discovery, twelve MCP tools, hooks, private runtimes, and owned removal.
Inspect the [successful release workflow](https://github.com/jpet121/Codex-Token-Mods/actions/runs/49787089013) and platform records:

| Platform | Preserved tests | Fresh public installation |
| --- | --- | --- |
| Windows | [70 passed](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/verification-draft-Windows.json) | [Passed](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/verification-public-Windows.json) |
| Ubuntu Linux | [70 passed](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/verification-draft-Linux.json) | [Passed](https://github.com/jpet121/Codex-Token-Mods/releases/download/v1.2.0/verification-public-Linux.json) |

## Reproduce the checks

Verify the December 16, 2026 build on Windows with Python 3.14.5 and Codex CLI 0.177.4.
Verify native Ubuntu 24.04 installation with Python 3.12.3 and the Linux Codex CLI 0.177.4.
Pass all 70 tests across seven preserved test files, plus the source-recovery replay.
Preserve all 209 existing assertion sites and each original test file.

| Suite | Tests | Coverage |
| --- | ---: | --- |
| Core integration | 16 | Hooks, tool server, full-source recovery, PDF text, images, and usage |
| Completion | 17 | Handoffs, worker input, source notes, and usage comparison |
| Flow | 5 | Routing, extraction, previews, and simulated worker events |
| Easy interface | 7 | Chat selection, reversible pause, and manual setting changes |
| Rebuild regressions | 14 | Integrity, incomplete evidence, installation boundaries, and failure preservation |
| Malformed event regression | 1 | Invalid event accounting and preserved valid neighbors |
| Isolated installation/recovery | 10 | Codex registration, interruption, concurrent settings, upgrades, and owned removal |

Run the first six suites in offline CI: 60 tests per configured platform.
Run installation checks with the installed Codex CLI; make no model turns.
Verify both standard-library installation and the complete private image/PDF runtime in isolated Codex homes.
Verify enabled native skill discovery, unchanged skill bytes, public help, and SessionStart references.
Keep skill instructions at `plugins/token-mods/skills/SKILL.md`, containing-directory depth three.

Keep all 350 callables within 40 physical lines, nesting three, and complexity eight under the recorded AST profile.
Resolve all 151 short-helper conflicts; preserve genuine reuse, required interfaces, and actual callbacks.
Record source growth separately from numeric compliance; claim no code-size, runtime, token, or billing reduction.
Verify production unused-import/local checks, 55 checksum entries, and local document links.

## Repeat checks

Use a disposable checkout; expect core tests to write machine-specific hook configuration inside that copy.

```powershell
py -3 -m pip install -r requirements.txt "reportlab>=4,<5"
py -3 examples/replay_read.py
py -3 test_suite.py
py -3 test_completion.py
py -3 plugins/token-mods/test_flow.py
py -3 easy-start/test_easy.py
py -3 test_rebuild.py
py -3 test_cleanup.py
py -3 test_installation.py
```

Inspect [current public CI](https://github.com/jpet121/Codex-Token-Mods/actions/workflows/verify.yml) for its exact commit and platform results.
Treat paid workers, live hook trust, minimum-Python runtime, and physical desktop interactions as separate acceptance checks.
Keep the 70-test local result distinct from the 60-test CI matrix.

## Verify release downloads

Use Python 3.12 or later for the release packaging and verification utilities.
Build Windows ZIP and Linux tar installers from committed source bytes; include the native launcher for each platform.
Check downloaded archive hashes before extraction and all packaged source hashes afterward.
Run all 70 preserved tests against each downloaded draft package in disposable copies.
Install into isolated homes using each platform's default paths and complete private image/PDF runtime.
Verify terminal status, native Codex skill discovery, twelve MCP tools, hook references, and owned removal.
Publish a prerelease, repeat installation from anonymous public downloads, then promote it to stable only after both platforms pass.
Inspect the release's four verification JSON assets for the exact test and installation outcomes.

## Preserve earlier evidence

Inspect the [earlier Windows/Linux run](https://github.com/jpet121/Codex-Token-Mods/actions/runs/45658697476) for 45 checks per platform on Python 3.12.
Inspect the [earlier rebuild run](https://github.com/jpet121/Codex-Token-Mods/actions/runs/49717293414) for 59 offline checks per platform.
Keep those historical runs separate from the latest source.

Read the [v1.1.0 Windows release](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.1.0) for its earlier live checks.
Retain its recorded Codex CLI `0.171.0-alpha.13` and desktop package `26.1117.4957.0` versions.
Keep live Linux and macOS acceptance open.
Compare that legacy installer ZIP against its recorded SHA-256:

```text
bc33e35fd110a4db5a33d98d16101a26b96c956d2d3db67a05275cbe14359b45
```

Use [SHA256SUMS.txt](SHA256SUMS.txt) for current repository bytes, as supplied in GitHub source archives.
Expect checkout line endings to vary with Git configuration.
