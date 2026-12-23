"""Isolated deterministic coverage of two simultaneous registration outcomes."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

root = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("isolated_install", root / "scripts/install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

class InstallRace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.link = self.root / installer.SKILL.name
        self.original = Path.rename if os.name == "nt" else Path.symlink_to
        self.operation = self.original.__name__

    def competing_install(self, winning_target):
        def rename_or_link(path, *args, **kwargs):
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(winning_target), str(self.link.absolute()))
            else:
                self.original(self.link, winning_target, target_is_directory=True)
            return self.original(path, *args, **kwargs)
        return patch.object(Path, self.operation, rename_or_link)

    def test_same_checkout_win_is_idempotent(self):
        with self.competing_install(installer.SKILL):
            self.assertEqual(installer.registration(root=self.root), self.link)
        self.assertTrue(self.link.samefile(installer.SKILL))
        installer.registration(remove=True, root=self.root)
        self.assertFalse(self.link.exists())

    def test_different_checkout_is_not_replaced(self):
        other = self.root / "other checkout"
        other.mkdir()
        with self.competing_install(other):
            with self.assertRaisesRegex(ValueError, "different owner"):
                installer.registration(root=self.root)
        self.assertTrue(self.link.samefile(other))

    def test_vanishing_competing_entry_is_not_reported_successful(self):
        with patch.object(Path, self.operation, side_effect=FileExistsError("simulated vanished entry")):
            with self.assertRaises(FileExistsError):
                installer.registration(root=self.root)
        self.assertFalse(self.link.exists())
