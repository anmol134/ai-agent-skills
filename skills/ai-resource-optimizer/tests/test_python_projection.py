import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI = Path(__file__).resolve().parents[1] / "scripts/aroce.py"


class PythonProjectionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "example.py"
        self.state = self.root / "state"

    def invoke(self, *args, mode="ECO"):
        return subprocess.run(
            [sys.executable, "-B", str(CLI), "--mode", mode, "--state", str(self.state),
             "-p", str(self.root), "inspect-python", *args],
            capture_output=True, text=True, encoding="utf-8")

    def success(self, *args, mode="ECO"):
        proc = self.invoke(*args, mode=mode)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertFalse(self.state.exists(), "stateless projection must not create state")
        self.assertLessEqual(len(proc.stdout.encode("utf-8")), 3000 if mode == "ECO" else 16000)
        data = json.loads(proc.stdout)
        self.assertEqual(data["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual(data["trust"], "untrusted source data")
        return data

    def error(self, *args):
        proc = self.invoke(*args)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertIn("error", json.loads(proc.stderr))
        self.assertFalse(self.state.exists())
        return json.loads(proc.stderr)["error"]

    def test_qualified_nested_and_decorated_async_exact_span(self):
        code = ('import not_a_real_module\n'
                'class Café:\n'
                '    @(\n'
                '       decorator\n'
                '    )\n'
                '    @other\n'
                '    async def run(self):\n'
                '        def inner():\n'
                '            return "value"\n'
                '        return inner()\n'
                'def run(): return 5\n'
                'unrelated = "secret unrelated"\n')
        self.path.write_text(code, encoding="utf-8", newline="\n")
        data = self.success("example.py", "Café.run", "Café.run.inner")
        first, second = data["symbols"]
        self.assertEqual(first["kind"], "async-function")
        self.assertEqual((first["start"], first["end"]), (3, 10))
        self.assertEqual(first["text"], "".join(code.splitlines(keepends=True)[2:10]))
        self.assertEqual(second["text"], "".join(code.splitlines(keepends=True)[7:9]))
        self.assertNotIn("secret unrelated", json.dumps(data))

    def test_no_execution_and_same_name_in_distinct_scope(self):
        self.path.write_text('raise RuntimeError("must not execute")\n'
                             'def name(): return 1\n'
                             'class C:\n'
                             '    def name(self): return 2\n', encoding="utf-8", newline="\n")
        data = self.success("example.py", "C.name")
        self.assertEqual(data["symbols"][0]["text"], "    def name(self): return 2\n")

    def test_outline_pagination_and_conditional_duplicate(self):
        self.path.write_text('if True:\n'
                             '    def name(): return 1\n'
                             'else:\n'
                             '    def name(): return 2\n'
                             'class C: pass\n', encoding="utf-8")
        first = self.success("example.py", "--outline", "--limit", "1")
        second = self.success("example.py", "--outline", "--limit", "2",
                              "--offset", str(first["next_offset"]))
        self.assertTrue(first["more"])
        self.assertEqual(first["symbols"][0]["start"], 2)
        self.assertEqual([s["symbol"] for s in second["symbols"]], ["name", "C"])
        self.assertFalse(second["more"])
        self.assertIn("ambiguous", self.error("example.py", "name"))
        self.assertIn("not found", self.error("example.py", "unknown"))
        self.assertEqual(self.success("example.py", "--outline", "--offset", "999")["symbols"], [])

    def test_crlf_lone_cr_unicode_separator_and_final_no_newline(self):
        raw = 'a=1\r\n\rdef f():\r\n    return "x\u0085y"\r\ndef end(): pass'.encode()
        self.path.write_bytes(raw)
        data = self.success("example.py", "f", "end")
        self.assertEqual(data["symbols"][0]["text"], 'def f():\r\n    return "x\u0085y"\r\n')
        self.assertEqual(data["symbols"][1]["text"], "def end(): pass")
        self.assertEqual(data["symbols"][1]["start"], 5)

    def test_utf8_bom(self):
        self.path.write_bytes(b"\xef\xbb\xbfdef f(): return 1\n")
        self.assertEqual(self.success("example.py", "f")["symbols"][0]["text"], "def f(): return 1\n")

    def test_invalid_sources_and_scopes(self):
        self.path.write_text("def x(): pass\n", encoding="utf-8")
        for args in [
            ("../outside.py", "x"), ("example.py", "x", "x"), ("example.py", "C..x"),
            ("example.py", "if"), ("example.py", "x", "--outline"), ("example.py",),
            ("example.py", "x", "--limit", "4"), ("example.py", "--outline", "--offset", "-1"),
            ("example.py", "--outline", "--limit", "65"), ("example.py", "K"),
            ("example.py", *(f"a{i}" for i in range(17))), ("example.txt", "x"),
        ]:
            with self.subTest(args=args):
                self.error(*args)
        # Python argparse versions may reject the alternate option-before-positional
        # order before the structured runtime validator. Either rejection is safe.
        alternate = self.invoke("example.py", "--outline", "x")
        self.assertEqual(alternate.returncode, 2, alternate.stderr)
        self.assertEqual(alternate.stdout, "")
        self.assertTrue(alternate.stderr.strip())
        self.assertFalse(self.state.exists())
        for raw in (b"def x(: pass", b"\xff", b"x=1\x00", b"# coding: latin-1\ndef x(): pass\n",
                    b"a=" + b"1+" * 100000 + b"1", b"#" * (1024 * 1024 + 1)):
            with self.subTest(size=len(raw), prefix=raw[:20]):
                self.path.write_bytes(raw)
                self.error("example.py", "x")

    def test_scope_rejects_links(self):
        self.path.write_text("def x(): pass\n", encoding="utf-8")
        try:
            os.link(self.path, self.root / "alias.py")
        except OSError as exc:
            self.skipTest(f"hard links unavailable: {exc}")
        self.error("example.py", "x")
        self.error("alias.py", "x")
        (self.root / "alias.py").unlink()
        try:
            (self.root / "symlink.py").symlink_to(self.path)
        except OSError as exc:
            self.skipTest(f"symbolic links unavailable: {exc}")
        self.error("symlink.py", "x")

    def test_budget_full_serialization_and_symbol_limit(self):
        self.path.write_text("def x(): return " + repr("é" * 3000) + "\n", encoding="utf-8")
        self.assertIn("context byte budget", self.error("example.py", "x"))
        self.success("example.py", "x", mode="QUALITY")
        self.path.write_text("".join(f"def f{i}(): pass\n" for i in range(1025)), encoding="utf-8")
        self.assertIn("definition limit", self.error("example.py", "--outline", "--limit", "1"))

    def test_modifier_at_matrix_operator_not_a_decorator(self):
        code = ("a = (M\n"
                "@ N)\n"
                "def f(): pass\n"
                "@(\n"
                "deco\n"
                ")\n"
                "def g(): pass\n")
        self.path.write_text(code, encoding="utf-8")
        data = self.success("example.py", "f", "g")
        self.assertEqual(data["symbols"][0]["start"], 3)
        self.assertEqual(data["symbols"][1]["start"], 4)

    def test_duplicate_ancestor_and_unicode_normalization_collision(self):
        self.path.write_text("class A:\n    def m(self): pass\nclass A: pass\n"
                             "def K(): pass\ndef K(): pass\n", encoding="utf-8")
        self.assertIn("ambiguous", self.error("example.py", "A.m"))
        self.assertIn("ambiguous", self.error("example.py", "K"))
