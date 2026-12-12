# Security

The bundled readme-size operation reads file metadata without starting a shell or interpreter. It accepts no path argument and rejects linked and special input files. It writes only optimizer state. Use a trusted project and state directory under your own control.

Custom command jobs require run --trust-command ID on each invocation. These commands execute with the current user's filesystem and network permissions. Inspect commands, input files and toolchains before submission. A private working directory isolates intermediate files but does not sandbox executable code. Use a disposable account or container for unfamiliar tooling. Detached services and commands with external side effects are unsuitable for automatic retries.

Project state can contain file names, evidence, logs and reviewed outputs. Keep local databases, snapshots and raw logs out of public artifacts. Cache hashes verify file identity. Use a domain validator or approved digest for semantic quality.

Report vulnerabilities privately to the repository owner. Once private vulnerability reporting is enabled on GitHub, use the Security tab. Include the affected version, expected behavior and a minimal sanitized description. Keep credentials, production files and sensitive logs out of public issues.
