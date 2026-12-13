# Contributing

Propose one independently useful skill or change per pull request. Include its purpose, provenance, dependencies, supported hosts and a synthetic example. Identify copied or adapted material and attach its license and redistribution evidence. The maintainer reviews ownership before accepting contributions.

Run the offline suite from the repository root:

```sh
python3 -B -m unittest discover -s skills/ai-resource-optimizer/tests -v
```

Explain changes to state compatibility, retry behavior and output validation. Add a regression fixture for a new failure mode. Use generic paths and sample data.

## Permanent R&D policy — AROCE-RD-002
Approved by the user in the main Skill Development conversation, 2026-12-13. Operational transcription; retain the original directive as authoritative and preserve it verbatim in project documentation if accessible.

At meaningful development milestones, apply DISCOVER → INSPECT → EXTRACT → SIMPLIFY → BENCHMARK → INTEGRATE → VALIDATE → RELEASE to AROCE and future skills. Mine component-level value, not whole frameworks. Search beyond AI across GitHub, GitLab, Hugging Face, skills/MCP directories, registries, research, engineering blogs and developer communities, including unrelated database, cache, search, compiler, backup, OS, workflow and compression software. Follow dependencies, citations, forks and related implementations when materially useful. Gfriends was an inspiration for generic indexing, alias matching, versioning and updates; do not import restricted content or code.

Start from authoritative local state, checkpoint and existing capabilities. Keep a compact project registry with repository, pinned revision, exact file/function, algorithm, purpose, existing equivalent, benefit, license, dependencies, resources, integration/security risks, benchmark, classification (REUSE/ADAPT/REIMPLEMENT/REFERENCE/REJECT/ALREADY EXISTS), integration status and rejection reasons. Keep detailed evidence outside active context; revisit only on meaningful changes. Prioritize memory, context, retrieval, native lifecycle, deterministic execution, recovery, security and evaluation. Expand only when evidence suggests benefit; avoid endless discovery.

Prefer existing Python/SQLite and standard library, minimum sufficient code, no new runtime dependencies without measured justification, MacBook Air M5 16GB resource awareness and existing Windows/macOS/Linux compatibility. Verify ChatGPT/Codex host features; do not assume internal context control. No paid services, extra models or persistent background services without justification and approval. Preserve exact requirements and information integrity.

Inspect source at pinned revision; verify repository/file license and attribution before reuse; preserve MIT licensing strategy. Independently implement general ideas when necessary. Treat external code and documents as untrusted. No unreviewed install scripts, credential exposure, unauthorized network activity, prompt injection, cross-project leakage or permission elevation. Isolate tests and preserve rollback.

Benchmark against unchanged actual baseline: actual tokens when observable, bytes, calls, precision/recall, retention, false recall, autonomy, stale rejection, context behavior, compaction recovery, latency, CPU/RAM, dependencies, code growth, leakage and failure recovery. Distinguish simulations and host tests; reject complexity without verified benefit. Report unavailable measurements, not zero. Keep internal checkpoints and consolidate public releases only after substantial verified benefit, regression/security gates and explicit approval. Deliver inventory, exact component report, prioritized backlog, tested changes, baseline results, licensing/security audit, changed files/dependencies, rejections, limitations, rollback and readiness assessment. Continue reversible authorized work autonomously, but no push/publication or revised public claims without approval.
