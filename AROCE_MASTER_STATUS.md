# AROCE v0.5.0 validation status

Validation snapshot, 29 December 2026: the unchanged RC2 runtime passed four hosted Ubuntu/Windows and two native Apple Silicon macOS interpreter combinations (3,116 passed, 208 expected skips, zero failures). Hosted Mac jobs in the RC2 run remained queued; the four required hosted jobs succeeded. Published versions are recorded on the [GitHub Releases page](https://github.com/anmol134/ai-agent-skills/releases).

The optional POSIX source-pinned mechanical and AX1 exact-retrieval commands preserve existing CLI, installer, state and defaults; unsupported platforms receive explicit HOLD. See [release notes](RELEASE_NOTES.md) for the qualification matrix and promotion gates, [AX1 scope and measured benchmark](docs/compact-exact.md), [historical benchmark methodology](docs/v0.4.0-benchmarks.md), and [installation](docs/installation.md).
