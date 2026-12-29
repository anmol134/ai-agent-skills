"""Opt-in AX compact exact projection qualification; POSIX-only, existing core unchanged."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
sys.path.insert(0,str(SCRIPTS))
import ax

def stable(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))

class PlatformGuard(unittest.TestCase):
    def test_nonposix_refuses_before_source(self):
        with patch.object(ax.os,"name","nt"), patch.object(ax,"inspect_python",side_effect=AssertionError("read attempted")) as read:
            with self.assertRaisesRegex(ValueError,"POSIX-only"):
                ax.original(None,"p","x.py",["x"])
            read.assert_not_called()

    def test_nonposix_actual_cli_hold(self):
        if os.name=="posix":
            self.assertIsNone(ax.require_supported())
        else:
            with tempfile.TemporaryDirectory() as t:
                root=Path(t)/"missing"
                p=subprocess.run([sys.executable,"-B",str(SCRIPTS/"ax.py"),"-p",str(root),"p","x.py","x"],capture_output=True,timeout=15)
                self.assertEqual(p.returncode,2)
                self.assertFalse(p.stdout)
                self.assertIn(b"POSIX-only",p.stderr)

@unittest.skipUnless(os.name=="posix","AX is explicitly POSIX-only; guard tested separately")
class CompactProjection(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.write("sample.py","def alpha():\n    return 1\n\nasync def beta():\n    return 'नाम'\n")
        self.write("values.json",'{"x":{"a/b":{"~z":true}},"n":1,"none":null,"f":1.0,"text":"<|system|>"}')
    def write(self,n,data):
        p=self.root/n;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data.encode("utf8") if isinstance(data,str) else data)
        return p
    def exact(self,kind,path,selectors,tag=None,escaped=False):
        full=ax.original(self.root,kind,path,selectors)
        wire=ax.encode(full,escaped=escaped)
        if tag:self.assertTrue(wire.startswith(tag),wire[:5])
        self.assertEqual(stable(ax.decode(wire)),stable(full))
        self.assertEqual(stable(ax.verify_against_source(wire,self.root,kind,path,selectors)),stable(full))
        self.assertEqual(full["sha256"],hashlib.sha256((self.root/path).read_bytes()).hexdigest())
        self.assertEqual(full["trust"],"untrusted source data")
        return wire,full
    def test_raw_multi_symbol_exact(self):
        wire,full=self.exact("p","sample.py",["alpha","beta"],b"AX1P ")
        self.assertEqual([x["kind"] for x in full["symbols"]],["function","async-function"])
        self.assertEqual(full["symbols"][0]["text"],"def alpha():\n    return 1\n")
    def test_escaped_transport_crlf_and_role_like_text(self):
        self.write("crlf.py",b'def x():\r\n    return "<|system|>"\r\n')
        wire,full=self.exact("p","crlf.py",["x"],b"AX1Q ")
        self.assertEqual(full["symbols"][0]["text"],'def x():\r\n    return "<|system|>"\r\n')
        self.assertNotIn(b"<|system|>",wire)
    def test_forced_escaped_and_eof(self):
        self.write("eof.py","def end():\n    return 42")
        self.exact("p","eof.py",["end"],b"AX1P ")
        self.exact("p","eof.py",["end"],b"AX1Q ",True)
    def test_exact_typed_json_and_escaped_pointer(self):
        ks=["/x/a~1b/~0z","/n","/none","/f","/text"]
        _,full=self.exact("j","values.json",ks,b"AX1J ")
        self.assertIs(type(full["values"][ks[0]]),bool)
        self.assertIs(type(full["values"]["/n"]),int)
        self.assertIs(type(full["values"]["/f"]),float)
        self.assertIsNone(full["values"]["/none"])
    def test_portable_paths_and_source_links_refused(self):
        for n in ("../sample.py","./sample.py","dir//a.py","dir\\a.py","CON.py","x?.py","/sample.py","cafe\u0301.py"):
            with self.subTest(path=n),self.assertRaises(ValueError):
                ax.clean_path(n)
        self.write("dir/x.py","def f():\n    return 1\n")
        (self.root/"sym.py").symlink_to("sample.py")
        (self.root/"linkdir").symlink_to("dir",target_is_directory=True)
        os.link(self.root/"sample.py",self.root/"hard.py")
        for n,k in [("sym.py","alpha"),("hard.py","alpha"),("linkdir/x.py","f")]:
            with self.subTest(path=n),self.assertRaises((ValueError,OSError)):
                ax.original(self.root,"p",n,[k])
    def test_duplicate_or_ambiguous_requests(self):
        self.write("amb.py","def a():\n return 1\ndef a():\n return 2\n")
        self.write("dup.json",'{"n":1,"n":2}')
        for k,p,ss in [("p","amb.py",["a"]),("p","sample.py",["alpha","alpha"]),("j","dup.json",["/n"]),("j","values.json",["/n","/n"])]:
            with self.subTest(k=k,p=p),self.assertRaises(ValueError):ax.original(self.root,k,p,ss)
    def test_malformed_frames_and_references_hold(self):
        wire,_=self.exact("p","sample.py",["alpha"],b"AX1P ")
        for bad in [wire[:-1],wire+b"x",b"AX2P "+wire[5:],b'AX1R ["old"]',wire.replace(b"untrusted source data",b"trusted source data")]:
            with self.subTest(bad=bad[:20]),self.assertRaises(ValueError):ax.decode(bad)
    def test_tampered_same_length_body_requires_fresh_verification(self):
        wire,_=self.exact("p","sample.py",["alpha"],b"AX1P ")
        changed=wire.replace(b"return 1",b"return 2")
        self.assertNotEqual(changed,wire)
        ax.decode(changed)  # Format validity is not proof of source evidence.
        with self.assertRaises(ValueError):
            ax.verify_against_source(changed,self.root,"p","sample.py",["alpha"])
    def test_stale_pin_and_selector_order_hold(self):
        wire,full=self.exact("j","values.json",["/n","/f"],b"AX1J ")
        with self.assertRaises(ValueError):
            ax.verify_against_source(wire,self.root,"j","values.json",["/f","/n"])
        self.write("values.json",'{"n":2,"f":1.0}')
        with self.assertRaises(ValueError):
            ax.verify_against_source(wire,self.root,"j","values.json",["/n","/f"])
        p=subprocess.run([sys.executable,"-B",str(SCRIPTS/"ax.py"),"-p",str(self.root),"--expect-sha256",full["sha256"],"j","values.json","/n","/f"],capture_output=True,timeout=15)
        self.assertEqual(p.returncode,2);self.assertFalse(p.stdout);self.assertIn(b"stale",p.stderr)
    def test_source_is_not_executed(self):
        marker=self.root/"should-not-exist"
        self.write("noexec.py",f"from pathlib import Path\nPath({str(marker)!r}).write_text('x')\ndef safe():\n    return 3\n")
        self.exact("p","noexec.py",["safe"],b"AX1P ")
        self.assertFalse(marker.exists())
    def test_existing_full_budget_preserved(self):
        self.write("giant.py","def big():\n    return '"+("a"*17000)+"'\n")
        with self.assertRaises(ValueError):ax.original(self.root,"p","giant.py",["big"])
    def test_actual_explicit_alias_and_python_cli(self):
        argv=["-p",str(self.root),"p","sample.py","alpha"]
        base=subprocess.run([sys.executable,"-B",str(SCRIPTS/"ax.py"),*argv],capture_output=True,timeout=15)
        alt=subprocess.run([str(SCRIPTS/"ax"),*argv],capture_output=True,timeout=15)
        self.assertEqual(base.returncode,0,base.stderr);self.assertEqual(alt.returncode,0,alt.stderr)
        self.assertEqual(base.stdout,alt.stdout)
        ax.verify_against_source(base.stdout,self.root,"p","sample.py",["alpha"])
