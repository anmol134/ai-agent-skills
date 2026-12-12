# Installation and rollback

From a stable checkout, run `python3 scripts/install.py`. This creates a skill-directory symlink under the current user's home. Keep the checkout in place for the lifetime of the installation. The installer preserves existing instructions and refuses a collision with another installation. Run `python3 skills/ai-resource-optimizer/scripts/aroce.py verify-install` with a configured Codex CLI to check discovery.

For an isolated trial use `python3 scripts/install.py --skills-dir ./trial-skills`. Remove the registration with `python3 scripts/uninstall.py --skills-dir ./trial-skills`. Omit the directory option to uninstall the default registration. Uninstall is repeatable and retains project state. To roll back a version, unregister its checkout and install the previously verified checkout. Before changing versions, use the backup command described in the usage guide.

## Moving from v0.1.0 to v0.2.0

Keep both checkouts and stop project workers. Set the three paths below to your project, old checkout and extracted release. Choose a new backup directory outside the existing state store.

```sh
project=/path/to/project
old=/path/to/old-checkout
new=/path/to/extracted-release
trial=/path/to/new-state-backup
cli=skills/ai-resource-optimizer/scripts/aroce.py
python3 "$old/$cli" -p "$project" backup "$trial"
python3 "$new/$cli" --state "$trial" -p "$project" resume
```

Check the recovered milestone and jobs. To use the migrated trial, set AROCE_STATE to the backup directory, unregister the old checkout using its uninstall script, then register the new checkout with its install script. Run both scripts with the same skills directory. Search creates its tables on first use. Selected evidence must be regular, singly linked project files.

To roll back, unregister the new checkout, register the old checkout and restore the original AROCE_STATE setting. Retain the trial directory if it contains subsequent work. The original state represents the point in time at backup.
