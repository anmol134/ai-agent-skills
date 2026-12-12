# AI Agent Skills

A collection of reusable agent skills with executable tools, isolated examples and regression tests. The first candidate, **AI Resource Optimizer & Continuity Engine (AROCE)**, lets an agent hand deterministic work to a local queue and resume from saved state.

## Try the local runner

From the checkout, with Python 3.11+ and Git available:

```sh
export AROCE_MODE=ECO
skill=skills/ai-resource-optimizer
python3 "$skill/scripts/aroce.py" -p examples/notes submit "$skill/examples/jobs.json"
python3 "$skill/scripts/aroce.py" -p examples/notes run
```

The first job measures a sample README. The second waits for editorial review. Running the queue again validates the cached artifact. Inspect the full log and artifact directory through status and resume.

macOS on Apple Silicon was tested locally. Linux is a CI target pending hosted verification. Native Windows is unsupported because the runner uses POSIX process groups and file locks. Codex is optional for local jobs and required for provider-status and skill-discovery queries.

**Release status:** v0.1.0-rc.1 is a local candidate. The owner is reviewing the proposed license. Local LLM routing and actual provider allowance savings remain unverified.

[Install or uninstall](docs/installation.md) · [Usage](docs/usage.md) · [Benchmarks](docs/benchmarks.md) · [Release notes](docs/release-notes.md) · [Release workflow](docs/releasing.md)
