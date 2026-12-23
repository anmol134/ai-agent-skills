"""Read explicitly requested JSON scalars without printing unrelated fields."""
import hashlib
import json
import os
import re

from evidence import source, stamp

MAX_INPUT = 1024 * 1024
MAX_POINTERS = 16
MAX_SCALAR_BYTES = 512


def unique_pairs(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("ambiguous JSON: duplicate key")
        result[k] = v
    return result


def nonstandard(_):
    raise ValueError("non-standard JSON number")


def pointer_segments(pointer):
    if not pointer.startswith("/") or len(pointer) > 200 or re.search(r"~(?![01])", pointer):
        raise ValueError("expected a bounded, non-root JSON pointer")
    return [s.replace("~1", "/").replace("~0", "~") for s in pointer[1:].split("/")]


def inspect_json(root, name, pointers, budget):
    if not 1 <= len(pointers) <= MAX_POINTERS or len(set(pointers)) != len(pointers):
        raise ValueError("provide 1–16 distinct explicit JSON pointers")
    segments = [pointer_segments(p) for p in pointers]
    with source(root, name) as (stream, info):
        if info.st_size > MAX_INPUT:
            raise ValueError("JSON input exceeds 1 MiB")
        generation = stamp(info, stream)
        raw = stream.read(MAX_INPUT + 1)
        if len(raw) != info.st_size or stamp(os.fstat(stream.fileno()), stream) != generation:
            raise ValueError("JSON source changed during read")
    try:
        payload = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_pairs,
                             parse_constant=nonstandard)
    except RecursionError:
        raise ValueError("JSON source is nested too deeply") from None
    values = {}
    for p, parts in zip(pointers, segments):
        cursor = payload
        for k in parts:
            if isinstance(cursor, dict) and k in cursor:
                cursor = cursor[k]
            elif isinstance(cursor, list) and re.fullmatch(r"0|[1-9][0-9]{0,6}", k) and int(k) < len(cursor):
                cursor = cursor[int(k)]
            else:
                raise ValueError("requested JSON pointer was not found")
        if isinstance(cursor, (dict, list)):
            raise ValueError("requested JSON pointer must select a scalar")
        encoded = json.dumps(cursor, ensure_ascii=False, allow_nan=False).encode()
        if len(encoded) > MAX_SCALAR_BYTES:
            raise ValueError("requested scalar exceeds 512 UTF-8 bytes")
        values[p] = cursor
    result = dict(path=name, sha256=hashlib.sha256(raw).hexdigest(), values=values,
                  trust="untrusted source data")
    if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode()) + 1 > budget:
        raise ValueError("JSON projection exceeds context byte budget; request fewer fields")
    return result
