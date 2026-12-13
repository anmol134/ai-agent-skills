# Security

The bundled readme-size operation reads file metadata without starting a shell or interpreter. It accepts no path argument and rejects linked and special input files. It writes only optimizer state. Use a trusted project and state directory under your own control.

Custom command jobs require run --trust-command ID on each invocation. These commands execute with the current user's filesystem and network permissions. Inspect commands, input files and toolchains before submission. A private working directory isolates intermediate files but does not sandbox executable code. Use a disposable account or container for unfamiliar tooling. Detached services and commands with external side effects are unsuitable for automatic retries.

Project state can contain file names, evidence, logs and reviewed outputs. Keep local databases, snapshots and raw logs out of public artifacts. Cache hashes verify file identity. Use a domain validator or approved digest for semantic quality.

Report vulnerabilities privately to the repository owner. Once private vulnerability reporting is enabled on GitHub, use the Security tab. Include the affected version, expected behavior and a minimal sanitized description. Keep credentials, production files and sensitive logs out of public issues.

## Platform boundaries

Use trusted local project roots, private state and a trusted executable search path. Keep project and staging directories stable while jobs run. Direct evidence reads reject traversal and multiply linked files. On Windows the reader checks each opened path component for reparse attributes, pins ancestor handles and rejects ambiguous device names and alternate streams. The installer deliberately creates one catalog junction. Evidence files inside a project follow stricter rules.

Windows jobs use native executables and explicit argument arrays. Supply the interpreter executable with a reviewed script argument. Direct batch files and script associations are rejected. The supervisor joins a kill-on-close Windows Job Object before spawning the command. If the environment disallows joining the job, execution fails. POSIX systems use process groups. Git remains required for custom jobs, and Windows provider inspection needs a native codex.exe. A Python CI pass covers the CLI only. [Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox) · [Python subprocess security](https://docs.python.org/3.12/library/subprocess.html#security-considerations) · [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)
