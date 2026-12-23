# Try AROCE v0.4.0 locally

A short, disposable local-core walkthrough for macOS and Linux. Allow about two minutes once Python and the release ZIP are available; download and interpreter installation times vary.

## Before you begin

- Use CPython **3.11 or 3.12**. Check the interpreter with python3 --version or python3.12 --version. If python3 points to a newer unsupported version, select the supported interpreter explicitly.
- Download **AROCE-v0.4.0.zip** from the official [v0.4.0 release](https://github.com/anmol134/ai-agent-skills/releases/tag/v0.4.0). The published SHA-256 is:

    516aa1f2294677508144d086e52e81b95ce80c6d89a078a5c3552a71824f03e9

- Save [try_aroce_v040.py](try_aroce_v040.py) beside the downloaded ZIP. From that directory, run:

    python3.12 try_aroce_v040.py AROCE-v0.4.0.zip

  Use python3.11 instead if needed. The script verifies the exact published archive and internal manifest, registers the skill in a disposable catalog under a temporary home/state, and removes only its own registration at the end. No real project, existing skill catalog, account, API key or inference provider is used. No report is sent automatically. On Windows, see the [installation guide](installation.md).

## Expected output

1. Local job **done**; the repeat reports **cached**. Human review is **deferred** by design, not an error.
2. The requested JSON summary fields are returned exactly, including source hash.
3. The requested Python method is returned exactly, without importing or executing the source.
4. Recovered checkpoint revision 1.
5. Disposable registration removed and temporary trial files cleaned.

The script's synthetic sample compares local serialized response sizes. In the tested example, a 10,382-byte JSON report returned 198 bytes and a 1,699-byte Python module returned 295 bytes. These are response bytes, not billed provider tokens or a universal savings guarantee. A tiny file may be smaller than its projection because provenance adds metadata. Real agent discovery and provider reporting are separate configured workflows.

## Share optional feedback

If a step was unclear, [open an issue using the local trial feedback form](https://github.com/anmol134/ai-agent-skills/issues/new/choose). Public reports should use synthetic examples and redact personal or sensitive information. Keep full local state, backups and raw logs on your device. For potential vulnerabilities, follow [SECURITY.md](../SECURITY.md) instead of a public issue.
