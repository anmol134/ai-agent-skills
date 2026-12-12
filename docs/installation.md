# Installation and rollback

From a stable checkout, run `python3 scripts/install.py`. This creates a skill-directory symlink under the current user's home. Keep the checkout in place for the lifetime of the installation. The installer preserves existing instructions and refuses a collision with another installation. Run `python3 skills/ai-resource-optimizer/scripts/aroce.py verify-install` with a configured Codex CLI to check discovery.

For an isolated trial use `python3 scripts/install.py --skills-dir ./trial-skills`. Remove the registration with `python3 scripts/uninstall.py --skills-dir ./trial-skills`. Omit the directory option to uninstall the default registration. Uninstall is repeatable and retains project state. To roll back a version, unregister its checkout and install the previously verified checkout. Before changing versions, use the backup command described in the usage guide.
