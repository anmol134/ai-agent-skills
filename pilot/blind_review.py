"""Blinded reviewer packets for the six-arm benchmark. No network or evaluator execution."""
import hmac
import secrets
from boundary import bound
from six_arm import DIGEST, ITEM, METRICS, STATUSES, commitment, summarize

MAX_BATCH = 4 * 1024 * 1024
KINDS = ("human", "model_judgment")


def _check(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys.split()):
        raise ValueError("unexpected fields")


def _mac(secret, domain, value):
    if type(secret) is not bytes or len(secret) != 32:
        raise ValueError("session seal requires a private 32-byte key")
    return hmac.digest(secret, domain + commitment(value).encode("ascii"), "sha256").hex()


def _text(value, limit):
    if type(value) is not str or not 0 < len(value.encode("utf-8")) <= limit:
        raise ValueError("invalid reviewer text")


def trial_key(row):
    task, repeat, arm = row.get("task"), row.get("repeat"), row.get("arm")
    if (type(task) is not str or type(repeat) is not int or type(arm) is not str):
        raise ValueError("invalid trial identity")
    return task, repeat, arm


def export_review(frozen, records, review_material, *, kind, secret):
    """Return (public reviewer packet, separately retained sealed private map).

    Only the selected kind's completed responses enter the reviewer packet.
    Caller supplies approved, frozen material stripped of author and arm clues.
    Raw answers can self-identify; content screening remains the caller's job.
    """
    if kind not in KINDS:
        raise ValueError("use separate human/model packets; objective scoring takes no reviewer")
    for obj in (frozen, records, review_material):
        bound(obj, max_bytes=MAX_BATCH)
    if (type(records) is not list or type(review_material) is not dict
            or commitment(frozen["manifest"]) != frozen["sha256"]):
        raise ValueError("invalid frozen experiment")
    planned_rows = frozen["manifest"]["trials"]
    planned = {trial_key(x): x for x in planned_rows}
    if len(planned) != len(planned_rows) or len(records) > len(planned):
        raise ValueError("invalid schedule")
    item_hashes = {r["id"]: r["sha256"] for r in frozen["manifest"]["items"]}
    items, mapping, seen = [], {}, set()
    batch = secrets.token_hex(32)
    for row in records:
        if type(row) is not dict:
            raise ValueError("invalid observation")
        identity = trial_key(row)
        if (identity in seen or identity not in planned
                or any(row.get(k) != planned[identity][k] for k in ("model", "scoring"))
                or row.get("status") not in STATUSES
                or type(row.get("runtime_advanced_assistance")) is not bool):
            raise ValueError("duplicate or unmatched observation")
        seen.add(identity)
        if row["scoring"] != kind or row["status"] != "completed":
            continue
        card = review_material.get(row["task"])
        _check(card, "prompt rubric")
        for k in ("prompt", "rubric"):
            _text(card[k], 8192)
        if commitment(card) != item_hashes.get(row["task"]):
            raise ValueError("review material did not match the frozen item")
        _text(row.get("raw_answer"), 16384)
        token = _mac(secret, b"item:", [batch, list(identity)])
        items.append({"label": token, "prompt": card["prompt"], "rubric": card["rubric"],
                      "answer": row["raw_answer"]})
        mapping[token] = {k: row[k] for k in ("task", "repeat", "arm", "model", "scoring",
                                              "status", "runtime_advanced_assistance", *METRICS)
                          if k in row}
    if not items:
        raise ValueError("no reviewable observations for this scoring method")
    # HMAC labels have a different order every batch and reveal no trial index.
    items.sort(key=lambda r: r["label"])
    packet = {"version": 1, "batch": batch, "kind": kind, "items": items}
    private = {"packet_digest": commitment(packet), "manifest_digest": frozen["sha256"],
               "mapping": mapping}
    bound(packet, max_bytes=MAX_BATCH)
    return packet, {"data": private, "seal": _mac(secret, b"map:", private)}


def verify_grades(packet, sealed, submission, *, secret):
    """Validate an entire separate grading submission before returning arm linkage."""
    for obj in (packet, sealed, submission):
        bound(obj, max_bytes=MAX_BATCH)
    _check(sealed, "data seal")
    data = sealed["data"]
    _check(data, "packet_digest manifest_digest mapping")
    if type(sealed["seal"]) is not str or not hmac.compare_digest(
            _mac(secret, b"map:", data), sealed["seal"]):
        raise ValueError("blind map failed its integrity check")
    if commitment(packet) != data["packet_digest"]:
        raise ValueError("review packet changed after export")
    _check(submission, "batch packet_digest kind grader grades")
    if (submission["batch"] != packet["batch"] or submission["packet_digest"] != data["packet_digest"]
            or submission["kind"] != packet["kind"] or type(submission["grader"]) is not str
            or not ITEM.fullmatch(submission["grader"])):
        raise ValueError("review submission identity or packet mismatch")
    mapping = data["mapping"]
    if type(submission["grades"]) is not list or len(submission["grades"]) != len(mapping):
        raise ValueError("grades must cover the whole packet")
    reviewed = {}
    for row in submission["grades"]:
        _check(row, "label quality_pass critical_pass")
        token = row["label"]
        if (type(token) is not str or not DIGEST.fullmatch(token) or token not in mapping
                or token in reviewed or any(type(row[k]) is not bool
                                            for k in ("quality_pass", "critical_pass"))):
            raise ValueError("invalid, duplicate or unknown grade")
        reviewed[token] = dict(mapping[token], quality_pass=row["quality_pass"],
                               critical_pass=row["critical_pass"])
    return {"manifest_digest": data["manifest_digest"], "packet_digest": data["packet_digest"],
            "grader": submission["grader"], "kind": submission["kind"],
            "observations": list(reviewed.values())}


def report(frozen, base_observations, reviews):
    """Keep ungraded objective and externally reviewed completion paths separate.

    Pass only receipts from verify_grades. A receipt identifies the declared
    grader, not their identity or independence. Failures stay in base records.
    """
    if type(base_observations) is not list or type(reviews) is not list:
        raise ValueError("invalid observations or receipts")
    if any(r.get("status") == "completed" and r.get("scoring") != "objective"
           for r in base_observations):
        raise ValueError("completed subjective rows require a separate review")
    observed = list(base_observations)
    for review in reviews:
        if review["manifest_digest"] != frozen["sha256"]:
            raise ValueError("review is for another frozen manifest")
        observed.extend(review["observations"])
    summary = summarize(frozen, observed)
    summary["review_receipts"] = [{k: r[k] for k in ("grader", "kind", "packet_digest")} for r in reviews]
    return summary

