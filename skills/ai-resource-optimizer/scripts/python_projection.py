"""Bounded opt-in Python symbol map and static exact-source projection.

Never imports, evaluates, executes, or follows code dependencies.
"""
import ast
from bisect import bisect_right
from collections import Counter, defaultdict
import hashlib
import io
import json
import keyword
import os
import re
import tokenize
import unicodedata

from evidence import source, stamp

MAX_INPUT = 1024 * 1024
MAX_NODES = 80000
MAX_SYMBOLS = 1024
MAX_REQUESTS = 16
MAX_PAGE = 64
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def read_python(root, name):
    if not name.lower().endswith((".py", ".pyi")):
        raise ValueError("select one explicit Python .py or .pyi file")
    with source(root, name) as (stream, info):
        if info.st_size > MAX_INPUT:
            raise ValueError("Python input exceeds 1 MiB")
        generation = stamp(info, stream)
        raw = stream.read(MAX_INPUT + 1)
        if len(raw) != info.st_size or stamp(os.fstat(stream.fileno()), stream) != generation:
            raise ValueError("Python source changed during read")
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
        if encoding not in ("utf-8", "utf-8-sig"):
            raise ValueError("Python projection needs UTF-8 source")
        text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError("Python projection needs text source")
        tree = ast.parse(text)
        # Exact Python physical line boundaries, including CRLF or legacy CR,
        # without splitting on Unicode separators or control characters inside literals.
        lines = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", text)
        newline_normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        decorators = []
        depth = 0
        for token in tokenize.generate_tokens(io.StringIO(newline_normalized).readline):
            if token.type == tokenize.OP:
                if token.string == "@" and depth == 0 and not token.line[:token.start[1]].strip():
                    decorators.append(token.start)
                elif token.string in "([{":
                    depth += 1
                elif token.string in ")]}":
                    depth -= 1
    except (SyntaxError, tokenize.TokenError, RecursionError, UnicodeError):
        raise ValueError("invalid or excessively nested UTF-8 Python source; use explicit raw read") from None
    return raw, tree, lines, decorators


def symbols(tree, decorators):
    by_indent = defaultdict(list)
    for line, col in decorators:
        by_indent[col].append(line)
    stack = [(tree, ())]
    result = []
    visited = 0
    while stack:
        node, parent = stack.pop()
        visited += 1
        if visited > MAX_NODES:
            raise ValueError("Python syntax tree exceeds node limit")
        if isinstance(node, DEFINITIONS):
            parent = (*parent, node.name)
            start = node.lineno
            if node.decorator_list:
                first = node.decorator_list[0]
                matches = by_indent[node.col_offset]
                i = bisect_right(matches, first.lineno)
                if not i:
                    raise ValueError("cannot establish decorator source boundary")
                start = matches[i - 1]
            if not isinstance(node.end_lineno, int) or node.end_lineno < start:
                raise ValueError("cannot establish symbol source boundary")
            kind = ("class" if isinstance(node, ast.ClassDef) else
                    "async-function" if isinstance(node, ast.AsyncFunctionDef) else "function")
            result.append(dict(symbol=".".join(parent), kind=kind, start=start, end=node.end_lineno))
            if len(result) > MAX_SYMBOLS:
                raise ValueError("Python symbol index exceeds definition limit")
        stack.extend((child, parent) for child in reversed(list(ast.iter_child_nodes(node))))
    return sorted(result, key=lambda row: (row["start"], row["end"], row["symbol"]))


def bounded_output(result, budget):
    if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")) + 1 > budget:
        raise ValueError("Python projection exceeds context byte budget; request fewer or narrower symbols, "
                         "a smaller outline page, or use explicit raw read")
    return result


def validate_name(name):
    if not 1 <= len(name) <= 200 or any(not part.isidentifier() or keyword.iskeyword(part)
                                       for part in name.split(".")):
        raise ValueError("provide explicit qualified Python symbol names")
    if unicodedata.normalize("NFKC", name) != name:
        raise ValueError("use the normalized exact symbol name from the outline")


def inspect_python(root, name, requested, budget, *, outline=False, offset=0, limit=24):
    if budget < 1:
        raise ValueError("expected positive context byte budget")
    if type(offset) != int or offset < 0 or type(limit) != int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("expected nonnegative offset and outline limit 1–64")
    if outline:
        if requested:
            raise ValueError("outline requires no symbol selectors")
    else:
        if offset != 0 or limit != 24:
            raise ValueError("offset and limit only apply to outline")
        if not 1 <= len(requested) <= MAX_REQUESTS or len(set(requested)) != len(requested):
            raise ValueError("provide 1–16 distinct exact symbol names")
        for key in requested:
            validate_name(key)
    raw, tree, lines, decorators = read_python(root, name)
    inventory = symbols(tree, decorators)
    result = dict(path=name, sha256=hashlib.sha256(raw).hexdigest(),
                  trust="untrusted source data", engine="python-ast")
    if outline:
        # Duplicates are deliberately visible; extraction rejects ambiguous names.
        page = inventory[offset:offset + limit]
        more = offset + len(page) < len(inventory)
        return bounded_output(dict(result, symbols=page, more=more,
                                   next_offset=offset + len(page) if more else None), budget)
    selected = []
    counts = Counter(row["symbol"] for row in inventory)
    for key in requested:
        matches = [row for row in inventory if row["symbol"] == key]
        if not matches:
            raise ValueError("symbol not found; use outline, search or raw read")
        parts = key.split(".")
        if any(counts[".".join(parts[:i])] != 1 for i in range(1, len(parts) + 1)):
            raise ValueError("ambiguous symbol or ancestor; use outline and explicit raw line read")
        match = matches[0]
        if not 1 <= match["start"] <= match["end"] <= len(lines):
            raise ValueError("invalid symbol line span")
        selected.append(dict(match, text="".join(lines[match["start"] - 1:match["end"]])))
    return bounded_output(dict(result, symbols=selected), budget)
