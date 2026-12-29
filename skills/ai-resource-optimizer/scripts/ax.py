#!/usr/bin/env python3
"""Opt-in private lossless exact-projection display prototype for AROCE RC1.
Never evaluates source text, follows references, or writes source.
"""
from __future__ import annotations
from pathlib import Path, PurePosixPath
import argparse, hashlib, json, math, os, re, sys, unicodedata
CORE = Path(__file__).resolve().parent
sys.path.insert(0,str(CORE))
from python_projection import inspect_python, validate_name
from json_projection import inspect_json, pointer_segments
from portability import relative_file, windows_relative

TRUST="untrusted source data"
BUDGET=16000
KINDS={"function","async-function","class"}
SHA=re.compile(r"[0-9a-f]{64}\Z")
# Delimiters are not trusted instructions even when source contains them. Raw presentation is
# only for ordinary renderable text; escaped frame is lossless when transport presentation is unsafe.
SUSPICIOUS=re.compile(r"<\||\|>|</?(?:system|developer|assistant|tool)\b|\bAX1[PQJ]\b|\bAX-END\b",re.I)

def fail(reason):raise ValueError(reason)
def clean_path(name):
    if not isinstance(name,str) or not name or len(name.encode("utf8"))>1024:fail("bounded explicit source path required")
    if any(unicodedata.category(c).startswith("C") or c in "\\:" for c in name) or unicodedata.normalize("NFC",name)!=name:
        fail("ambiguous path representation")
    p=PurePosixPath(name)
    if p.is_absolute() or p.as_posix()!=name or not p.parts or any(x in (".","..") or x.endswith((" ",".")) for x in name.split("/")):
        fail("canonical project-relative slash path required")
    relative_file(name)
    windows_relative(name)  # opt-in format intentionally refuses cross-platform ambiguous names
    return name

def valid_sha(d):
    if type(d)!=str or SHA.fullmatch(d) is None:fail("source SHA256 must be lowercase 64 hex")
    return d

def no_pairs(items):
    d={}
    for k,v in items:
        if k in d:fail("duplicate JSON key")
        d[k]=v
    return d

def canonical_json(value):
    # ASCII framing avoids raw control/bidi/special delimiters in header and escaped frames.
    s=json.dumps(value,ensure_ascii=True,allow_nan=False,separators=(",",":"))
    return s.replace("<","\\u003c").replace(">","\\u003e").replace("|","\\u007c").encode("ascii")

def valid_scalar(v):
    if type(v) not in (str,int,float,bool,type(None)) or (type(v)==float and not math.isfinite(v)):
        fail("non-scalar or non-finite JSON value")
    # Retain old explicit per-value budget. Unicode surrogate strings are refused because they
    # cannot be transported as valid UTF-8 text; old inspect_json would also fail its UTF-8 size check.
    if len(json.dumps(v,ensure_ascii=False,allow_nan=False).encode("utf8"))>512:
        fail("scalar exceeds original budget")
    return v

def raw_surface(text):
    if SUSPICIOUS.search(text):return False
    return all(c in "\n\t" or (not unicodedata.category(c).startswith("C") and not unicodedata.category(c) in ("Zl","Zp")) for c in text)

def validate_span(row):
    if type(row) is not list or len(row)!=5:fail("invalid source span record")
    name,kind,start,end,value=row
    if type(name)!=str:fail("invalid symbol")
    validate_name(name)
    if type(kind)!=str or kind not in KINDS or type(start)!=int or type(end)!=int or not 1<=start<=end<=1048576:
        fail("invalid source span/type")
    return name,kind,start,end,value

