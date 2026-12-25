# Lifecycle diagnostics validation plan

## Why this work exists

Public user reports describe repeated stdio MCP process families and resource growth:
[Codex #56335](https://github.com/openai/codex/issues/56335) and
[Codex #56430](https://github.com/openai/codex/issues/56430) (both open at time of writing).
These are user reports, not independently verified defects on every current version.

Existing alternatives include [MCP Inspector](https://github.com/modelcontextprotocol/inspector)
for protocol debugging, and [mcp-janitor](https://github.com/Rober1208/mcp-janitor)
for identifying and stopping agent-related MCP processes. [clean-process-ended](https://github.com/MarceloCaporale/clean-process-ended) already offers read-only scanning, close checks and evidence bundles; [mcp-doctor](https://github.com/EnjoyableWork/mcp-doctor) already tests startup and teardown. AI NetDoctor's preview
is a small, read-only process observation and synthetic reproduction tool;
it aims to make a guided before/switch/after observation plus independent EOF control available through a single Python CLI. This combination is a usability hypothesis, not a verified unique capability.

## Minimal field test (no model calls required)

1. Use a disposable or noncritical local workspace and your normal installed agent.
2. Record OS and agent version separately. Identify the root PID locally.
3. Run `ai-netdoctor mcp compare --pid <PID> --phase-seconds 20 --json > lifecycle.json`.
4. Follow the baseline, switch, and after prompts. The report includes a separate fixture EOF control, not proof the host closed a socket or input pipe. Do not stop live
   MCP servers or enter sensitive prompts solely to generate test data.
5. Compare the baseline, peak and final samples. Record the precise scenario,
   whether counts return to baseline, and any sampling or permission limitations.
6. Review the JSON and share an edited excerpt in the trial feedback form or
   relevant existing upstream issue. A same-kind process is not a confirmed MCP
   server; residual processes may be legitimate pools or active work.

## Acceptance and release

- Existing network regression suite must stay green.
- Tests include prompted phase boundaries, independent fixture EOF, identity reuse, missing observations, unrelated processes,
  memory access gaps, redacted output, CLI and built-in synthetic subprocesses.
- Run package build and installed-wheel tests. Wait for the existing 12-job
  Linux/Windows/macOS matrix and human review before merging.
- Separately record real Windows Codex and Claude field tests (not established by
  CI or by the synthetic selftest).
- Record genuine external trial feedback, confirmed bugs/reproductions,
  issues resolved and releases. Do not infer users from stars or downloads.
  Keep a public changelog; do not collect telemetry or raw user diagnostics.

This is an engineering validation plan, not a claim of adoption, upstream
fixes, or grant eligibility.
