"""Register the local release checkout in the current user's skill catalog."""
import argparse
import os
import stat
import tempfile
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills/ai-resource-optimizer"


def registration(remove=False, root=None):
    root = (root or Path.home() / ".agents/skills").expanduser().resolve()
    link = root / SKILL.name
    try:
        info = link.lstat()
    except FileNotFoundError:
        info = None
    junction = getattr(info, "st_reparse_tag", None) == stat.IO_REPARSE_TAG_MOUNT_POINT if os.name == "nt" else False
    if (link.is_symlink() or junction) and link.exists() and link.samefile(SKILL):
        if remove:
            if junction:
                link.rmdir()
            else:
                link.unlink()
    elif info is not None:
        raise ValueError(f"Existing installation has a different owner: {link}")
    elif not remove:
        root.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            import _winapi
            # Rename inside one volume; Windows rejects a competing destination.
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                staged = Path(tmp) / SKILL.name
                _winapi.CreateJunction(str(SKILL), str(staged.absolute()))
                staged.rename(link)
        else:
            link.symlink_to(SKILL, target_is_directory=True)
    return link


def main(remove=False):
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path)
    args = parser.parse_args()
    try:
        print(registration(remove, args.skills_dir))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