def span_line_check(text,start,end):
    # Match original physical-line semantics, not splitlines() Unicode semantics.
    if not isinstance(text,str) or not text or "\x00" in text:
        fail("invalid text span")
    n=len(re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$",text))
    if n!=end-start+1:fail("span line count does not match metadata")

def encode(result, *, escaped=False):
    if result.get("trust")!=TRUST:fail("unexpected trust label")
    path=clean_path(result.get("path"));sha=valid_sha(result.get("sha256"))
    if "symbols" in result:
        if set(result)!={"trust","path","sha256","engine","symbols"} or result["engine"]!="python-ast":fail("unexpected Python projection schema")
        syms=result["symbols"]
        if type(syms)!=list or not 1<=len(syms)<=16:fail("bounded symbol set required")
        names=[];fields=[];payloads=[]
        for x in syms:
            if set(x)!={"symbol","kind","start","end","text"}:fail("unexpected symbol projection")
            name,k,a,b,text=validate_span([x["symbol"],x["kind"],x["start"],x["end"],x["text"]])
            span_line_check(text,a,b)
            names.append(name);payloads.append(text.encode("utf8"))
            fields.append([name,k,a,b,text])
        if len(names)!=len(set(names)):fail("duplicate symbols")
        if escaped or not all(raw_surface(x["text"]) for x in syms):
            buf=b"AX1Q "+canonical_json([TRUST,path,sha,fields])
        else:
            hdr=[[name,k,a,b,len(text.encode("utf8"))] for name,k,a,b,text in fields]
            buf=b"AX1P "+canonical_json([TRUST,path,sha,hdr])+b"\n"+b"\n".join(payloads)
    elif "values" in result:
        if set(result)!={"path","sha256","values","trust"}:fail("unexpected JSON projection schema")
        values=result["values"]
        if type(values)!=dict or not 1<=len(values)<=16:fail("bounded scalar set required")
        pairs=[]
        for ptr,v in values.items():
            pointer_segments(ptr);pairs.append([ptr,valid_scalar(v)])
        buf=b"AX1J "+canonical_json([TRUST,path,sha,pairs])
    else:fail("unknown exact projection type")
    if len(buf)>BUDGET:fail("compact frame exceeds original output budget; use full audited CLI or narrower explicit scope")
    return buf

def decode(buf):
    if type(buf) is not bytes or not 1<=len(buf)<=BUDGET:fail("invalid frame size")
    tag=buf[:5]
    if tag not in (b"AX1P ",b"AX1Q ",b"AX1J "):fail("unknown frame version/type; no references or partial frames accepted")
    rest=buf[5:]
    if tag==b"AX1P ":
        head,sep,rest=rest.partition(b"\n")
        if not sep:fail("missing raw payload separator")
    else:head,rest=rest,b""
    try: x=json.loads(head.decode("ascii"),object_pairs_hook=no_pairs,parse_constant=lambda _:fail("nonstandard JSON"))
    except (UnicodeError,ValueError,RecursionError) as e:raise ValueError("bad or noncanonical compact frame header") from e
    if type(x)!=list or len(x)!=4 or x[0]!=TRUST:fail("missing explicit untrusted source marker")
    _,path,sha,rows=x; clean_path(path);valid_sha(sha)
    if type(rows)!=list or not 1<=len(rows)<=16:fail("invalid row count")
    result={"path":path,"sha256":sha,"trust":TRUST}
    if tag==b"AX1J ":
        values={}
        for row in rows:
            if type(row)!=list or len(row)!=2 or type(row[0])!=str:fail("invalid value record")
            ptr,v=row;pointer_segments(ptr)
            if ptr in values:fail("duplicate pointer")
            values[ptr]=valid_scalar(v)
        result["values"]=values
    else:
        syms=[];names=set()
        for i,row in enumerate(rows):
            name,kind,start,end,v=validate_span(row)
            if name in names:fail("duplicate span symbol")
            names.add(name)
            if tag==b"AX1P ":
                if type(v)!=int or not 1<=v<=BUDGET or len(rest)<v:fail("invalid raw span byte length")
                body,rest=rest[:v],rest[v:]
                try:text=body.decode("utf8")
                except UnicodeError as e:raise ValueError("invalid raw span UTF-8") from e
                if not raw_surface(text):fail("unsafe raw surface; use escaped envelope")
                if i+1<len(rows):
                    if not rest.startswith(b"\n"):fail("missing span separator")
                    rest=rest[1:]
            else:
                if type(v)!=str:fail("invalid escaped span")
                text=v
            span_line_check(text,start,end)
            syms.append(dict(symbol=name,kind=kind,start=start,end=end,text=text))
        result.update(engine="python-ast",symbols=syms)
    if rest:fail("unexpected trailing bytes")
    if encode(result,escaped=(tag==b"AX1Q "))!=buf:fail("noncanonical frame")
    return result

def require_supported():
    if os.name!="posix":fail("AX prototype POSIX-only; use the unchanged full AROCE CLI on other platforms")

def original(root,kind,path,selectors):
    require_supported()
    if kind not in ("p","j"):fail("unknown projection kind")
    clean_path(path)
    return (inspect_python if kind=="p" else inspect_json)(root,path,selectors,BUDGET)

def verify_against_source(buf,root,kind,path,selectors,expect_sha=None):
    """Re-read explicitly authorized local source and compare every field; parser alone is not attestation."""
    decoded=decode(buf)
    if decoded["path"]!=clean_path(path):fail("response path differs from explicit request")
    if kind not in ("p","j"):fail("unknown projection kind")
    names=[x["symbol"] for x in decoded["symbols"]] if kind=="p" and "symbols" in decoded else list(decoded["values"]) if kind=="j" and "values" in decoded else []
    if names!=list(selectors):fail("response selectors/order differ from explicit request")
    if expect_sha is not None:valid_sha(expect_sha)
    current=original(root,kind,path,selectors)
    if expect_sha is not None and expect_sha!=current["sha256"]:fail("stale explicit source pin")
    if canonical_json(decoded)!=canonical_json(current):
        # canonical_json preserves field order; compare stable mappings without changing typed values.
        def ordered(y):return json.dumps(y,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(",",":"))
        if ordered(decoded)!=ordered(current):fail("response does not match fresh exact source projection")
    return decoded

def main(argv=None):
    p=argparse.ArgumentParser(description="Explicit AROCE compact exact projection; no state, provider or commands")
    p.add_argument("-p","--project",required=True,help="explicit trusted project root")
    p.add_argument("--expect-sha256",help="optional explicit source pin; stale pin refuses")
    p.add_argument("--escaped",action="store_true",help="force lossless escaped Python frame")
    p.add_argument("kind",choices=["p","j"])
    p.add_argument("path")
    p.add_argument("selectors",nargs="+")
    a=p.parse_args(argv)
    require_supported()
    root=Path(a.project).resolve(strict=True)
    if not root.is_dir():fail("project must be a directory")
    if a.expect_sha256 is not None:valid_sha(a.expect_sha256)
    val=original(root,a.kind,a.path,a.selectors)
    if a.expect_sha256 is not None and a.expect_sha256!=val["sha256"]:fail("source pin stale; no output")
    buf=encode(val,escaped=a.escaped)
    # Assert exact decode of newly emitted envelope; do not use previous result or references.
    prior=json.dumps(val,ensure_ascii=True,sort_keys=True,allow_nan=False,separators=(",",":"))
    recovered=json.dumps(decode(buf),ensure_ascii=True,sort_keys=True,allow_nan=False,separators=(",",":"))
    if prior!=recovered:fail("compact projection roundtrip failed")
    sys.stdout.buffer.write(buf)
    return 0

def entry():
    try:raise SystemExit(main())
    except (OSError,ValueError,TypeError,KeyError,UnicodeError,RecursionError) as exc:
        # No partial output or inferred fallback on failure; explicit caller can use existing audited CLI.
        print("HOLD: "+str(exc),file=sys.stderr);raise SystemExit(2)


if __name__=="__main__":
    entry()
