"""Register the local release checkout in the current user's skill catalog."""
import argparse
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills/ai-resource-optimizer"


def registration(remove=False, root=None):
    root = root or Path.home() / ".agents/skills"
    link = root / SKILL.name
    if link.is_symlink() and link.resolve() == SKILL:
        if remove:
            link.unlink()
    elif link.exists() or link.is_symlink():
        raise ValueError(f"Existing installation has a different owner: {link}")
    elif not remove:
        root.mkdir(parents=True, exist_ok=True)
        link.symlink_to(SKILL, target_is_directory=True)
    return link


def main(remove=False):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path)
    args = parser.parse_args()
    try:
        print(registration(remove, args.skills_dir))
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
