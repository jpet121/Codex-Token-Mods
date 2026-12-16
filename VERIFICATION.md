# Verify Token Mods

## Check this unreleased rebuild

Run the original 45 offline tests and replay below, then `py -3 test_rebuild.py`.
Exercise fourteen additional checks for startup, integrity, exact ranges, handoff gaps, global full, PDFs, failed writes, and free research status.
Run `py -3 test_installation.py` with Codex CLI available for ten isolated registration/recovery checks.
Expect those registration checks to create private temporary Codex homes without starting model turns.

Keep existing released-build evidence separate from current rebuild evidence.
Treat paid workers, native hook trust, other platforms, and intended-person acceptance as unverified until exercised on this build.
Review the draft pull request for current test, cleanup, review, and acceptance status.

## Inspect recorded offline checks

Read the [public Windows/Linux run](https://github.com/jpet121/Codex-Token-Mods/actions/runs/45658697476), using Python 3.12.
Confirm 45 passing tests per platform and a successful synthetic 2,001-line source-recovery replay.
Check that the extract retained the delivery decision and the recovered original matched the complete input.
Treat these runs as offline evidence; expect no paid models or signed-in Codex sessions.

| Suite | Tests per platform | Coverage |
| --- | ---: | --- |
| Core integration | 16 | Hook events, local tool server, full source recovery, PDF text, image previews, and usage records |
| Completion checks | 17 | Handoffs, source handling, worker input, usage comparison, and recovery paths |
| Flow checks | 5 | Routing, extraction, image previews, and simulated worker events |
| Easy interface | 7 | Project/chat selection, reversible pause, and settings changed while paused |

Inspect the [initial run](https://github.com/jpet121/Codex-Token-Mods/actions/runs/45658085302) for the fixture's accidental Codex executable dependency.
Use the running Python executable for its simulated process; retain the configured Codex CLI requirement for production workers.

## Repeat offline checks

Use a disposable source checkout; expect core integration tests to write machine-specific hook paths there.
Install runtime dependencies and the PDF fixture before running all suites:

```powershell
py -3 -m pip install -r requirements.txt "reportlab>=4,<5"
py -3 examples/replay_read.py
py -3 test_suite.py
py -3 test_completion.py
py -3 plugins/token-mods/test_flow.py
py -3 easy-start/test_easy.py
```

## Inspect released Windows evidence

Read the [Windows release](https://github.com/jpet121/Codex-Token-Mods/releases/tag/v1.1.0) for live checks with:

- Codex CLI `0.171.0-alpha.13`.
- Desktop package `26.1117.4957.0`.
- Extraction, PDF text/reuse, sourced research, independent models, effort ownership, previews, compaction, handoffs, and usage reconciliation.
- Plain-language operation across projects, with hook trust, approval settings, and sandbox protections active.

Keep live Linux and macOS acceptance open.

Compare the published installer ZIP against SHA-256:

```text
bc33e35fd110a4db5a33d98d16101a26b96c956d2d3db67a05275cbe14359b45
```

Distinguish release verification from current source verification.
Consult the recorded fresh-download check: it matched that digest and all 38 internal manifest entries.
Use [SHA256SUMS.txt](SHA256SUMS.txt) to verify stored repository bytes, as supplied in GitHub source archives.
Expect checkout line endings to vary with Git configuration.
