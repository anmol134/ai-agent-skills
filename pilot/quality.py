"""Independent, bounded raw-output checks for the public pilot smoke tasks."""
from fractions import Fraction
import json
import math
import operator
import re

MAX_BYTES = 65_536
MAX_DEPTH = 64
FRACTION = re.compile(r"-?(?:0|[1-9][0-9]{0,511})/[1-9][0-9]{0,511}")
OPS = {"add": operator.add, "subtract": operator.sub,
       "multiply": operator.mul, "divide": operator.truediv}


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _number(value):
    if len(value) > 512:
        raise ValueError("number too long")
    return int(value)


def _float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("nonfinite number")
    return result


def _constant(_):
    raise ValueError("nonstandard JSON constant")


def _check_shape(value, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("answer nesting too deep")
    if isinstance(value, dict):
        for key, child in value.items():
            key.encode("utf-8", "strict")
            _check_shape(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _check_shape(child, depth + 1)
    elif isinstance(value, str):
        value.encode("utf-8", "strict")


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def validate_key(checks):
    """Reject malformed trusted rubrics independently of model responses."""
    if not isinstance(checks, list) or not 1 <= len(checks) <= 32:
        raise ValueError("invalid quality key")
    decisive = False
    for check in checks:
        if not isinstance(check, dict):
            raise ValueError("invalid quality check")
        kind = check.get("kind")
        if kind == "arithmetic" and set(check) == {"kind", "operation", "operands"}:
            _expected(check)
            decisive = True
        elif kind == "exact" and set(check) == {"kind", "expected"}:
            _check_shape(check["expected"])
            if len(_canonical(check["expected"]).encode("utf-8")) > MAX_BYTES:
                raise ValueError("expected answer too large")
            decisive = True
        elif kind == "literal" and set(check) == {"kind", "expected"}:
            if not isinstance(check["expected"], str) or not 1 <= len(check["expected"]) <= 4096:
                raise ValueError("invalid literal")
        else:
            raise ValueError("invalid or unsupported quality check")
    if not decisive:
        raise ValueError("no decisive check")


def _expected(check):
    operands = check["operands"]
    if not isinstance(operands, list) or len(operands) != 2 or any(
        not isinstance(v, str) or not 1 <= len(v) <= 64 for v in operands
    ):
        raise ValueError("invalid arithmetic operands")
    try:
        return OPS[check["operation"]](*(Fraction(v) for v in operands))
    except (ZeroDivisionError, KeyError) as err:
        raise ValueError("invalid arithmetic rubric") from err


def raw_verdict(raw, checks, *, _validated=False):
    """Return a bounded reason code, not candidate data. Never strip Markdown."""
    if isinstance(checks, list) and checks and all(
        isinstance(c, dict) and c.get("kind") == "literal" for c in checks
    ):
        return "unsupported_rubric"
    if not _validated:
        validate_key(checks)
    if not isinstance(raw, str) or len(raw) > MAX_BYTES:
        return "invalid_raw_output"
    try:
        if len(raw.encode("utf-8", "strict")) > MAX_BYTES:
            return "invalid_raw_output"
    except UnicodeError:
        return "invalid_raw_output"

    arithmetic = [c for c in checks if c["kind"] == "arithmetic"]
    if arithmetic:
        answer = raw.strip(" \t\r\n")
        if not (FRACTION.fullmatch(answer) or re.fullmatch(r"-?(?:0|[1-9][0-9]{0,511})", answer)):
            return "format_error"
        actual = Fraction(answer)
        valid = {f"{actual.numerator}/{actual.denominator}"}
        if actual.denominator == 1:
            valid.add(str(actual.numerator))
        if answer not in valid:
            return "format_error"
        if any(actual != _expected(c) for c in arithmetic):
            return "wrong_value"
        value = answer
    else:
        try:
            value = json.loads(raw, object_pairs_hook=_object, parse_int=_number,
                               parse_float=_float, parse_constant=_constant)
            _check_shape(value)
        except (ValueError, UnicodeError, RecursionError):
            return "format_error"

    for check in checks:
        if check["kind"] == "exact" and _canonical(value) != _canonical(check["expected"]):
            return "wrong_value"
        if check["kind"] == "literal" and (not isinstance(value, str) or check["expected"] not in value):
            return "wrong_value"
    return "pass"


def evaluate_raw(raw, checks):
    """Compatibility API for the parallel RD-007 quality checkpoint."""
    validate_key(checks)
    reason = raw_verdict(raw, checks, _validated=True)
    return {"status": "pass" if reason == "pass" else "fail", "reason": reason}
