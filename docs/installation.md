# Installation and rollback

On macOS or Linux, from a stable checkout, run `python3 scripts/install.py`. This creates a skill-directory symlink under the current user's home. Keep the checkout in place for the lifetime of the installation. The installer preserves existing instructions and refuses a collision with another installation. Run `python3 skills/ai-resource-optimizer/scripts/aroce.py verify-install` with a configured Codex CLI to check discovery.

For an isolated trial use `python3 scripts/install.py --skills-dir ./trial-skills`. Remove the registration with `python3 scripts/uninstall.py --skills-dir ./trial-skills`. Omit the directory option to uninstall the default registration. Uninstall is repeatable and retains project state. To roll back a version, unregister its checkout and install the previously verified checkout. Before changing versions, use the backup command described in the usage guide.

## Windows x64

Use a trusted checkout on a local NTFS drive. With CPython 3.11 or 3.12 on PATH, run `python scripts/install.py` and remove with `python scripts/uninstall.py`. The optional launcher checks python, py and python3. If local policy restricts PowerShell scripts, use the Python commands directly.

```powershell
.\scripts\register.ps1
$env:AROCE_MODE = "ECO"
$cli = "skills/ai-resource-optimizer/scripts/aroce.py"
python $cli -p examples/notes search notebook README.md
.\scripts\register.ps1 -Uninstall
```

Use `-SkillsDir "C:\My Skills"` on both launcher calls or `--skills-dir` on both Python commands for a custom catalog. The default is the current user's `.agents/skills`. A repository's `.agents/skills` is also discoverable. Other custom locations are useful for testing. Windows registration uses a directory junction via CPython's internal `_winapi.CreateJunction`. Keep the original checkout available until removal. Local policy or filesystem restrictions can prevent junctions. Registration stops on conflicts. [Codex skill locations](https://learn.chatgpt.com/docs/build-skills)

## Migrating from v0.2.0 and rolling back

Stop the worker. Using the old checkout on its original host, run `python3 skills/ai-resource-optimizer/scripts/aroce.py -p PROJECT backup NEW_DIRECTORY`. Use an unused directory outside live state. Run the candidate with `--state NEW_DIRECTORY -p PROJECT resume` before registering it. Verify the milestone and artifacts. Unregister the old checkout, register the candidate in the same catalog and use the trial state explicitly. To roll back, reverse the registrations and point the old CLI back at the original state. Preserve later trial work separately. Windows users starting with this candidate should create fresh local state. Project identity and job metadata include machine-specific paths.

## Upgrading from v0.3.0 to v0.4.0

Stop workers, keep the original checkout and backup the project state using the old CLI before migration. Test the new CLI against the backup. The optional JSON/Python projections are stateless; the scoped receipt index is created on eligible non-empty search and does not rewrite old receipts. Use the original checkout and original preserved state to roll back.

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
